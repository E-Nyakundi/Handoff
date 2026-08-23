import 'package:sqflite/sqflite.dart';
import 'package:uuid/uuid.dart';

import '../../core/api_client.dart';
import '../../core/local_db.dart';
import 'journal_entry_model.dart';

/// Full CRUD, local-first — same contract as `FinanceRepository`/
/// `RoutinesRepository`: every read/write hits SQLite first and
/// completes regardless of network state, then a best-effort push/pull
/// reconciles with the server. Same Phase-7 scope boundary applies (no
/// three-way merge, no conflict surfacing, no single-writer handoff —
/// last-write-wins on push is a known, temporary, single-device-only
/// gap).
///
/// `JournalEntryViewSet` has no split-row quirk (like Finance, unlike
/// Routines) — one create/update call always maps to exactly one row
/// server-side — so create/update apply the server's response directly
/// to local state instead of forcing a full `pullFromServer()` after
/// every write.
class WellbeingRepository {
  WellbeingRepository(this._apiClient);

  final ApiClient _apiClient;
  final _uuid = const Uuid();

  Future<List<JournalEntryModel>> getLocalEntries() async {
    final db = await LocalDb.instance.database;
    final rows = await db.query(
      'journal_entries',
      where: 'deleted = 0',
      orderBy: 'days_date DESC',
    );
    return rows.map(JournalEntryModel.fromLocalRow).toList();
  }

  Future<void> pullFromServer() async {
    try {
      final serverRows = await _apiClient.listJournalEntries();
      final db = await LocalDb.instance.database;

      final existing = await db.query('journal_entries', columns: ['server_id', 'client_id']);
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
        final model = JournalEntryModel.fromApi(json, clientId: clientId);
        batch.insert('journal_entries', model.toLocalRow(), conflictAlgorithm: ConflictAlgorithm.replace);
      }
      await batch.commit(noResult: true);

      // Drop local rows whose server_id no longer appears upstream
      // (deleted server-side). Never touches rows that are still purely
      // local (server_id IS NULL, i.e. created offline and not yet
      // pushed).
      if (seenServerIds.isNotEmpty) {
        final placeholders = List.filled(seenServerIds.length, '?').join(',');
        await db.delete(
          'journal_entries',
          where: 'server_id IS NOT NULL AND server_id NOT IN ($placeholders)',
          whereArgs: seenServerIds.toList(),
        );
      } else {
        await db.delete('journal_entries', where: 'server_id IS NOT NULL');
      }
    } catch (_) {
      // Offline or server unreachable — local-first contract: not an
      // error the caller needs to handle.
    }
  }

  Future<void> _logChange(String clientId, String field, String? newValue) async {
    final db = await LocalDb.instance.database;
    await db.insert('change_log', {
      'record_type': 'journal_entry',
      'record_client_id': clientId,
      'field': field,
      'new_value': newValue,
      'timestamp': DateTime.now().toIso8601String(),
      'pushed': 0,
    });
  }

  /// Creates locally first (so the screen updates instantly, offline or
  /// not), then attempts a push. On success, the local placeholder row
  /// is updated in place with the server-assigned id rather than
  /// forcing a full re-pull.
  Future<void> create(JournalEntryModel draft) async {
    final db = await LocalDb.instance.database;
    await db.insert('journal_entries', draft.toLocalRow());
    await _logChange(draft.clientId, 'create', draft.entry);

    try {
      final json = await _apiClient.createJournalEntry(draft.toApiBody());
      final saved = JournalEntryModel.fromApi(json, clientId: draft.clientId);
      await db.update('journal_entries', saved.toLocalRow(), where: 'client_id = ?', whereArgs: [draft.clientId]);
    } catch (_) {
      // Stays local-only, unpushed, until the next successful pull/push
      // cycle — consistent with FinanceRepository's push-failure handling.
    }
  }

  Future<void> update(JournalEntryModel entry) async {
    final db = await LocalDb.instance.database;
    final now = DateTime.now().toIso8601String();
    final updated = entry.copyWith(updatedAt: now, syncVersion: entry.syncVersion + 1);
    await db.update('journal_entries', updated.toLocalRow(), where: 'client_id = ?', whereArgs: [entry.clientId]);
    await _logChange(entry.clientId, 'update', entry.entry);

    if (entry.serverId != null) {
      try {
        final json = await _apiClient.updateJournalEntry(entry.serverId!, entry.toApiBody());
        final saved = JournalEntryModel.fromApi(json, clientId: entry.clientId);
        await db.update('journal_entries', saved.toLocalRow(), where: 'client_id = ?', whereArgs: [entry.clientId]);
      } catch (_) {
        // Push failed — row stays with pushed=0 in change_log, same
        // retry-belongs-to-Phase-7 stance as FinanceRepository.
      }
    }
  }

  /// Tombstone locally (§3.4 — deletes are tombstones, not hard
  /// deletes), then best-effort delete server-side.
  Future<void> delete(JournalEntryModel entry) async {
    final db = await LocalDb.instance.database;
    await db.update(
      'journal_entries',
      {'deleted': 1, 'updated_at': DateTime.now().toIso8601String()},
      where: 'client_id = ?',
      whereArgs: [entry.clientId],
    );
    await _logChange(entry.clientId, 'deleted', '1');

    if (entry.serverId != null) {
      try {
        await _apiClient.deleteJournalEntry(entry.serverId!);
      } catch (_) {
        // Same best-effort stance as create/update — retry is Phase 7.
      }
    }
  }
}
