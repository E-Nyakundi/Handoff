/// Mirrors `Time_Manager/api_serializers.py`'s `RoutineSerializer`
/// field-for-field, same discipline as `ActionModel`/`ObjectiveModel`.
/// Unlike Objectives, Routines get full CRUD here — `RoutineViewSet` is
/// a plain `ModelViewSet` with no tree gating creation, matching the
/// web app's `/routines` page having its own create/edit/delete rather
/// than delegating to Objectives.
class RoutineModel {
  RoutineModel({
    required this.clientId,
    this.serverId,
    required this.name,
    this.instruction,
    this.startTime,
    this.endTime,
    required this.isWeekend,
    this.daysOfWeek,
    required this.updatedAt,
    required this.syncVersion,
    this.deleted = false,
  });

  final String clientId;
  final int? serverId;
  final String name;
  final String? instruction;
  final String? startTime;
  final String? endTime;
  final bool isWeekend;
  final String? daysOfWeek; // stored as comma-joined ints locally
  final String updatedAt;
  final int syncVersion;
  final bool deleted;

  List<int> get daysOfWeekList => (daysOfWeek == null || daysOfWeek!.isEmpty)
      ? const []
      : daysOfWeek!.split(',').map(int.parse).toList();

  factory RoutineModel.fromLocalRow(Map<String, Object?> row) {
    return RoutineModel(
      clientId: row['client_id'] as String,
      serverId: row['server_id'] as int?,
      name: row['name'] as String,
      instruction: row['instruction'] as String?,
      startTime: row['start_time'] as String?,
      endTime: row['end_time'] as String?,
      isWeekend: (row['is_weekend'] as int) == 1,
      daysOfWeek: row['days_of_week'] as String?,
      updatedAt: row['updated_at'] as String,
      syncVersion: row['sync_version'] as int,
      deleted: (row['deleted'] as int) == 1,
    );
  }

  Map<String, Object?> toLocalRow() => {
        'client_id': clientId,
        'server_id': serverId,
        'name': name,
        'instruction': instruction,
        'start_time': startTime,
        'end_time': endTime,
        'is_weekend': isWeekend ? 1 : 0,
        'days_of_week': daysOfWeek,
        'updated_at': updatedAt,
        'sync_version': syncVersion,
        'deleted': deleted ? 1 : 0,
      };

  factory RoutineModel.fromApi(Map<String, dynamic> json, {required String clientId}) {
    final rawDays = json['days_of_week'] as List<dynamic>?;
    return RoutineModel(
      clientId: clientId,
      serverId: json['id'] as int?,
      name: json['name'] as String? ?? '',
      instruction: json['instruction'] as String?,
      startTime: json['start_time'] as String?,
      endTime: json['end_time'] as String?,
      isWeekend: json['is_weekend'] as bool? ?? false,
      daysOfWeek: rawDays?.map((e) => e.toString()).join(','),
      updatedAt: DateTime.now().toIso8601String(),
      syncVersion: 0,
    );
  }

  /// Body shape for create/update calls — mirrors `RoutineSerializer`'s
  /// writable fields only (`is_split`/`original_routine` are
  /// `read_only_fields` on the backend, so never sent).
  ///
  /// `instruction`/`start_time`/`end_time` are coerced away from `null`
  /// here: the Django model has real defaults for all three
  /// (`instruction` is `blank=True` — empty string, not null;
  /// `start_time`/`end_time` default to `'00:00:00'`), but DRF only
  /// applies a model default when the field is *omitted* from the
  /// request body, not when it's present and explicitly `null`. Sending
  /// `null` for any of these got a bare 400 back with no visible
  /// detail in the server log ("This field may not be null."), which is
  /// what actually happened testing routine creation on-device — the
  /// form allows leaving these unset, so this local model must fill in
  /// the same defaults the backend would have, rather than forwarding
  /// `null` and letting DRF reject it.
  Map<String, dynamic> toApiBody() => {
        'name': name,
        'instruction': instruction ?? '',
        'start_time': startTime ?? '00:00:00',
        'end_time': endTime ?? '00:00:00',
        'is_weekend': isWeekend,
        'days_of_week': daysOfWeekList,
      };

  RoutineModel copyWith({
    String? name,
    String? instruction,
    String? startTime,
    String? endTime,
    bool? isWeekend,
    String? daysOfWeek,
    String? updatedAt,
    int? syncVersion,
    int? serverId,
    bool? deleted,
  }) {
    return RoutineModel(
      clientId: clientId,
      serverId: serverId ?? this.serverId,
      name: name ?? this.name,
      instruction: instruction ?? this.instruction,
      startTime: startTime ?? this.startTime,
      endTime: endTime ?? this.endTime,
      isWeekend: isWeekend ?? this.isWeekend,
      daysOfWeek: daysOfWeek ?? this.daysOfWeek,
      updatedAt: updatedAt ?? this.updatedAt,
      syncVersion: syncVersion ?? this.syncVersion,
      deleted: deleted ?? this.deleted,
    );
  }
}
