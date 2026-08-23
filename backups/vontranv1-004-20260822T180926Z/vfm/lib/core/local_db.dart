import 'dart:async';
import 'dart:io' show Platform;
import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:path/path.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

/// Local-first storage layer (build plan §4, §3.5).
///
/// This is deliberately NOT a cache in front of the API — it's the
/// system of record on-device. Every read in this app reads from here
/// first; the API is a sync target this data reconciles against, not
/// the source of truth for what the user sees. That's what "local-first
/// from the start" (Phase 6's stated requirement) means in practice,
/// not just "has offline support."
///
/// Every syncable table carries the three fields §3.5 locks in on every
/// syncable record:
///   - `client_id`   TEXT, UUID generated on-device (primary key locally —
///                   so two offline devices never collide on creation,
///                   unlike an auto-increment int which would).
///   - `server_id`   INTEGER, nullable — null until the first successful
///                   push confirms a server-assigned id. Never used as
///                   the local primary key precisely because it doesn't
///                   exist yet for records created offline.
///   - `updated_at`  TEXT (ISO8601), `sync_version` INTEGER — both per §3.5.
///
/// `deleted` is a tombstone flag (§3.4 — deletes are tombstones, not hard
/// deletes, except pure append-only log data). No domain in this first
/// slice needs deletion yet (Actions has no delete on the web either),
/// but the column exists now so the schema doesn't need a breaking
/// migration when one does.
///
/// What this file deliberately does NOT implement: the actual Phase 7
/// sync engine (three-way field merge, conflict surfacing, single-writer
/// handoff). The `change_log` table below only records the change event
/// Phase 7 will need to replay — see `ActionsRepository` for how it's
/// written and best-effort pushed; neither resolves conflicts.
class LocalDb {
  LocalDb._internal();
  static final LocalDb instance = LocalDb._internal();

  static const _dbName = 'vontran_local.db';
  // v1: actions + change_log
  // v2: + objectives (read-only browse table, see ObjectiveModel)
  // v3: + routines (full CRUD table, see RoutineModel)
  // v4: + financial_goals (full CRUD table, see FinancialGoalModel)
  // v5: + journal_entries (full CRUD table, see JournalEntryModel)
  // v6: + inventory_categories, inventory_items (full CRUD tables, see
  //     inventory_models.dart's CategoryModel/ItemModel)
  // v7: + deleted_at TEXT on every syncable table, alongside the existing
  //     `deleted` INTEGER flag — closes the parity gap with the Django
  //     side's SyncableModel, which carries both `is_deleted` (bool) and
  //     `deleted_at` (timestamp). `deleted` alone was enough for a local
  //     tombstone flag but not for Phase 7's per-field merge, which needs
  //     to know *when* a delete happened relative to other field changes.
  //     No model/repository code reads or writes this yet — it exists now
  //     so the schema doesn't need another breaking migration once Phase 7
  //     sync logic actually needs it, same reasoning as `deleted` itself
  //     in v1.
  static const _dbVersion = 7;

  Database? _db;

  Future<Database> get database async {
    if (_db != null) return _db!;
    _db = await _open();
    return _db!;
  }

  Future<Database> _open() async {
    // sqflite has no native backend on Windows/Linux/macOS — only
    // Android/iOS ship a platform-channel implementation. Route desktop
    // platforms to sqflite_common_ffi's databaseFactoryFfi instead;
    // Android/iOS never hit this branch and keep using the real plugin.
    // (Web isn't handled here — sqflite_common_ffi_web would be the
    // equivalent if/when this app targets web, which it doesn't yet.)
    if (!kIsWeb && (Platform.isWindows || Platform.isLinux || Platform.isMacOS)) {
      sqfliteFfiInit();
      databaseFactory = databaseFactoryFfi;
    }

    final dbPath = await getDatabasesPath();
    final path = join(dbPath, _dbName);
    return openDatabase(
      path,
      version: _dbVersion,
      onCreate: (db, version) async {
        await db.execute(_actionsTableSql);
        await db.execute(_changeLogTableSql);
        await db.execute(_objectivesTableSql);
        await db.execute(_routinesTableSql);
        await db.execute(_financialGoalsTableSql);
        await db.execute(_journalEntriesTableSql);
        await db.execute(_inventoryCategoriesTableSql);
        await db.execute(_inventoryItemsTableSql);
      },
      onUpgrade: (db, oldVersion, newVersion) async {
        // Real onUpgrade migrations, not a destructive recreate — a
        // user's existing `actions`/`change_log` data (and, from v2 on,
        // `objectives`/`routines`/`financial_goals`/`journal_entries`)
        // must survive an app update. Each branch is additive only.
        if (oldVersion < 2) {
          await db.execute(_objectivesTableSql);
        }
        if (oldVersion < 3) {
          await db.execute(_routinesTableSql);
        }
        if (oldVersion < 4) {
          await db.execute(_financialGoalsTableSql);
        }
        if (oldVersion < 5) {
          await db.execute(_journalEntriesTableSql);
        }
        if (oldVersion < 6) {
          await db.execute(_inventoryCategoriesTableSql);
          await db.execute(_inventoryItemsTableSql);
        }
        if (oldVersion < 7) {
          // Additive column-only migration — every table that existed by
          // v6 needs deleted_at added; a table created fresh in this same
          // upgrade pass (there are none here, since v7 adds no new
          // table) would already have it via the CREATE TABLE SQL above.
          for (final table in [
            'actions',
            'objectives',
            'routines',
            'financial_goals',
            'journal_entries',
            'inventory_categories',
            'inventory_items',
          ]) {
            await db.execute('ALTER TABLE $table ADD COLUMN deleted_at TEXT');
          }
        }
      },
    );
  }

  static const _actionsTableSql = '''
    CREATE TABLE actions (
      client_id TEXT PRIMARY KEY,
      server_id INTEGER,
      day_goal INTEGER,
      goal_id INTEGER,
      description TEXT NOT NULL,
      completed INTEGER NOT NULL DEFAULT 0,
      completed_at TEXT,
      date TEXT NOT NULL,
      start_time TEXT,
      end_time TEXT,
      updated_at TEXT NOT NULL,
      sync_version INTEGER NOT NULL DEFAULT 0,
      deleted INTEGER NOT NULL DEFAULT 0,
      deleted_at TEXT
    )
  ''';

  // Event log per §3.3 — "client logs {record_type, record_id, field,
  // new_value, timestamp} per edit and replays intentional changes on
  // sync, rather than the server guessing what changed between two
  // blobs." This table IS that log. `pushed` marks whether this event
  // has been sent to the server yet; nothing beyond each repository's
  // own modest best-effort push consumes `pushed = 0` rows — the real
  // reconciliation (per-field three-way merge, conflict surfacing) is
  // Phase 7.
  static const _changeLogTableSql = '''
    CREATE TABLE change_log (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      record_type TEXT NOT NULL,
      record_client_id TEXT NOT NULL,
      field TEXT NOT NULL,
      new_value TEXT,
      timestamp TEXT NOT NULL,
      pushed INTEGER NOT NULL DEFAULT 0
    )
  ''';

  // Read-only browse table for Objectives (schema v2) — see
  // `ObjectiveModel`'s docstring for why this has no writable fields.
  static const _objectivesTableSql = '''
    CREATE TABLE objectives (
      client_id TEXT PRIMARY KEY,
      server_id INTEGER,
      name TEXT NOT NULL,
      description TEXT,
      category TEXT,
      start_year INTEGER,
      end_year INTEGER,
      progress_percentage REAL,
      current_streak INTEGER,
      updated_at TEXT NOT NULL,
      sync_version INTEGER NOT NULL DEFAULT 0,
      deleted INTEGER NOT NULL DEFAULT 0,
      deleted_at TEXT
    )
  ''';

  // Full CRUD table for Routines (schema v3) — `days_of_week` stored as
  // a comma-joined TEXT column (sqflite has no native array type);
  // `RoutineModel.daysOfWeekList` parses it back out.
  static const _routinesTableSql = '''
    CREATE TABLE routines (
      client_id TEXT PRIMARY KEY,
      server_id INTEGER,
      name TEXT NOT NULL,
      instruction TEXT,
      start_time TEXT,
      end_time TEXT,
      is_weekend INTEGER NOT NULL DEFAULT 0,
      days_of_week TEXT,
      updated_at TEXT NOT NULL,
      sync_version INTEGER NOT NULL DEFAULT 0,
      deleted INTEGER NOT NULL DEFAULT 0,
      deleted_at TEXT
    )
  ''';

  // Full CRUD table for Finance (schema v4) — `target_amount`/
  // `current_amount` stored as TEXT to preserve exact decimal precision
  // from the backend's DecimalField (matching `FinancialGoalModel`'s
  // choice to keep them as String rather than double).
  static const _financialGoalsTableSql = '''
    CREATE TABLE financial_goals (
      client_id TEXT PRIMARY KEY,
      server_id INTEGER,
      name TEXT NOT NULL,
      category TEXT,
      target_amount TEXT NOT NULL,
      current_amount TEXT NOT NULL,
      target_date TEXT,
      progress_percentage REAL,
      remaining_amount TEXT,
      updated_at TEXT NOT NULL,
      sync_version INTEGER NOT NULL DEFAULT 0,
      deleted INTEGER NOT NULL DEFAULT 0,
      deleted_at TEXT
    )
  ''';

  // Full CRUD table for WellBeing (schema v5) — text/self-rating fields
  // only, matching the web app's same explicit scope note: `image`/
  // `video`/`audio`/`document` are real serializer fields but need
  // multipart upload, which this app's JSON-only `ApiClient` doesn't
  // support, so they're left out of this table entirely rather than
  // stored locally with no way to sync. `goal_log` is read-only
  // (server-set when an entry is auto-created from a goal completion)
  // and stored for display only, never written back.
  static const _journalEntriesTableSql = '''
    CREATE TABLE journal_entries (
      client_id TEXT PRIMARY KEY,
      server_id INTEGER,
      days_date TEXT NOT NULL,
      entry TEXT,
      mood INTEGER,
      energy INTEGER,
      focus INTEGER,
      sleep_hours TEXT,
      went_well TEXT,
      needs_improvement TEXT,
      goal_log INTEGER,
      updated_at TEXT NOT NULL,
      sync_version INTEGER NOT NULL DEFAULT 0,
      deleted INTEGER NOT NULL DEFAULT 0,
      deleted_at TEXT
    )
  ''';

  // Full CRUD tables for Inventory (schema v6) — two related entities,
  // `Category` (nestable via `parent`, server-computed `full_path`
  // stored locally for display only, never sent back) and `Item`
  // (optionally belongs to a Category, referenced by server id — see
  // `CategoryModel`/`ItemModel` docstrings for the offline-parent-link
  // gap this implies, same class of narrow limitation the build plan
  // already accepts elsewhere pre-Phase-7).
  static const _inventoryCategoriesTableSql = '''
    CREATE TABLE inventory_categories (
      client_id TEXT PRIMARY KEY,
      server_id INTEGER,
      name TEXT NOT NULL,
      icon TEXT NOT NULL DEFAULT 'box',
      parent INTEGER,
      full_path TEXT,
      updated_at TEXT NOT NULL,
      sync_version INTEGER NOT NULL DEFAULT 0,
      deleted INTEGER NOT NULL DEFAULT 0,
      deleted_at TEXT
    )
  ''';

  static const _inventoryItemsTableSql = '''
    CREATE TABLE inventory_items (
      client_id TEXT PRIMARY KEY,
      server_id INTEGER,
      name TEXT NOT NULL,
      category INTEGER,
      date_acquired TEXT,
      condition TEXT,
      purpose TEXT,
      item_type TEXT,
      updated_at TEXT NOT NULL,
      sync_version INTEGER NOT NULL DEFAULT 0,
      deleted INTEGER NOT NULL DEFAULT 0,
      deleted_at TEXT
    )
  ''';
}
