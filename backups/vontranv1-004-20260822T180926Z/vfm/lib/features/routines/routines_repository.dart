import 'package:sqflite/sqflite.dart';
import 'package:uuid/uuid.dart';

import '../../core/api_client.dart';
import '../../core/local_db.dart';
import 'routine_model.dart';

/// Full CRUD, local-first — same contract as `ActionsRepository`: every
/// read/write hits SQLite first and completes regardless of network
/// state, then a best-effort push/pull reconciles with the server.
/// Same Phase-7 scope boundary applies (no three-way merge, no conflict
/// surfacing, no single-writer handoff — last-write-wins on push is a
/// known, temporary, single-device-only gap).
///
/// **Backend quirk carried over from the web app's `/routines` page:**
/// `Routine.save()` can silently split one record into two rows when
/// `is_weekend=true` is submitted alongside a day set that mixes
/// weekday and weekend days. Because of that, a create/update call's
/// response can't be trusted as "the" resulting row — this repository
/// always does a full `pullFromServer()` after any write instead of
/// patching local state from the single object the API returns.
class RoutinesRepository {
  RoutinesRepository(this._apiClient);

  final ApiClient _apiClient;
  final _uuid = const Uuid();

  Future<List<RoutineModel>> getLocalRoutines() async {
    final db = await LocalDb.instance.database;
    final rows = await db.query(
      'routines',
      where: 'deleted = 0',
      orderBy: 'start_time ASC',
    );
    return rows.map(RoutineModel.fromLocalRow).toList();
  }

  Future<void> pullFromServer() async {
    try {
      final serverRows = await _apiClient.listRoutines();
      final db = await LocalDb.instance.database;

      // Full replace-by-server-state rather than a merge: since a
      // create/update can turn into 0/1/2 rows server-side (the split
      // quirk above), trying to reconcile row-by-row locally would be
      // more likely to drift than just trusting the server's current
      // list as ground truth for this best-effort slice.
      final existing = await db.query('routines', columns: ['server_id', 'client_id']);
      final serverIdToClientId = <int, String>{
        for (final row in existing)
          if (row['server_id'] != null) row['server_id'] as int: row['client_id'] as String,
      };
      final seenServerIds = <int>{};

      final batch = db.batch();
      for (final json in serverRows) {
        final serverId = json['id'] as int?;
        if (serverId != null) seenServerIds.add(serverId);
        final clientId = (serverId != null ? serverIdToClientId[serverId] : null) ?? _uuid.v4();
        final model = RoutineModel.fromApi(json, clientId: clientId);
        batch.insert('routines', model.toLocalRow(), conflictAlgorithm: ConflictAlgorithm.replace);
      }
      await batch.commit(noResult: true);

      // Drop local rows whose server_id no longer appears upstream
      // (deleted server-side, or absorbed into the split-row quirk).
      // Never touches rows that are still purely local (server_id IS
      // NULL, i.e. created offline and not yet pushed).
      if (seenServerIds.isNotEmpty) {
        final placeholders = List.filled(seenServerIds.length, '?').join(',');
        await db.delete(
          'routines',
          where: 'server_id IS NOT NULL AND server_id NOT IN ($placeholders)',
          whereArgs: seenServerIds.toList(),
        );
      } else {
        await db.delete('routines', where: 'server_id IS NOT NULL');
      }
    } catch (_) {
      // Offline or server unreachable — local-first contract: not an
      // error the caller needs to handle.
    }
  }

  Future<void> _logChange(String clientId, String field, String? newValue) async {
    final db = await LocalDb.instance.database;
    await db.insert('change_log', {
      'record_type': 'routine',
      'record_client_id': clientId,
      'field': field,
      'new_value': newValue,
      'timestamp': DateTime.now().toIso8601String(),
      'pushed': 0,
    });
  }

  /// Creates locally first (so the screen updates instantly, offline or
  /// not), then attempts a push. On success, a full `pullFromServer()`
  /// replaces the local placeholder with whatever the server actually
  /// created — required because of the split-row quirk documented above.
  Future<void> create(RoutineModel draft) async {
    final db = await LocalDb.instance.database;
    await db.insert('routines', draft.toLocalRow());
    await _logChange(draft.clientId, 'create', draft.name);

    try {
      await _apiClient.createRoutine(draft.toApiBody());
      await pullFromServer();
    } catch (_) {
      // Stays local-only, unpushed, until the next successful pull/push
      // cycle — consistent with ActionsRepository's push-failure handling.
    }
  }

  Future<void> update(RoutineModel routine) async {
    final db = await LocalDb.instance.database;
    final now = DateTime.now().toIso8601String();
    final updated = routine.copyWith(updatedAt: now, syncVersion: routine.syncVersion + 1);
    await db.update('routines', updated.toLocalRow(), where: 'client_id = ?', whereArgs: [routine.clientId]);
    await _logChange(routine.clientId, 'update', routine.name);

    if (routine.serverId != null) {
      try {
        await _apiClient.updateRoutine(routine.serverId!, routine.toApiBody());
        await pullFromServer();
      } catch (_) {
        // Push failed — row stays with pushed=0 in change_log, same
        // retry-belongs-to-Phase-7 stance as ActionsRepository.
      }
    }
  }

  /// Tombstone locally (§3.4 — deletes are tombstones, not hard
  /// deletes), then best-effort delete server-side.
  Future<void> delete(RoutineModel routine) async {
    final db = await LocalDb.instance.database;
    await db.update(
      'routines',
      {'deleted': 1, 'updated_at': DateTime.now().toIso8601String()},
      where: 'client_id = ?',
      whereArgs: [routine.clientId],
    );
    await _logChange(routine.clientId, 'deleted', '1');

    if (routine.serverId != null) {
      try {
        await _apiClient.deleteRoutine(routine.serverId!);
      } catch (_) {
        // Same best-effort stance as create/update — retry is Phase 7.
      }
    }
  }
}
