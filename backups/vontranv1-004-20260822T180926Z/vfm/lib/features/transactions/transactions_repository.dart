import '../../core/api_client.dart';
import 'transaction_model.dart';

/// Thin, online-only wrapper around the two read-only endpoints — no
/// local-first contract here (see `TransactionModel`'s docstring for
/// why). `TransactionsScreen` calls this directly on load and on
/// "load more"; a failure just surfaces as an error, there's no local
/// fallback to show.
class TransactionsRepository {
  TransactionsRepository(this._apiClient);

  final ApiClient _apiClient;

  Future<TransactionsPage> firstPage() async {
    final json = await _apiClient.listTransactions();
    return TransactionsPage.fromApi(json);
  }

  Future<TransactionsPage> page(String url) async {
    final json = await _apiClient.fetchTransactionsPage(url);
    return TransactionsPage.fromApi(json);
  }
}
