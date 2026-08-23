/// Mirrors `mpesa/api_serializers.py`'s `TransactionSerializer`
/// field-for-field. Read-only, API-only — deliberately no local SQLite
/// table and no `clientId`/`syncVersion` scaffolding like every other
/// domain's model, because a Transaction is a real M-Pesa ledger entry
/// (STK Push initiate/callback flow only, never client-asserted) and
/// the build plan (§3.4) already flags it for a different — event-
/// sourced/append-only — reconciliation strategy than the versioned-
/// record one every other domain uses here, not yet designed. Adding
/// an ad hoc local cache tonight would mean inventing that strategy
/// rather than following it, so this mirrors the web client's own
/// choice: fetch on demand, page for real, don't persist offline.
/// `raw_callback_payload` is excluded from the serializer (internal
/// audit field) so it isn't here either.
class TransactionModel {
  TransactionModel({
    required this.serverId,
    required this.amount,
    required this.phoneNumber,
    this.direction,
    this.mpesaReceiptNumber,
    required this.status,
    this.financialGoalServerId,
    required this.createdAt,
    required this.updatedAt,
  });

  final int serverId;
  final String amount; // kept as String, same reasoning as FinancialGoalModel — no float rounding on money
  final String phoneNumber;
  final String? direction; // 'IN' | 'OUT'
  final String? mpesaReceiptNumber;
  final String status; // 'PENDING' | 'SUCCESS' | 'FAILED'
  final int? financialGoalServerId;
  final String createdAt;
  final String updatedAt;

  static const statusLabels = {
    'PENDING': 'Pending',
    'SUCCESS': 'Success',
    'FAILED': 'Failed',
  };

  factory TransactionModel.fromApi(Map<String, dynamic> json) {
    return TransactionModel(
      serverId: json['id'] as int,
      amount: json['amount'] as String? ?? '0',
      phoneNumber: json['phone_number'] as String? ?? '',
      direction: json['direction'] as String?,
      mpesaReceiptNumber: json['mpesa_receipt_number'] as String?,
      status: json['status'] as String? ?? 'PENDING',
      financialGoalServerId: json['financial_goal'] as int?,
      createdAt: json['created_at'] as String? ?? '',
      updatedAt: json['updated_at'] as String? ?? '',
    );
  }

  /// Mirrors the web client's `formatAmount()` — `+`/`-` sign from
  /// direction, KES prefix, raw decimal string (no float parsing).
  String get formattedAmount {
    final sign = direction == 'OUT' ? '-' : (direction == 'IN' ? '+' : '');
    return '${sign}KES $amount';
  }
}

/// One page of transactions plus the `next` URL to follow for more —
/// mirrors the web client's `Paginated<MpesaTransaction>` shape.
class TransactionsPage {
  TransactionsPage({required this.results, required this.next});

  final List<TransactionModel> results;
  final String? next;

  factory TransactionsPage.fromApi(Map<String, dynamic> json) {
    final results = (json['results'] as List)
        .cast<Map<String, dynamic>>()
        .map(TransactionModel.fromApi)
        .toList();
    return TransactionsPage(results: results, next: json['next'] as String?);
  }
}
