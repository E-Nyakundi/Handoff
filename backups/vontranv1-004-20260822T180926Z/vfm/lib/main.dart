import 'package:firebase_auth/firebase_auth.dart';
import 'package:firebase_core/firebase_core.dart';
import 'package:flutter/material.dart';

import 'app/home_shell.dart';
import 'core/api_client.dart';
import 'features/actions/actions_repository.dart';
import 'features/auth/sign_in_screen.dart';
import 'features/finance/finance_repository.dart';
import 'features/inventory/inventory_repository.dart';
import 'features/transactions/transactions_repository.dart';
import 'features/objectives/objectives_repository.dart';
import 'features/routines/routines_repository.dart';
import 'features/wellbeing/wellbeing_repository.dart';

/// Dev-only config, mirroring the web app's NEXT_PUBLIC_API_BASE_URL /
/// NEXT_PUBLIC_DEV_AUTH_EMAIL env vars. Hardcoded here rather than wired
/// to --dart-define because this slice's job is proving the vertical
/// slice end-to-end, not build tooling — swap to --dart-define (or a
/// proper .env solution) before this goes beyond local testing.
///
/// IMPORTANT — this MUST match how you're running the app:
///   - Physical Android phone (what the build plan's on-device sessions
///     use): your PC's LAN IP, e.g. 'http://192.168.1.42:8000'. Find it
///     with `ipconfig` (Windows) — look for "IPv4 Address" on your WiFi
///     adapter. Phone and PC must be on the same WiFi network. Django
///     must also be listening on 0.0.0.0:8000 (not just 127.0.0.1) and
///     have that IP in DJANGO_ALLOWED_HOSTS — see docker-compose.yml.
///   - Android emulator: 'http://10.0.2.2:8000' (the emulator's alias
///     for host localhost — NOT valid on a real phone).
///   - iOS simulator: 'http://localhost:8000'.
const _apiBaseUrl = 'http://192.168.100.235:8000'; // your PC's LAN IP from ipconfig

/// Set to a real email (e.g. 'you@example.com') ONLY while the backend's
/// FIREBASE_* env vars are unset — matches the web app's
/// NEXT_PUBLIC_DEV_AUTH_EMAIL switch exactly. Backend now has real
/// Firebase creds configured, so this MUST stay null/empty here, or
/// every request will keep 401ing (dev-bypass is disabled server-side
/// whenever real Firebase creds are present — see api/authentication.py).
const _devAuthEmail = null;

/// Real Firebase requires google-services.json (Android, in
/// android/app/) and GoogleService-Info.plist (iOS, in ios/Runner/),
/// downloaded from Firebase Console → Project settings → Your apps.
/// These are NOT included here — generate them for this project
/// (lifeapp-3717f, matching the backend's FIREBASE_PROJECT_ID) and drop
/// them in before running, or Firebase.initializeApp() below will throw.
void main() async {
  WidgetsFlutterBinding.ensureInitialized();
  if (_devAuthEmail == null) {
    await Firebase.initializeApp();
  }
  runApp(const VontranApp());
}

class VontranApp extends StatelessWidget {
  const VontranApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Vontran',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        useMaterial3: true,
        colorScheme: ColorScheme.fromSeed(
          seedColor: const Color(0xFF00D4C8), // teal
          brightness: Brightness.dark,
        ),
        scaffoldBackgroundColor: const Color(0xFF0B0F14), // night
      ),
      home: const _AppRoot(),
    );
  }
}

/// Gates on Firebase auth state exactly like AuthGate.tsx does on web —
/// shows SignInScreen until a user is signed in, then HomeShell. In
/// dev-bypass mode (devAuthEmail set) this never shows the sign-in
/// screen, since there's no real Firebase user to wait for.
class _AppRoot extends StatefulWidget {
  const _AppRoot();

  @override
  State<_AppRoot> createState() => _AppRootState();
}

class _AppRootState extends State<_AppRoot> {
  @override
  Widget build(BuildContext context) {
    if (_devAuthEmail != null) {
      return _buildHome(ApiClient(baseUrl: _apiBaseUrl, devAuthEmail: _devAuthEmail));
    }

    return StreamBuilder<User?>(
      stream: FirebaseAuth.instance.authStateChanges(),
      builder: (context, snapshot) {
        if (snapshot.connectionState == ConnectionState.waiting) {
          return const Scaffold(body: Center(child: CircularProgressIndicator()));
        }
        if (snapshot.data == null) {
          return SignInScreen(onSignedIn: () => setState(() {}));
        }
        return _buildHome(ApiClient(baseUrl: _apiBaseUrl, devAuthEmail: null));
      },
    );
  }

  Widget _buildHome(ApiClient apiClient) {
    return HomeShell(
      actionsRepository: ActionsRepository(apiClient),
      objectivesRepository: ObjectivesRepository(apiClient),
      routinesRepository: RoutinesRepository(apiClient),
      financeRepository: FinanceRepository(apiClient),
      wellbeingRepository: WellbeingRepository(apiClient),
      inventoryRepository: InventoryRepository(apiClient),
      transactionsRepository: TransactionsRepository(apiClient),
    );
  }
}
