/// Mirrors `Time_Manager/api_serializers.py`'s `GoalsSerializer` field-for-
/// field (same discipline as `ActionModel`). Read-only in this slice —
/// the serializer's own docstring says the full Yearly->Monthly->Weekly
/// ->Day tree isn't exposed via a mutation-friendly shape yet on mobile,
/// so there's nothing here beyond browse/list.
class ObjectiveModel {
  ObjectiveModel({
    required this.clientId,
    this.serverId,
    required this.name,
    this.description,
    this.category,
    this.startYear,
    this.endYear,
    this.progressPercentage,
    this.currentStreak,
    required this.updatedAt,
    required this.syncVersion,
    this.deleted = false,
  });

  final String clientId;
  final int? serverId;
  final String name;
  final String? description;
  final String? category;
  final int? startYear;
  final int? endYear;
  final double? progressPercentage;
  final int? currentStreak;
  final String updatedAt;
  final int syncVersion;
  final bool deleted;

  factory ObjectiveModel.fromLocalRow(Map<String, Object?> row) {
    return ObjectiveModel(
      clientId: row['client_id'] as String,
      serverId: row['server_id'] as int?,
      name: row['name'] as String,
      description: row['description'] as String?,
      category: row['category'] as String?,
      startYear: row['start_year'] as int?,
      endYear: row['end_year'] as int?,
      progressPercentage: (row['progress_percentage'] as num?)?.toDouble(),
      currentStreak: row['current_streak'] as int?,
      updatedAt: row['updated_at'] as String,
      syncVersion: row['sync_version'] as int,
      deleted: (row['deleted'] as int) == 1,
    );
  }

  Map<String, Object?> toLocalRow() => {
        'client_id': clientId,
        'server_id': serverId,
        'name': name,
        'description': description,
        'category': category,
        'start_year': startYear,
        'end_year': endYear,
        'progress_percentage': progressPercentage,
        'current_streak': currentStreak,
        'updated_at': updatedAt,
        'sync_version': syncVersion,
        'deleted': deleted ? 1 : 0,
      };

  factory ObjectiveModel.fromApi(Map<String, dynamic> json, {required String clientId}) {
    return ObjectiveModel(
      clientId: clientId,
      serverId: json['id'] as int?,
      name: json['name'] as String? ?? '',
      description: json['description'] as String?,
      category: json['category'] as String?,
      startYear: json['start_year'] as int?,
      endYear: json['end_year'] as int?,
      progressPercentage: (json['progress_percentage'] as num?)?.toDouble(),
      currentStreak: json['current_streak'] as int?,
      updatedAt: DateTime.now().toIso8601String(),
      syncVersion: 0,
    );
  }
}
