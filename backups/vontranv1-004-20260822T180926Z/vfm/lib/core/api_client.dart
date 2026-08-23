import 'package:dio/dio.dart';
import 'package:firebase_auth/firebase_auth.dart';

/// Talks to the same Django REST API the web app does
/// (docs/API_CONTRACT.md) — deliberately mirrors vontran-web-claude's
/// `src/lib/api-client.ts` auth pattern rather than inventing a new one,
/// so both clients stay provably consistent with `api/authentication.py`.
///
/// Auth: `Authorization: Bearer <token>`.
///   - Production: a real Firebase ID token, via FirebaseAuth.instance
///     .currentUser.getIdToken() — mirrors AuthContext.tsx/api-client.ts's
///     getIdToken() call on web exactly.
///   - Local dev with no Firebase project configured: falls back to
///     `dev:<email>`, matching the backend's dev-bypass and the web
///     app's `NEXT_PUBLIC_DEV_AUTH_EMAIL` — so this client is usable
///     against a local backend before Firebase is wired for mobile.
///
/// Requires Firebase.initializeApp() to have already run in main() before
/// this client makes its first request (see main.dart) — same "call it
/// once at app start" contract firebase_core has on every platform.
///
/// Deliberately NOT handled here, same as the web client's own
/// docstring: this is a CRUD wrapper against Phase 1's API. Offline
/// queuing and retry/backoff belong to the repository layer
/// (`ActionsRepository`) and the Phase 7 sync engine, not this client.
class ApiClient {
  ApiClient({required String baseUrl, this.devAuthEmail})
      : _dio = Dio(BaseOptions(baseUrl: baseUrl)) {
    _dio.interceptors.add(
      InterceptorsWrapper(
        onRequest: (options, handler) async {
          options.headers['Authorization'] = await _authHeader();
          options.headers['Content-Type'] = 'application/json';
          handler.next(options);
        },
      ),
    );
  }

  final Dio _dio;

  /// Set from an env-style build config for now (see main.dart) —
  /// mirrors NEXT_PUBLIC_DEV_AUTH_EMAIL. Leave null/empty once a real
  /// Firebase project is wired, same switch the web app uses.
  final String? devAuthEmail;

  Future<String> _authHeader() async {
    if (devAuthEmail != null && devAuthEmail!.isNotEmpty) {
      return 'Bearer dev:$devAuthEmail';
    }
    final user = FirebaseAuth.instance.currentUser;
    if (user == null) {
      throw StateError(
        'No auth configured: devAuthEmail is unset and no Firebase user '
        'is signed in. Sign in first (see features/auth/sign_in_screen.dart).',
      );
    }
    final token = await user.getIdToken();
    return 'Bearer $token';
  }

  Future<List<Map<String, dynamic>>> listDailyGoals({int pageSize = 100}) async {
    final res = await _dio.get(
      '/api/v1/time-manager/daily-goals/',
      queryParameters: {'page_size': pageSize},
    );
    final results = (res.data['results'] as List).cast<Map<String, dynamic>>();
    return results;
  }

  Future<Map<String, dynamic>> completeDailyGoal(int serverId) async {
    final res = await _dio.post('/api/v1/time-manager/daily-goals/$serverId/complete/');
    return res.data as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> incompleteDailyGoal(int serverId) async {
    final res = await _dio.post('/api/v1/time-manager/daily-goals/$serverId/incomplete/');
    return res.data as Map<String, dynamic>;
  }

  /// Mirrors `api-client.ts`'s `api.timeManager.goals.list()` — flat
  /// Objective list (progress_percentage/current_streak included), not
  /// the nested tree. Read-only in this slice; see `objective_model.dart`.
  Future<List<Map<String, dynamic>>> listGoals({int pageSize = 100}) async {
    final res = await _dio.get(
      '/api/v1/time-manager/goals/',
      queryParameters: {'page_size': pageSize},
    );
    return (res.data['results'] as List).cast<Map<String, dynamic>>();
  }

  /// Routines — full CRUD, mirroring `api.timeManager.routines` on the
  /// web client field-for-field (`RoutineSerializer`).
  Future<List<Map<String, dynamic>>> listRoutines({int pageSize = 100}) async {
    final res = await _dio.get(
      '/api/v1/time-manager/routines/',
      queryParameters: {'page_size': pageSize},
    );
    return (res.data['results'] as List).cast<Map<String, dynamic>>();
  }

  Future<Map<String, dynamic>> createRoutine(Map<String, dynamic> body) async {
    final res = await _dio.post('/api/v1/time-manager/routines/', data: body);
    return res.data as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> updateRoutine(int serverId, Map<String, dynamic> body) async {
    final res = await _dio.patch('/api/v1/time-manager/routines/$serverId/', data: body);
    return res.data as Map<String, dynamic>;
  }

  Future<void> deleteRoutine(int serverId) async {
    await _dio.delete('/api/v1/time-manager/routines/$serverId/');
  }

  /// Finance — `FinancialGoal` CRUD, mirrors `api.finance.goals` on the
  /// web client field-for-field (`FinancialGoalSerializer`).
  Future<List<Map<String, dynamic>>> listFinancialGoals({int pageSize = 100}) async {
    final res = await _dio.get(
      '/api/v1/finance/goals/',
      queryParameters: {'page_size': pageSize},
    );
    return (res.data['results'] as List).cast<Map<String, dynamic>>();
  }

  Future<Map<String, dynamic>> createFinancialGoal(Map<String, dynamic> body) async {
    final res = await _dio.post('/api/v1/finance/goals/', data: body);
    return res.data as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> updateFinancialGoal(int serverId, Map<String, dynamic> body) async {
    final res = await _dio.patch('/api/v1/finance/goals/$serverId/', data: body);
    return res.data as Map<String, dynamic>;
  }

  Future<void> deleteFinancialGoal(int serverId) async {
    await _dio.delete('/api/v1/finance/goals/$serverId/');
  }

  /// WellBeing — `JournalEntry` CRUD, mirrors `api.wellbeing.journal` on
  /// the web client field-for-field (`JournalEntrySerializer`), text/
  /// self-rating fields only. `image`/`video`/`audio`/`document` need
  /// multipart upload, which this client's JSON-only `_dio` instance
  /// doesn't support — same scope gap the web app already carries, not
  /// a new one introduced here.
  Future<List<Map<String, dynamic>>> listJournalEntries({int pageSize = 100}) async {
    final res = await _dio.get(
      '/api/v1/wellbeing/journal/',
      queryParameters: {'page_size': pageSize},
    );
    return (res.data['results'] as List).cast<Map<String, dynamic>>();
  }

  Future<Map<String, dynamic>> createJournalEntry(Map<String, dynamic> body) async {
    final res = await _dio.post('/api/v1/wellbeing/journal/', data: body);
    return res.data as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> updateJournalEntry(int serverId, Map<String, dynamic> body) async {
    final res = await _dio.patch('/api/v1/wellbeing/journal/$serverId/', data: body);
    return res.data as Map<String, dynamic>;
  }

  Future<void> deleteJournalEntry(int serverId) async {
    await _dio.delete('/api/v1/wellbeing/journal/$serverId/');
  }

  /// Inventory — `Category`/`Item` CRUD, mirrors `api.inventory` on the
  /// web client field-for-field (`CategorySerializer`/`ItemSerializer`).
  Future<List<Map<String, dynamic>>> listInventoryCategories({int pageSize = 100}) async {
    final res = await _dio.get(
      '/api/v1/inventory/categories/',
      queryParameters: {'page_size': pageSize},
    );
    return (res.data['results'] as List).cast<Map<String, dynamic>>();
  }

  Future<Map<String, dynamic>> createInventoryCategory(Map<String, dynamic> body) async {
    final res = await _dio.post('/api/v1/inventory/categories/', data: body);
    return res.data as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> updateInventoryCategory(int serverId, Map<String, dynamic> body) async {
    final res = await _dio.patch('/api/v1/inventory/categories/$serverId/', data: body);
    return res.data as Map<String, dynamic>;
  }

  Future<void> deleteInventoryCategory(int serverId) async {
    await _dio.delete('/api/v1/inventory/categories/$serverId/');
  }

  Future<List<Map<String, dynamic>>> listInventoryItems({int pageSize = 100, int? categoryId}) async {
    final res = await _dio.get(
      '/api/v1/inventory/items/',
      queryParameters: {
        'page_size': pageSize,
        if (categoryId != null) 'category': categoryId,
      },
    );
    return (res.data['results'] as List).cast<Map<String, dynamic>>();
  }

  Future<Map<String, dynamic>> createInventoryItem(Map<String, dynamic> body) async {
    final res = await _dio.post('/api/v1/inventory/items/', data: body);
    return res.data as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> updateInventoryItem(int serverId, Map<String, dynamic> body) async {
    final res = await _dio.patch('/api/v1/inventory/items/$serverId/', data: body);
    return res.data as Map<String, dynamic>;
  }

  Future<void> deleteInventoryItem(int serverId) async {
    await _dio.delete('/api/v1/inventory/items/$serverId/');
  }

  /// Transactions — read-only (`TransactionViewSet` only mixes in
  /// `ListModelMixin`/`RetrieveModelMixin`; a Transaction is only ever
  /// written by the real STK Push initiate/callback flow, never
  /// client-asserted). Mirrors `api.finance.mpesa.transactions` on the
  /// web client: real DRF pagination via `next`, not a page_size=100
  /// flat fetch — a transaction ledger is append-only and can genuinely
  /// outgrow that. No server-side status filter (the backend doesn't
  /// offer one); `TransactionsScreen` filters client-side, same as the
  /// web page.
  Future<Map<String, dynamic>> listTransactions({int pageSize = 50}) async {
    final res = await _dio.get(
      '/api/v1/mpesa/transactions/',
      queryParameters: {'page_size': pageSize},
    );
    return res.data as Map<String, dynamic>;
  }

  /// Follows a DRF `next` pagination URL verbatim — those URLs already
  /// carry the right query params, so this is a raw GET against the
  /// absolute URL rather than rebuilding one, same as the web client's
  /// `page(url)`.
  Future<Map<String, dynamic>> fetchTransactionsPage(String url) async {
    final res = await _dio.get(url);
    return res.data as Map<String, dynamic>;
  }
}
