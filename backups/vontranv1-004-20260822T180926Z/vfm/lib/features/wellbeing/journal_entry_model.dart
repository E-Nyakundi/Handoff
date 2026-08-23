/// Mirrors `WellBeing/api_serializers.py`'s `JournalEntrySerializer` —
/// text/self-rating fields only, same explicit scope note as the web
/// app's `/wellbeing` page: `image`/`video`/`audio`/`document` are real
/// model/serializer fields but need multipart upload, which
/// `ApiClient`'s JSON-only `_dio` instance doesn't support. Not stored
/// locally either — there's no sync story for a field this client can
/// never push. `time_of_day` and `thumbnail` are read-only/auto-set on
/// the backend and aren't round-tripped here since nothing in this UI
/// displays them; `goal_log` is read-only but kept (nullable) so a
/// pulled entry that was auto-created from a goal completion can still
/// show that context.
///
/// Full CRUD — `JournalEntryViewSet` is a plain `ModelViewSet`, audited
/// clean (`create()` sets `user` from request context, same as
/// Routines/Finance).
class JournalEntryModel {
  JournalEntryModel({
    required this.clientId,
    this.serverId,
    required this.daysDate,
    this.entry,
    this.mood,
    this.energy,
    this.focus,
    this.sleepHours,
    this.wentWell,
    this.needsImprovement,
    this.goalLog,
    required this.updatedAt,
    required this.syncVersion,
    this.deleted = false,
  });

  final String clientId;
  final int? serverId;
  final String daysDate; // yyyy-MM-dd
  final String? entry;
  final int? mood; // 1-5
  final int? energy; // 1-5
  final int? focus; // 1-5
  final String? sleepHours;
  final String? wentWell;
  final String? needsImprovement;
  final int? goalLog; // read-only back-link, display only
  final String updatedAt;
  final int syncVersion;
  final bool deleted;

  factory JournalEntryModel.fromLocalRow(Map<String, Object?> row) {
    return JournalEntryModel(
      clientId: row['client_id'] as String,
      serverId: row['server_id'] as int?,
      daysDate: row['days_date'] as String,
      entry: row['entry'] as String?,
      mood: row['mood'] as int?,
      energy: row['energy'] as int?,
      focus: row['focus'] as int?,
      sleepHours: row['sleep_hours'] as String?,
      wentWell: row['went_well'] as String?,
      needsImprovement: row['needs_improvement'] as String?,
      goalLog: row['goal_log'] as int?,
      updatedAt: row['updated_at'] as String,
      syncVersion: row['sync_version'] as int,
      deleted: (row['deleted'] as int) == 1,
    );
  }

  Map<String, Object?> toLocalRow() => {
        'client_id': clientId,
        'server_id': serverId,
        'days_date': daysDate,
        'entry': entry,
        'mood': mood,
        'energy': energy,
        'focus': focus,
        'sleep_hours': sleepHours,
        'went_well': wentWell,
        'needs_improvement': needsImprovement,
        'goal_log': goalLog,
        'updated_at': updatedAt,
        'sync_version': syncVersion,
        'deleted': deleted ? 1 : 0,
      };

  factory JournalEntryModel.fromApi(Map<String, dynamic> json, {required String clientId}) {
    return JournalEntryModel(
      clientId: clientId,
      serverId: json['id'] as int?,
      daysDate: json['days_date'] as String? ?? '',
      entry: json['entry'] as String?,
      mood: json['mood'] as int?,
      energy: json['energy'] as int?,
      focus: json['focus'] as int?,
      sleepHours: json['sleep_hours']?.toString(),
      wentWell: json['went_well'] as String?,
      needsImprovement: json['needs_improvement'] as String?,
      goalLog: json['goal_log'] as int?,
      updatedAt: DateTime.now().toIso8601String(),
      syncVersion: 0,
    );
  }

  /// Body shape for create/update calls — mirrors the serializer's
  /// writable fields only (`time_of_day`/`thumbnail`/`goal_log` are
  /// `read_only_fields`, never sent; media fields are out of scope, see
  /// class docstring).
  Map<String, dynamic> toApiBody() => {
        'days_date': daysDate,
        'entry': entry,
        'mood': mood,
        'energy': energy,
        'focus': focus,
        'sleep_hours': sleepHours,
        'went_well': wentWell,
        'needs_improvement': needsImprovement,
      };

  JournalEntryModel copyWith({
    String? daysDate,
    String? entry,
    int? mood,
    int? energy,
    int? focus,
    String? sleepHours,
    String? wentWell,
    String? needsImprovement,
    int? goalLog,
    String? updatedAt,
    int? syncVersion,
    int? serverId,
    bool? deleted,
  }) {
    return JournalEntryModel(
      clientId: clientId,
      serverId: serverId ?? this.serverId,
      daysDate: daysDate ?? this.daysDate,
      entry: entry ?? this.entry,
      mood: mood ?? this.mood,
      energy: energy ?? this.energy,
      focus: focus ?? this.focus,
      sleepHours: sleepHours ?? this.sleepHours,
      wentWell: wentWell ?? this.wentWell,
      needsImprovement: needsImprovement ?? this.needsImprovement,
      goalLog: goalLog ?? this.goalLog,
      updatedAt: updatedAt ?? this.updatedAt,
      syncVersion: syncVersion ?? this.syncVersion,
      deleted: deleted ?? this.deleted,
    );
  }
}
