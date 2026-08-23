// test/widget_test.dart
import 'package:flutter_test/flutter_test.dart';

import 'package:vontran/main.dart';

void main() {
  testWidgets('App builds without crashing', (WidgetTester tester) async {
    await tester.pumpWidget(const VontranApp());
    // Actions screen calls the API on init, which will throw (no
    // backend reachable in a widget test) — that's expected here.
    // This test only confirms the widget tree builds, not that data
    // loads successfully.
    await tester.pump();
  });
}