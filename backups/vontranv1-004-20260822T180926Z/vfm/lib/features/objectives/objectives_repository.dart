import 'package:sqflite/sqflite.dart';
import 'package:uuid/uuid.dart';

import '../../core/api_client.dart';
import '../../core/local_db.dart';
import 'objective_model.dart';

/// Read-only counterpart to `ActionsRepository` — no `setX`/write method,
/// since this slice deliberately doesn't support create/edit yet (see
/// `objective_model.dart`'s docstring). Pull-only.
class ObjectivesRepository {
  ObjectivesRepository(this._apiClient);

  final ApiClient _apiClient;
  final _uuid = const Uuid();

  Future<List<ObjectiveModel>> getLocalObjectives() async {
    final db = await LocalDb.instance.database;
    final rows = await db.query(
      'objectives',
      where: 'deleted = 0',
      orderBy: 'name ASC',
    );
    return rows.map(ObjectiveModel.fromLocalRow).toList();
  }

  /// Best-effort pull, same swallow-failures contract as
  /// `ActionsRepository.pullFromServer` — a failed pull must never block
  /// the local-first read above.
  Future<void> pullFromServer() async {
    try {
      final serverRows = await _apiClient.listGoals();
      final db = await LocalDb.instance.database;
      final existing = await db.query('objectives', columns: ['server_id', 'client_id']);
      final serverIdToClientId = <int, String>{
        for (final row in existing)
          if (row['server_id'] != null) row['server_id'] as int: row['client_id'] as String,
      };

      final batch = db.batch();
      for (final json in serverRows) {
        final serverId = json['id'] as int?;
        final clientId = (serverId != null ? serverIdToClientId[serverId] : null) ?? _uuid.v4();
        final model = ObjectiveModel.fromApi(json, clientId: clientId);
        batch.insert('objectives', model.toLocalRow(), conflictAlgorithm: ConflictAlgorithm.replace);
      }
      await batch.commit(noResult: true);
    } catch (_) {
      // Offline or server unreachable — not an error for the caller.
    }
  }
}
