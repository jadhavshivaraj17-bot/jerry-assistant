import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:jerry/api/jerry_api.dart';
import 'package:jerry/pilot/pilot_screen.dart';

void main() {
  testWidgets('apply and buy wait for the word', (tester) async {
    final api = MemoryJerryApi();
    await tester.pumpWidget(
      MaterialApp(
        home: PilotScreen(
          api: api,
          session: const AccountSession(token: 'token', userId: 'user', email: 'ada@example.com'),
        ),
      ),
    );
    expect(tester.widget<TextField>(find.byKey(const Key('pilot-cv'))).controller!.text, isEmpty);
    expect(tester.widget<TextField>(find.byKey(const Key('pilot-apply-confirm'))).controller!.text, isEmpty);
    expect(tester.widget<TextField>(find.byKey(const Key('pilot-post-confirm'))).controller!.text, isEmpty);
    expect(tester.widget<TextField>(find.byKey(const Key('pilot-call-confirm'))).controller!.text, isEmpty);
    expect(tester.widget<TextField>(find.byKey(const Key('pilot-buy-confirm'))).controller!.text, isEmpty);
    expect(tester.widget<SwitchListTile>(find.byKey(const Key('pilot-auto'))).value, isFalse);
    expect(tester.widget<SwitchListTile>(find.byKey(const Key('pilot-recording'))).value, isFalse);
    expect(tester.widget<SwitchListTile>(find.byKey(const Key('account-instagram'))).value, isFalse);
    expect(tester.widget<SwitchListTile>(find.byKey(const Key('account-linkedin'))).value, isFalse);
    expect(tester.widget<SwitchListTile>(find.byKey(const Key('account-youtube'))).value, isFalse);
    expect(find.textContaining("LinkedIn's terms"), findsOneWidget);
    expect(find.text('Spending limit: 0'), findsOneWidget);

    await tester.ensureVisible(find.byKey(const Key('pilot-apply')));
    await tester.tap(find.byKey(const Key('pilot-apply')));
    await tester.pumpAndSettle();
    expect(find.textContaining('Nothing was sent'), findsOneWidget);
    expect(api.pilotSubmissions, isEmpty);

    await tester.enterText(find.byKey(const Key('pilot-apply-confirm')), 'APPLY');
    await tester.ensureVisible(find.byKey(const Key('pilot-apply')));
    await tester.tap(find.byKey(const Key('pilot-apply')));
    await tester.pumpAndSettle();
    expect(find.textContaining('ready_to_open'), findsOneWidget);
    expect(api.pilotSubmissions, isEmpty);

    await tester.ensureVisible(find.byKey(const Key('pilot-buy')));
    await tester.tap(find.byKey(const Key('pilot-buy')));
    await tester.pumpAndSettle();
    expect(find.textContaining('Nothing was bought'), findsOneWidget);

    await tester.enterText(find.byKey(const Key('pilot-buy-confirm')), 'BUY');
    await tester.ensureVisible(find.byKey(const Key('pilot-buy')));
    await tester.tap(find.byKey(const Key('pilot-buy')));
    await tester.pumpAndSettle();
    expect(find.textContaining('over the spending limit'), findsOneWidget);
    expect(api.pilotSubmissions, isEmpty);
  });
}
