import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:jerry/api/jerry_api.dart';
import 'package:jerry/memory/memory_screen.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  testWidgets('memory sources start off and forget asks for FORGET', (tester) async {
    final api = MemoryJerryApi()
      ..learned.add({'id': 'mem-1', 'kind': 'routine', 'content': 'Usually opens Primavera around 08:00 on laptop 2.'});
    await tester.pumpWidget(
      MaterialApp(
        home: MemoryScreen(
          api: api,
          session: const AccountSession(token: 'token', userId: 'user', email: 'ada@example.com'),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.textContaining('Primavera'), findsOneWidget);
    expect(tester.widget<SwitchListTile>(find.byKey(const Key('memory-pause'))).value, isFalse);
    expect(tester.widget<SwitchListTile>(find.byKey(const Key('source-folders'))).value, isFalse);
    expect(tester.widget<SwitchListTile>(find.byKey(const Key('source-email'))).value, isFalse);
    await tester.ensureVisible(find.byKey(const Key('memory-forget')));
    expect(tester.widget<TextField>(find.byKey(const Key('memory-forget'))).controller!.text, isEmpty);
    await tester.ensureVisible(find.byKey(const Key('memory-forget-confirm')));
    await tester.tap(find.byKey(const Key('memory-forget-confirm')));
    await tester.pump();
    expect(find.textContaining('Nothing was deleted'), findsOneWidget);
    expect(api.learned, hasLength(1));
    await tester.ensureVisible(find.byKey(const Key('memory-forget')));
    await tester.enterText(find.byKey(const Key('memory-forget')), 'FORGET');
    await tester.ensureVisible(find.byKey(const Key('memory-forget-confirm')));
    await tester.tap(find.byKey(const Key('memory-forget-confirm')));
    await tester.pumpAndSettle();
    expect(api.learned, isEmpty);
    expect(find.text('Nothing learned yet.'), findsOneWidget);
    await tester.ensureVisible(find.byKey(const Key('source-folders')));
    await tester.tap(find.byKey(const Key('source-folders')));
    await tester.pump();
    expect(api.memorySources['folders'], isTrue);
    expect(api.memorySources['email'], isFalse);
  });
}
