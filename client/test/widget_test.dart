import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:jerry/main.dart';
import 'package:jerry/onboarding/controller.dart';
import 'package:jerry/onboarding/onboarding_copy.dart';
import 'package:jerry/onboarding/wake_check.dart';
import 'package:jerry/product.dart';
import 'package:jerry/speech/speech_preview.dart';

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

  test('a person name can be 60 characters, including a blocked assistant name', () {
    expect(OnboardingCopy.normalizePerson('Siri'), 'Siri');
    expect(OnboardingCopy.normalizePerson('A' * 60), 'A' * 60);
    expect(OnboardingCopy.normalizePerson('A' * 61), isNull);
    expect(OnboardingCopy.normalizeAssistant('A' * 21), isNull);
    expect(OnboardingCopy.isBlocked('Siri'), isTrue);
  });

  test('wake checks warn on short names and block other assistants', () {
    final hey = WakeCheck.assess('Hey Nova');
    expect(hey.ok, isTrue);
    expect(hey.risk, 'low');
    expect(WakeCheck.assess('Nova').ok, isTrue);

    final short = WakeCheck.assess('Hey Jo');
    expect(short.ok, isFalse);
    expect(short.blocked, isFalse);
    expect(short.risk, 'high');

    expect(WakeCheck.assess('Hey Siri').blocked, isTrue);
    expect(WakeCheck.assess('Alexa').blocked, isTrue);
    expect(WakeCheck.assess('Okay').blocked, isTrue);
    final medium = WakeCheck.assess('Okay Atlas');
    expect(medium.ok, isTrue);
    expect(medium.risk, 'medium');
  });

  test('quick setup asks what to call you before the summary', () {
    final setup = DemoOnboarding();
    setup.quickSetup();
    expect(setup.snapshot.step, 'user_name');
    expect(setup.snapshot.prompt, OnboardingCopy.userName);
    expect(setup.snapshot.assistantName, 'Buddy');
    expect(setup.snapshot.wakePhrase, 'Hey Buddy');

    setup.skipUserName();
    expect(setup.snapshot.step, 'summary');
    expect(setup.snapshot.userName, isNull);
    expect(setup.snapshot.wakePhrase, 'Hey Buddy');
  });

  test('say it again keeps the pronunciation and a correction replaces it', () {
    final setup = DemoOnboarding();
    setup.chooseVariant('full');
    setup.togglePersonality('Futuristic');
    setup.continuePersonality();
    setup.submitUtterance('Nova it is.');
    setup.setUserName('Alex');
    expect(setup.snapshot.step, 'voice');

    final first = setup.playPreview();
    expect(first, "Hi Alex. I'm Nova. What should we take care of?");
    setup.savePronunciation('Noor');
    expect(setup.snapshot.assistantName, 'Nova');
    expect(setup.snapshot.pronunciation, 'Noor');
    expect(setup.snapshot.spokenLine, contains('Noor'));
    expect(setup.snapshot.spokenLine, isNot(contains('Nova')));

    final again = setup.sayItAgain();
    expect(again, contains('Noor'));
    expect(setup.snapshot.pronunciation, 'Noor');

    setup.thatsWrong();
    expect(setup.snapshot.pronunciationPrompt, 'How should I say it?');
    expect(setup.snapshot.spokenLine, isNull);
    expect(setup.snapshot.pronunciation, 'Noor');

    setup.savePronunciation('Nour');
    expect(setup.snapshot.pronunciation, 'Nour');
    expect(setup.snapshot.spokenLine, contains('Nour'));
  });

  testWidgets('quick setup summary leads home and settings', (tester) async {
    await tester.pumpWidget(const JerryApp());
    await tester.tap(find.text('Quick setup'));
    await tester.pumpAndSettle();

    expect(find.text('What would you like me to call you?'), findsWidgets);
    expect(find.text('Skip for now'), findsOneWidget);
    await tester.tap(find.text('Skip for now'));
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

  testWidgets('the voice step speaks a preview and accepts a pronunciation', (tester) async {
    final speech = MemorySpeech();
    await tester.pumpWidget(JerryApp(speech: speech));
    await tester.tap(find.text('Set up step by step'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Futuristic'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Continue'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('assistant-utterance')), 'Nova it is.');
    await tester.tap(find.text('Send'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('user-name-field')), 'Alex');
    await tester.tap(find.text('Continue'));
    await tester.pumpAndSettle();

    await tester.ensureVisible(find.text('Play preview'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Play preview'));
    await tester.pumpAndSettle();

    expect(speech.lines, hasLength(1));
    expect(speech.lines.single.text, "Hi Alex. I'm Nova. What should we take care of?");
    expect(speech.lines.single.speed, 1.0);
    expect(find.byKey(const Key('spoken-line')), findsOneWidget);

    await tester.ensureVisible(find.text('Say it again'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Say it again'));
    await tester.pumpAndSettle();
    expect(speech.lines, hasLength(2));
    expect(speech.lines.last.text, speech.lines.first.text);

    await tester.ensureVisible(find.text("That's wrong"));
    await tester.pumpAndSettle();
    await tester.tap(find.text("That's wrong"));
    await tester.pumpAndSettle();
    expect(find.text('How should I say it?'), findsOneWidget);
    expect(find.byKey(const Key('spoken-line')), findsNothing);

    await tester.ensureVisible(find.byKey(const Key('pronunciation-field')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('pronunciation-field')), 'Noor');
    await tester.ensureVisible(find.text('Use this pronunciation'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Use this pronunciation'));
    await tester.pumpAndSettle();

    expect(speech.lines.last.text, contains('Noor'));
    expect(speech.lines.last.text.contains('Nova'), isFalse);
    expect(find.textContaining('Hey Nova'), findsWidgets);
  });
}
