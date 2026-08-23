import 'package:sqflite/sqflite.dart';
import 'package:uuid/uuid.dart';

import '../../core/api_client.dart';
import '../../core/local_db.dart';
import 'financial_goal_model.dart';

/// Full CRUD, local-first — same contract as `ActionsRepository`/
/// `RoutinesRepository`: every read/write hits SQLite first and
/// completes regardless of network state, then a best-effort push/pull
/// reconciles with the server. Same Phase-7 scope boundary applies (no
/// three-way merge, no conflict surfacing, no single-writer handoff —
/// last-write-wins on push is a known, temporary, single-device-only
/// gap).
///
/// Unlike `RoutinesRepository`, `FinancialGoalViewSet` has no
/// split-row quirk — one create/update call always maps to exactly one
/// row server-side — so create/update apply the server's response
/// directly to local state instead of forcing a full `pullFromServer()`
/// after every write.
class FinanceRepository {
  FinanceRepository(this._apiClient);

  final ApiClient _apiClient;
  final _uuid = const Uuid();

  Future<List<FinancialGoalModel>> getLocalGoals() async {
    final db = await LocalDb.instance.database;
    final rows = await db.query(
      'financial_goals',
      where: 'deleted = 0',
      orderBy: 'updated_at DESC',
    );
    return rows.map(FinancialGoalModel.fromLocalRow).toList();
  }

  Future<void> pullFromServer() async {
    try {
      final serverRows = await _apiClient.listFinancialGoals();
      final db = await LocalDb.instance.database;

      final existing = await db.query('financial_goals', columns: ['server_id', 'client_id']);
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
        final model = FinancialGoalModel.fromApi(json, clientId: clientId);
        batch.insert('financial_goals', model.toLocalRow(), conflictAlgorithm: ConflictAlgorithm.replace);
      }
      await batch.commit(noResult: true);

      // Drop local rows whose server_id no longer appears upstream
      // (deleted server-side). Never touches rows that are still purely
      // local (server_id IS NULL, i.e. created offline and not yet
      // pushed).
      if (seenServerIds.isNotEmpty) {
        final placeholders = List.filled(seenServerIds.length, '?').join(',');
        await db.delete(
          'financial_goals',
          where: 'server_id IS NOT NULL AND server_id NOT IN ($placeholders)',
          whereArgs: seenServerIds.toList(),
        );
      } else {
        await db.delete('financial_goals', where: 'server_id IS NOT NULL');
      }
    } catch (_) {
      // Offline or server unreachable — local-first contract: not an
      // error the caller needs to handle.
    }
  }

  Future<void> _logChange(String clientId, String field, String? newValue) async {
    final db = await LocalDb.instance.database;
    await db.insert('change_log', {
      'record_type': 'financial_goal',
      'record_client_id': clientId,
      'field': field,
      'new_value': newValue,
      'timestamp': DateTime.now().toIso8601String(),
      'pushed': 0,
    });
  }

  /// Creates locally first (so the screen updates instantly, offline or
  /// not), then attempts a push. On success, the local placeholder row
  /// is updated in place with the server-assigned id and computed
  /// fields (`progress_percentage`/`remaining_amount`) rather than
  /// forcing a full re-pull.
  Future<void> create(FinancialGoalModel draft) async {
    final db = await LocalDb.instance.database;
    await db.insert('financial_goals', draft.toLocalRow());
    await _logChange(draft.clientId, 'create', draft.name);

    try {
      final json = await _apiClient.createFinancialGoal(draft.toApiBody());
      final saved = FinancialGoalModel.fromApi(json, clientId: draft.clientId);
      await db.update('financial_goals', saved.toLocalRow(), where: 'client_id = ?', whereArgs: [draft.clientId]);
    } catch (_) {
      // Stays local-only, unpushed, until the next successful pull/push
      // cycle — consistent with ActionsRepository's push-failure handling.
    }
  }

  Future<void> update(FinancialGoalModel goal) async {
    final db = await LocalDb.instance.database;
    final now = DateTime.now().toIso8601String();
    final updated = goal.copyWith(updatedAt: now, syncVersion: goal.syncVersion + 1);
    await db.update('financial_goals', updated.toLocalRow(), where: 'client_id = ?', whereArgs: [goal.clientId]);
    await _logChange(goal.clientId, 'update', goal.name);

    if (goal.serverId != null) {
      try {
        final json = await _apiClient.updateFinancialGoal(goal.serverId!, goal.toApiBody());
        final saved = FinancialGoalModel.fromApi(json, clientId: goal.clientId);
        await db.update('financial_goals', saved.toLocalRow(), where: 'client_id = ?', whereArgs: [goal.clientId]);
      } catch (_) {
        // Push failed — row stays with pushed=0 in change_log, same
        // retry-belongs-to-Phase-7 stance as ActionsRepository.
      }
    }
  }

  /// Tombstone locally (§3.4 — deletes are tombstones, not hard
  /// deletes), then best-effort delete server-side.
  Future<void> delete(FinancialGoalModel goal) async {
    final db = await LocalDb.instance.database;
    await db.update(
      'financial_goals',
      {'deleted': 1, 'updated_at': DateTime.now().toIso8601String()},
      where: 'client_id = ?',
      whereArgs: [goal.clientId],
    );
    await _logChange(goal.clientId, 'deleted', '1');

    if (goal.serverId != null) {
      try {
        await _apiClient.deleteFinancialGoal(goal.serverId!);
      } catch (_) {
        // Same best-effort stance as create/update — retry is Phase 7.
      }
    }
  }
}
