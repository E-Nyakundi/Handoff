import 'package:sqflite/sqflite.dart';
import 'package:uuid/uuid.dart';

import '../../core/api_client.dart';
import '../../core/local_db.dart';
import 'action_model.dart';

/// Local-first: every read/write here goes to SQLite first and completes
/// immediately, regardless of network state — the requirement in build
/// plan §4 ("ordinary CRUD never depends on a network connection"), not
/// an optimization on top of an API-first design.
///
/// **Scope boundary, stated plainly rather than implied:** this class
/// does the minimum honest version of "sync" for this slice — pull on
/// app start (best-effort, swallows failures so offline launch still
/// works) and push each completed change_log row opportunistically.
/// It does NOT implement:
///   - the single-writer/handoff model (§3.2)
///   - per-field three-way merge (§3.3)
///   - conflict surfacing to the user (§3.6)
/// Those are explicitly Phase 7's job. Calling this "sync" and stopping
/// there would misrepresent the architecture the build plan locked in —
/// so until Phase 7 lands, two devices editing the same Action offline
/// will both push and whichever push lands last on the server wins,
/// silently. That's the plain last-write-wins behavior §3.2 was written
/// specifically to avoid as a permanent state — acceptable as a
/// temporary bridge for a single-device dev/test slice, not for
/// multi-device use.
class ActionsRepository {
  ActionsRepository(this._apiClient);

  final ApiClient _apiClient;
  final _uuid = const Uuid();

  Future<List<ActionModel>> getLocalActions({required String date}) async {
    final db = await LocalDb.instance.database;
    final rows = await db.query(
      'actions',
      where: 'date = ? AND deleted = 0',
      whereArgs: [date],
      orderBy: 'start_time ASC',
    );
    return rows.map(ActionModel.fromLocalRow).toList();
  }

  /// Best-effort pull. Failures are swallowed deliberately — a failed
  /// pull must never block the local-first read path above; the UI
  /// should show whatever's already on-device and move on.
  Future<void> pullFromServer() async {
    try {
      final serverRows = await _apiClient.listDailyGoals();
      final db = await LocalDb.instance.database;
      final existing = await db.query('actions', columns: ['server_id', 'client_id']);
      final serverIdToClientId = <int, String>{
        for (final row in existing)
          if (row['server_id'] != null) row['server_id'] as int: row['client_id'] as String,
      };

      final batch = db.batch();
      for (final json in serverRows) {
        final serverId = json['id'] as int?;
        final clientId = (serverId != null ? serverIdToClientId[serverId] : null) ?? _uuid.v4();
        final model = ActionModel.fromApi(json, clientId: clientId);
        batch.insert('actions', model.toLocalRow(), conflictAlgorithm: ConflictAlgorithm.replace);
      }
      await batch.commit(noResult: true);
    } catch (_) {
      // Offline, or server unreachable — the local-first contract means
      // this is not an error condition for the caller. Nothing to log
      // here yet; worth real observability once Phase 9 (production
      // hardening) is in scope.
    }
  }

  Future<void> setCompleted(ActionModel action, bool completed) async {
    final db = await LocalDb.instance.database;
    final now = DateTime.now().toIso8601String();
    final updated = action.copyWith(
      completed: completed,
      completedAt: completed ? now : null,
      updatedAt: now,
      syncVersion: action.syncVersion + 1,
    );

    // Write locally first — this is what makes it local-first rather
    // than optimistic-UI-over-an-API-call. The row is durably saved
    // before any network attempt happens at all.
    await db.update(
      'actions',
      updated.toLocalRow(),
      where: 'client_id = ?',
      whereArgs: [action.clientId],
    );

    // Log the change event per §3.3's event-log model, so a real Phase 7
    // sync engine has something to replay even if the best-effort push
    // below fails right now.
    await db.insert('change_log', {
      'record_type': 'action',
      'record_client_id': action.clientId,
      'field': 'completed',
      'new_value': completed ? '1' : '0',
      'timestamp': now,
      'pushed': 0,
    });

    if (action.serverId != null) {
      try {
        if (completed) {
          await _apiClient.completeDailyGoal(action.serverId!);
        } else {
          await _apiClient.incompleteDailyGoal(action.serverId!);
        }
        await db.update(
          'change_log',
          {'pushed': 1},
          where: 'record_client_id = ? AND field = ? AND pushed = 0',
          whereArgs: [action.clientId, 'completed'],
        );
      } catch (_) {
        // Push failed (offline, server error). The row stays in
        // change_log with pushed = 0 — a real retry/backoff pass
        // belongs to Phase 7, not invented here as a half-measure.
      }
    }
  }
}
