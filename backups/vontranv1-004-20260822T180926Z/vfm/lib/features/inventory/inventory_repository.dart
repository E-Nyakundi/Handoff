import 'package:sqflite/sqflite.dart';
import 'package:uuid/uuid.dart';

import '../../core/api_client.dart';
import '../../core/local_db.dart';
import 'inventory_models.dart';

/// Full CRUD, local-first, two entities — same contract as
/// `FinanceRepository`: every read/write hits SQLite first and
/// completes regardless of network state, then a best-effort push/pull
/// reconciles with the server. Same Phase-7 scope boundary applies (no
/// three-way merge, no conflict surfacing, no single-writer handoff).
///
/// `CategoryViewSet`/`ItemViewSet` were audited clean in the backend
/// (per build plan §5 Phase 5) — both serializers set `user` in their
/// own `create()` override, so no `perform_create` bug to work around
/// here, unlike Routines/Goals. Like Finance, one create/update call
/// always maps to exactly one row server-side, so writes apply the
/// server's response directly to local state instead of forcing a full
/// `pullFromServer()` after every write.
class InventoryRepository {
  InventoryRepository(this._apiClient);

  final ApiClient _apiClient;
  final _uuid = const Uuid();

  // ---------------------------------------------------------------------
  // Categories
  // ---------------------------------------------------------------------

  Future<List<CategoryModel>> getLocalCategories() async {
    final db = await LocalDb.instance.database;
    final rows = await db.query(
      'inventory_categories',
      where: 'deleted = 0',
      orderBy: 'name ASC',
    );
    return rows.map(CategoryModel.fromLocalRow).toList();
  }

  Future<void> pullCategoriesFromServer() async {
    try {
      final serverRows = await _apiClient.listInventoryCategories();
      final db = await LocalDb.instance.database;

      final existing = await db.query('inventory_categories', columns: ['server_id', 'client_id']);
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
        final model = CategoryModel.fromApi(json, clientId: clientId);
        batch.insert('inventory_categories', model.toLocalRow(), conflictAlgorithm: ConflictAlgorithm.replace);
      }
      await batch.commit(noResult: true);

      if (seenServerIds.isNotEmpty) {
        final placeholders = List.filled(seenServerIds.length, '?').join(',');
        await db.delete(
          'inventory_categories',
          where: 'server_id IS NOT NULL AND server_id NOT IN ($placeholders)',
          whereArgs: seenServerIds.toList(),
        );
      } else {
        await db.delete('inventory_categories', where: 'server_id IS NOT NULL');
      }
    } catch (_) {
      // Offline or server unreachable — local-first contract.
    }
  }

  Future<void> createCategory(CategoryModel draft) async {
    final db = await LocalDb.instance.database;
    await db.insert('inventory_categories', draft.toLocalRow());
    await _logChange('inventory_category', draft.clientId, 'create', draft.name);

    try {
      final json = await _apiClient.createInventoryCategory(draft.toApiBody());
      final saved = CategoryModel.fromApi(json, clientId: draft.clientId);
      await db.update('inventory_categories', saved.toLocalRow(), where: 'client_id = ?', whereArgs: [draft.clientId]);
    } catch (_) {
      // Stays local-only, unpushed — consistent with every other repository.
    }
  }

  Future<void> updateCategory(CategoryModel category) async {
    final db = await LocalDb.instance.database;
    final now = DateTime.now().toIso8601String();
    final updated = category.copyWith(updatedAt: now, syncVersion: category.syncVersion + 1);
    await db.update('inventory_categories', updated.toLocalRow(), where: 'client_id = ?', whereArgs: [category.clientId]);
    await _logChange('inventory_category', category.clientId, 'update', category.name);

    if (category.serverId != null) {
      try {
        final json = await _apiClient.updateInventoryCategory(category.serverId!, category.toApiBody());
        final saved = CategoryModel.fromApi(json, clientId: category.clientId);
        await db.update('inventory_categories', saved.toLocalRow(), where: 'client_id = ?', whereArgs: [category.clientId]);
      } catch (_) {
        // Push failed — retry belongs to Phase 7.
      }
    }
  }

  /// Tombstone locally (§3.4), then best-effort delete server-side.
  /// Note: the backend cascades category deletes to children/items
  /// (`on_delete=models.CASCADE` for children, `SET_NULL` for items) —
  /// this client doesn't replicate that cascade locally; the next
  /// `pullCategoriesFromServer()`/`pullItemsFromServer()` reconciles it,
  /// same as every other cross-entity effect in this slice.
  Future<void> deleteCategory(CategoryModel category) async {
    final db = await LocalDb.instance.database;
    await db.update(
      'inventory_categories',
      {'deleted': 1, 'updated_at': DateTime.now().toIso8601String()},
      where: 'client_id = ?',
      whereArgs: [category.clientId],
    );
    await _logChange('inventory_category', category.clientId, 'deleted', '1');

    if (category.serverId != null) {
      try {
        await _apiClient.deleteInventoryCategory(category.serverId!);
      } catch (_) {
        // Best-effort — retry is Phase 7.
      }
    }
  }

  // ---------------------------------------------------------------------
  // Items
  // ---------------------------------------------------------------------

  Future<List<ItemModel>> getLocalItems({int? categoryServerId}) async {
    final db = await LocalDb.instance.database;
    final rows = await db.query(
      'inventory_items',
      where: categoryServerId != null ? 'deleted = 0 AND category = ?' : 'deleted = 0',
      whereArgs: categoryServerId != null ? [categoryServerId] : null,
      orderBy: 'updated_at DESC',
    );
    return rows.map(ItemModel.fromLocalRow).toList();
  }

  Future<void> pullItemsFromServer() async {
    try {
      final serverRows = await _apiClient.listInventoryItems();
      final db = await LocalDb.instance.database;

      final existing = await db.query('inventory_items', columns: ['server_id', 'client_id']);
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
        final model = ItemModel.fromApi(json, clientId: clientId);
        batch.insert('inventory_items', model.toLocalRow(), conflictAlgorithm: ConflictAlgorithm.replace);
      }
      await batch.commit(noResult: true);

      if (seenServerIds.isNotEmpty) {
        final placeholders = List.filled(seenServerIds.length, '?').join(',');
        await db.delete(
          'inventory_items',
          where: 'server_id IS NOT NULL AND server_id NOT IN ($placeholders)',
          whereArgs: seenServerIds.toList(),
        );
      } else {
        await db.delete('inventory_items', where: 'server_id IS NOT NULL');
      }
    } catch (_) {
      // Offline or server unreachable — local-first contract.
    }
  }

  Future<void> createItem(ItemModel draft) async {
    final db = await LocalDb.instance.database;
    await db.insert('inventory_items', draft.toLocalRow());
    await _logChange('inventory_item', draft.clientId, 'create', draft.name);

    try {
      final json = await _apiClient.createInventoryItem(draft.toApiBody());
      final saved = ItemModel.fromApi(json, clientId: draft.clientId);
      await db.update('inventory_items', saved.toLocalRow(), where: 'client_id = ?', whereArgs: [draft.clientId]);
    } catch (_) {
      // Stays local-only, unpushed.
    }
  }

  Future<void> updateItem(ItemModel item) async {
    final db = await LocalDb.instance.database;
    final now = DateTime.now().toIso8601String();
    final updated = item.copyWith(updatedAt: now, syncVersion: item.syncVersion + 1);
    await db.update('inventory_items', updated.toLocalRow(), where: 'client_id = ?', whereArgs: [item.clientId]);
    await _logChange('inventory_item', item.clientId, 'update', item.name);

    if (item.serverId != null) {
      try {
        final json = await _apiClient.updateInventoryItem(item.serverId!, item.toApiBody());
        final saved = ItemModel.fromApi(json, clientId: item.clientId);
        await db.update('inventory_items', saved.toLocalRow(), where: 'client_id = ?', whereArgs: [item.clientId]);
      } catch (_) {
        // Push failed — retry belongs to Phase 7.
      }
    }
  }

  Future<void> deleteItem(ItemModel item) async {
    final db = await LocalDb.instance.database;
    await db.update(
      'inventory_items',
      {'deleted': 1, 'updated_at': DateTime.now().toIso8601String()},
      where: 'client_id = ?',
      whereArgs: [item.clientId],
    );
    await _logChange('inventory_item', item.clientId, 'deleted', '1');

    if (item.serverId != null) {
      try {
        await _apiClient.deleteInventoryItem(item.serverId!);
      } catch (_) {
        // Best-effort — retry is Phase 7.
      }
    }
  }

  Future<void> _logChange(String recordType, String clientId, String field, String? newValue) async {
    final db = await LocalDb.instance.database;
    await db.insert('change_log', {
      'record_type': recordType,
      'record_client_id': clientId,
      'field': field,
      'new_value': newValue,
      'timestamp': DateTime.now().toIso8601String(),
      'pushed': 0,
    });
  }
}
