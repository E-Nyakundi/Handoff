/// Mirrors `Finance_Wealth/api_serializers.py`'s `FinancialGoalSerializer`
/// field-for-field, same discipline as `RoutineModel`. Full CRUD — like
/// Routines (and unlike Objectives), `FinancialGoalViewSet` is a plain
/// `ModelViewSet` with no tree gating creation.
///
/// `target_amount`/`current_amount` are kept as `String` (not `double`)
/// end-to-end — local DB, API body, and display — to preserve the exact
/// decimal precision the backend's `DecimalField` sends, rather than
/// risking float rounding on a money value. `finance_screen.dart` only
/// parses to `double` at the very last step, for display formatting.
class FinancialGoalModel {
  FinancialGoalModel({
    required this.clientId,
    this.serverId,
    required this.name,
    this.category,
    required this.targetAmount,
    required this.currentAmount,
    this.targetDate,
    this.progressPercentage,
    this.remainingAmount,
    required this.updatedAt,
    required this.syncVersion,
    this.deleted = false,
  });

  final String clientId;
  final int? serverId;
  final String name;
  final String? category;
  final String targetAmount;
  final String currentAmount;
  final String? targetDate; // yyyy-MM-dd
  final double? progressPercentage;
  final String? remainingAmount;
  final String updatedAt;
  final int syncVersion;
  final bool deleted;

  /// Mirrors `FinancialGoal.CATEGORY_CHOICES` on the backend.
  static const categories = [
    'savings',
    'investment',
    'debt_payoff',
    'emergency_fund',
    'purchase',
    'other',
  ];

  factory FinancialGoalModel.fromLocalRow(Map<String, Object?> row) {
    return FinancialGoalModel(
      clientId: row['client_id'] as String,
      serverId: row['server_id'] as int?,
      name: row['name'] as String,
      category: row['category'] as String?,
      targetAmount: row['target_amount'] as String,
      currentAmount: row['current_amount'] as String,
      targetDate: row['target_date'] as String?,
      progressPercentage: (row['progress_percentage'] as num?)?.toDouble(),
      remainingAmount: row['remaining_amount'] as String?,
      updatedAt: row['updated_at'] as String,
      syncVersion: row['sync_version'] as int,
      deleted: (row['deleted'] as int) == 1,
    );
  }

  Map<String, Object?> toLocalRow() => {
        'client_id': clientId,
        'server_id': serverId,
        'name': name,
        'category': category,
        'target_amount': targetAmount,
        'current_amount': currentAmount,
        'target_date': targetDate,
        'progress_percentage': progressPercentage,
        'remaining_amount': remainingAmount,
        'updated_at': updatedAt,
        'sync_version': syncVersion,
        'deleted': deleted ? 1 : 0,
      };

  factory FinancialGoalModel.fromApi(Map<String, dynamic> json, {required String clientId}) {
    return FinancialGoalModel(
      clientId: clientId,
      serverId: json['id'] as int?,
      name: json['name'] as String? ?? '',
      category: json['category'] as String?,
      targetAmount: json['target_amount']?.toString() ?? '0',
      currentAmount: json['current_amount']?.toString() ?? '0',
      targetDate: json['target_date'] as String?,
      progressPercentage: (json['progress_percentage'] as num?)?.toDouble(),
      remainingAmount: json['remaining_amount']?.toString(),
      updatedAt: DateTime.now().toIso8601String(),
      syncVersion: 0,
    );
  }

  /// Body shape for create/update calls — mirrors the serializer's
  /// writable fields only (`progress_percentage`/`remaining_amount` are
  /// `SerializerMethodField`s, always server-computed, never sent).
  Map<String, dynamic> toApiBody() => {
        'name': name,
        'category': category,
        'target_amount': targetAmount,
        'current_amount': currentAmount,
        'target_date': targetDate,
      };

  FinancialGoalModel copyWith({
    String? name,
    String? category,
    String? targetAmount,
    String? currentAmount,
    String? targetDate,
    double? progressPercentage,
    String? remainingAmount,
    String? updatedAt,
    int? syncVersion,
    int? serverId,
    bool? deleted,
  }) {
    return FinancialGoalModel(
      clientId: clientId,
      serverId: serverId ?? this.serverId,
      name: name ?? this.name,
      category: category ?? this.category,
      targetAmount: targetAmount ?? this.targetAmount,
      currentAmount: currentAmount ?? this.currentAmount,
      targetDate: targetDate ?? this.targetDate,
      progressPercentage: progressPercentage ?? this.progressPercentage,
      remainingAmount: remainingAmount ?? this.remainingAmount,
      updatedAt: updatedAt ?? this.updatedAt,
      syncVersion: syncVersion ?? this.syncVersion,
      deleted: deleted ?? this.deleted,
    );
  }
}
