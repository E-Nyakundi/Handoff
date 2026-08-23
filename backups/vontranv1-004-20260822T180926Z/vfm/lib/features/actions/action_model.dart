/// Mirrors `Time_Manager/api_serializers.py`'s `DailyGoalSerializer` and
/// `api-client.ts`'s `DailyGoal` type field-for-field — same discipline
/// that caught real bugs on the web side (Goal/Routine/DailyGoal's
/// `title`-vs-`name` footgun) applies here: match the serializer exactly,
/// don't improvise field names.
class ActionModel {
  ActionModel({
    required this.clientId,
    this.serverId,
    this.dayGoal,
    this.goalId,
    required this.description,
    required this.completed,
    this.completedAt,
    required this.date,
    this.startTime,
    this.endTime,
    required this.updatedAt,
    required this.syncVersion,
    this.deleted = false,
  });

  final String clientId;
  final int? serverId;
  final int? dayGoal;
  final int? goalId;
  final String description;
  final bool completed;
  final String? completedAt;
  final String date;
  final String? startTime;
  final String? endTime;
  final String updatedAt;
  final int syncVersion;
  final bool deleted;

  factory ActionModel.fromLocalRow(Map<String, Object?> row) {
    return ActionModel(
      clientId: row['client_id'] as String,
      serverId: row['server_id'] as int?,
      dayGoal: row['day_goal'] as int?,
      goalId: row['goal_id'] as int?,
      description: row['description'] as String,
      completed: (row['completed'] as int) == 1,
      completedAt: row['completed_at'] as String?,
      date: row['date'] as String,
      startTime: row['start_time'] as String?,
      endTime: row['end_time'] as String?,
      updatedAt: row['updated_at'] as String,
      syncVersion: row['sync_version'] as int,
      deleted: (row['deleted'] as int) == 1,
    );
  }

  Map<String, Object?> toLocalRow() => {
        'client_id': clientId,
        'server_id': serverId,
        'day_goal': dayGoal,
        'goal_id': goalId,
        'description': description,
        'completed': completed ? 1 : 0,
        'completed_at': completedAt,
        'date': date,
        'start_time': startTime,
        'end_time': endTime,
        'updated_at': updatedAt,
        'sync_version': syncVersion,
        'deleted': deleted ? 1 : 0,
      };

  /// Builds from a `/api/v1/time-manager/daily-goals/` API response —
  /// used when pulling server records into local storage. `client_id`
  /// isn't a server field yet (§3.5 is a mobile-side addition ahead of
  /// Phase 7 adding it to the API), so a server-originated record gets
  /// one assigned locally on first pull, keyed to `server_id` after that.
  factory ActionModel.fromApi(Map<String, dynamic> json, {required String clientId}) {
    return ActionModel(
      clientId: clientId,
      serverId: json['id'] as int?,
      dayGoal: json['day_goal'] as int?,
      goalId: json['goal'] as int?,
      description: json['description'] as String? ?? '',
      completed: json['completed'] as bool? ?? false,
      completedAt: json['completed_at'] as String?,
      date: json['date'] as String? ?? '',
      startTime: json['start_time'] as String?,
      endTime: json['end_time'] as String?,
      updatedAt: DateTime.now().toIso8601String(),
      syncVersion: 0,
    );
  }

  ActionModel copyWith({bool? completed, String? completedAt, String? updatedAt, int? syncVersion}) {
    return ActionModel(
      clientId: clientId,
      serverId: serverId,
      dayGoal: dayGoal,
      goalId: goalId,
      description: description,
      completed: completed ?? this.completed,
      completedAt: completedAt ?? this.completedAt,
      date: date,
      startTime: startTime,
      endTime: endTime,
      updatedAt: updatedAt ?? this.updatedAt,
      syncVersion: syncVersion ?? this.syncVersion,
      deleted: deleted,
    );
  }
}
