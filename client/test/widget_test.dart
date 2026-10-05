import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:jerry/main.dart';
import 'package:jerry/onboarding/controller.dart';
import 'package:jerry/onboarding/onboarding_copy.dart';
import 'package:jerry/product.dart';

void main() {
  test('the product name is not a hard-coded assistant name', () {
    expect(productName, 'JERRY');
    expect(assistantDisplayNameIsHardcoded, isFalse);
  });

  test('the setup dialogue matches the service lines', () {
    final setup = DemoOnboarding();
    setup.chooseVariant('full');
    setup.togglePersonality('Futuristic');
    setup.continuePersonality();
    expect(setup.snapshot.proposal, 'Nova');
    expect(setup.snapshot.prompt, 'How about Nova?');

    setup.submitUtterance('Nova it is.');
    expect(setup.snapshot.reply, 'Nova it is.');
    expect(setup.snapshot.prompt, OnboardingCopy.userName);
    expect(setup.snapshot.assistantName, 'Nova');

    setup.setUserName('Alex');
    expect(
      setup.snapshot.reply,
      "Nice to meet you, Alex. I'm Nova. Let's get things done.",
    );
    expect(setup.snapshot.step, 'voice');

    setup.submitUtterance('Alexa it is.');
    expect(setup.snapshot.step, 'voice');
    expect(setup.snapshot.assistantName, 'Nova');
  });

  test('choose another does not replace the stored name', () {
    final setup = DemoOnboarding();
    setup.chooseVariant('commercial');
    expect(setup.snapshot.stepCount, 7);
    setup.togglePersonality('Futuristic');
    setup.continuePersonality();
    setup.chooseAnother();
    expect(setup.snapshot.proposal, isNot('Nova'));
    expect(setup.snapshot.assistantName, isNull);
    expect(setup.snapshot.step, 'ai_name_proposal');
  });

  testWidgets('welcome says the assistant name is not preset', (tester) async {
    await tester.pumpWidget(const JerryApp());

    expect(find.text('JERRY'), findsOneWidget);
    expect(find.textContaining('not preset'), findsOneWidget);
    expect(find.textContaining("I'm Jerry"), findsNothing);
    expect(find.text('Set up step by step'), findsOneWidget);
    expect(find.text('Shorter setup'), findsOneWidget);
    expect(find.text('Quick setup'), findsOneWidget);
  });

  testWidgets('Nova it is, then Alex, on the setup screens', (tester) async {
    await tester.pumpWidget(const JerryApp());
    await tester.tap(find.text('Set up step by step'));
    await tester.pumpAndSettle();

    await tester.tap(find.text('Futuristic'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Continue'));
    await tester.pumpAndSettle();

    expect(find.text('How about Nova?'), findsOneWidget);
    await tester.enterText(find.byKey(const Key('assistant-utterance')), 'Nova it is.');
    await tester.tap(find.text('Send'));
    await tester.pumpAndSettle();

    expect(find.text('Nova it is.'), findsOneWidget);
    expect(find.text('What would you like me to call you?'), findsWidgets);
    await tester.enterText(find.byKey(const Key('user-name-field')), 'Alex');
    await tester.tap(find.text('Continue'));
    await tester.pumpAndSettle();

    expect(
      find.text("Nice to meet you, Alex. I'm Nova. Let's get things done."),
      findsOneWidget,
    );
    expect(find.textContaining("I'm Jerry"), findsNothing);
  });

  testWidgets('quick setup summary leads home and settings', (tester) async {
    await tester.pumpWidget(const JerryApp());
    await tester.tap(find.text('Quick setup'));
    await tester.pumpAndSettle();

    expect(find.byKey(const Key('summary-card')), findsOneWidget);
    expect(find.text('Buddy'), findsWidgets);
    expect(find.text('Looks right'), findsOneWidget);
    expect(find.textContaining("I'm Jerry"), findsNothing);

    await tester.ensureVisible(find.text('Looks right'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Looks right'));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text('Go to home'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Go to home'));
    await tester.pumpAndSettle();

    expect(find.text('Personal assistant'), findsOneWidget);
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
