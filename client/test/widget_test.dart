import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:jerry/main.dart';
import 'package:jerry/product.dart';

void main() {
  test('the product name is not a hard-coded assistant name', () {
    expect(productName, 'JERRY');
    expect(assistantDisplayNameIsHardcoded, isFalse);
  });

  testWidgets('home explains that the assistant name is chosen, not preset', (tester) async {
    await tester.pumpWidget(const JerryApp());

    expect(find.text('JERRY'), findsOneWidget);
    expect(find.textContaining('not preset'), findsOneWidget);
    expect(find.textContaining("I'm Jerry"), findsNothing);
    expect(find.textContaining('I am Jerry'), findsNothing);
    expect(find.text('Your name is Jerry'), findsNothing);

    await tester.tap(find.text('Settings'));
    await tester.pumpAndSettle();

    expect(find.text('Language model'), findsOneWidget);
    expect(find.textContaining('No key is included'), findsOneWidget);
    expect(find.text('Light'), findsOneWidget);

    await tester.tap(find.text('Light'));
    await tester.pumpAndSettle();

    final app = tester.widget<MaterialApp>(find.byType(MaterialApp));
    expect(app.themeMode, ThemeMode.light);
  });
}
