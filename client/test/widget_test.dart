import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:jerry/api/jerry_api.dart';
import 'package:jerry/main.dart';
import 'package:jerry/onboarding/controller.dart';
import 'package:jerry/onboarding/onboarding_copy.dart';
import 'package:jerry/onboarding/wake_check.dart';
import 'package:jerry/product.dart';
import 'package:jerry/session/account_home.dart';
import 'package:jerry/session/device_llm.dart';
import 'package:jerry/session/token_store.dart';
import 'package:jerry/speech/speech_engine.dart';
import 'package:jerry/speech/speech_preview.dart';
import 'package:jerry/speech/voice_match.dart';
import 'package:jerry/text/bidi.dart';

Future<void> openAdvanced(WidgetTester tester) async {
  await tester.ensureVisible(find.byKey(const Key('setup-advanced')));
  await tester.pumpAndSettle();
  await tester.tap(find.byKey(const Key('setup-advanced')));
  await tester.pumpAndSettle();
}

Future<void> openAccountSettings(WidgetTester tester) async {
  await tester.tap(find.byKey(const Key('open-settings')));
  await tester.pumpAndSettle();
}

Future<void> scrollTo(WidgetTester tester, Finder finder) async {
  final list = find.byKey(const Key('account-home-list'));
  for (var step = 0; step < 24 && finder.evaluate().isEmpty; step++) {
    await tester.drag(list, const Offset(0, -350));
    await tester.pumpAndSettle();
  }
  await tester.ensureVisible(finder);
  await tester.pumpAndSettle();
}

Future<void> chooseOwnMachine(WidgetTester tester) async {
  await openAdvanced(tester);
  await tester.ensureVisible(find.text('On my own machine'));
  await tester.pumpAndSettle();
  await tester.tap(find.text('On my own machine'));
  await tester.pumpAndSettle();
}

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

  testWidgets('personal setup is one screen', (tester) async {
    await tester.pumpWidget(const JerryApp());

    expect(find.text('JERRY'), findsOneWidget);
    expect(find.textContaining('Step '), findsNothing);
    expect(find.textContaining('not preset'), findsNothing);
    expect(find.byKey(const Key('personal-setup')), findsOneWidget);
    expect(find.textContaining("I'm Jerry"), findsNothing);
    expect(find.byKey(const Key('personal-sign-in')), findsOneWidget);
    expect(find.byKey(const Key('personal-relay-url')), findsOneWidget);
    expect(find.text('Set up step by step'), findsNothing);
    await openAdvanced(tester);
    expect(find.text('Set up step by step'), findsOneWidget);
    expect(find.text('Shorter setup'), findsOneWidget);
    expect(find.text('Quick setup'), findsOneWidget);
    expect(find.text('JERRY cloud'), findsOneWidget);
    expect(find.textContaining('will not pick one'), findsOneWidget);
    await tester.ensureVisible(find.text('Quick setup'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Quick setup'));
    await tester.pumpAndSettle();
    expect(find.textContaining('will not pick one'), findsOneWidget);
  });

  test('setup cannot finish until the relay is chosen, and a device name can be added', () {
    final setup = DemoOnboarding();
    setup.quickSetup();
    setup.skipUserName();
    setup.finish();
    expect(setup.snapshot.ready, isFalse);
    expect(setup.snapshot.error, contains('own machine'));
    setup.chooseRelay('hosted');
    expect(setup.snapshot.relayUrl, hostedRelayUrl);
    setup.addDevice('Home laptop');
    expect(setup.snapshot.devices, contains('Home laptop'));
    setup.finish();
    expect(setup.snapshot.ready, isFalse);
    expect(setup.snapshot.error, contains('Not now'));
    setup.skipModel();
    setup.finish();
    expect(setup.snapshot.ready, isTrue);
    expect(setup.snapshot.relayMode, 'hosted');
  });

  testWidgets('Nova it is, then Alex, on the setup screens', (
    tester,
  ) async {
    await tester.pumpWidget(const JerryApp());
    await chooseOwnMachine(tester);
    await tester.ensureVisible(find.text('Set up step by step'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Set up step by step'));
    await tester.pumpAndSettle();

    await tester.tap(find.text('Futuristic'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Continue'));
    await tester.pumpAndSettle();

    expect(find.text('How about Nova?'), findsOneWidget);
    await tester.enterText(
      find.byKey(const Key('assistant-utterance')),
      'Nova it is.',
    );
    await tester.tap(find.text('Send'));
    await tester.pumpAndSettle();

    expect(find.text('Nova it is.'), findsOneWidget);
    expect(find.text('What would you like me to call you?'), findsWidgets);
    await tester.enterText(
      find.byKey(const Key('user-name-field')),
      'Alex',
    );
    await tester.tap(find.text('Continue'));
    await tester.pumpAndSettle();

    expect(
      find.text("Nice to meet you, Alex. I'm Nova. Let's get things done."),
      findsOneWidget,
    );
    expect(find.textContaining("I'm Jerry"), findsNothing);
  });

  test(
    'a person name can be 60 characters, including a blocked assistant name',
    () {
      expect(OnboardingCopy.normalizePerson('Siri'), 'Siri');
      expect(OnboardingCopy.normalizePerson('A' * 60), 'A' * 60);
      expect(OnboardingCopy.normalizePerson('A' * 61), isNull);
      expect(OnboardingCopy.normalizeAssistant('A' * 21), isNull);
      expect(OnboardingCopy.isBlocked('Siri'), isTrue);
    },
  );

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
    tester.view.physicalSize = const Size(800, 3000);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(const JerryApp());
    await chooseOwnMachine(tester);
    await tester.ensureVisible(find.text('Quick setup'));
    await tester.pumpAndSettle();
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
    expect(
      tester
          .widget<FilledButton>(
            find.widgetWithText(FilledButton, 'Looks right'),
          )
          .onPressed,
      isNull,
    );

    await tester.ensureVisible(find.byKey(const Key('model-skip')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('model-skip')));
    await tester.pumpAndSettle();
    expect(find.text('Not now'), findsWidgets);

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

    expect(find.text('Light'), findsOneWidget);
    await tester.tap(find.text('Light'));
    await tester.pumpAndSettle();

    final app = tester.widget<MaterialApp>(find.byType(MaterialApp));
    expect(app.themeMode, ThemeMode.light);

    await tester.ensureVisible(find.text('Add a device'));
    await tester.pumpAndSettle();
    expect(find.text('Language model'), findsOneWidget);
    expect(find.textContaining('No key is included'), findsOneWidget);
    expect(find.textContaining('Sign in to export'), findsOneWidget);
    expect(find.text('Add a device'), findsOneWidget);
  });

  test('a pronunciation hint may be 40 characters', () {
    expect(OnboardingCopy.normalizePronunciation('a' * 40), 'a' * 40);
    expect(OnboardingCopy.normalizePronunciation('a' * 41), isNull);
  });

  test('voice labels use an installed voice or the device default', () {
    expect(matchInstalledVoice('warm', const []), isNull);
    expect(
      matchInstalledVoice('warm', const [
        InstalledVoice('Daniel'),
        InstalledVoice('Samantha'),
      ]),
      'Daniel',
    );
    expect(
      matchInstalledVoice('default', const [InstalledVoice('Microsoft Aria')]),
      'Microsoft Aria',
    );
  });

  test('the phone signs a command the same way the service does', () {
    final signature = signEnvelope('token', {
      'command_id': 'cmd-1',
      'name': 'find_file',
      'args': {'name': 'budget.pdf'},
      'source_device_id': 'phone',
      'target_device_id': 'laptop',
      'channel': 'user_text',
      'nonce': 'nonce-1234',
      'issued_at': '2026-10-05T08:00:00',
      'utterance': 'Find budget.pdf on my laptop.',
    });
    expect(
      signature,
      '07905e0881b89ef52980f519d60c394c5edf6722bf4c2a7a100c6a6df079dd19',
    );
  });

  testWidgets('sign in shows a pairing code and a laptop result', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(800, 2400);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final api = MemoryJerryApi();
    await tester.pumpWidget(JerryApp(api: api));
    await chooseOwnMachine(tester);
    await tester.ensureVisible(find.text('Sign in'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Sign in'));
    await tester.pumpAndSettle();
    await tester.enterText(
      find.byKey(const Key('account-email')),
      'alex@example.com',
    );
    await tester.enterText(
      find.byKey(const Key('account-password')),
      'correct-horse',
    );
    await tester.tap(find.text('Create account'));
    await tester.pumpAndSettle();

    expect(find.byKey(const Key('home-orb')), findsOneWidget);
    expect(find.text('Signed in'), findsNothing);
    await openAccountSettings(tester);
    expect(find.textContaining('JRY-1234-ABCD'), findsOneWidget);
    await tester.ensureVisible(find.text('Add a device'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Add a device'));
    await tester.pumpAndSettle();
    expect(find.text('AB12CD34'), findsWidgets);
    expect(find.text('Home laptop'), findsWidgets);

    await tester.ensureVisible(find.text('Send to laptop'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Send to laptop'));
    await tester.pumpAndSettle();
    expect(find.text('Found budget.pdf on the laptop.'), findsOneWidget);
  });

  testWidgets(
    'the device token is restored from the keystore and cleared on sign out',
    (tester) async {
      tester.view.physicalSize = const Size(800, 4200);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final store = MemoryTokenStore();
      await store.write(
        const AccountSession(
          token: 'stored-token',
          userId: 'user-1',
          email: 'alex@example.com',
          deviceId: 'phone-1',
          assistantId: 'JRY-1234-ABCD',
          role: 'phone',
          platform: 'android',
          deviceName: 'Phone',
        ),
      );
      await tester.pumpWidget(
        JerryApp(api: MemoryJerryApi(), tokenStore: store),
      );
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('home-greeting')), findsOneWidget);
      expect(find.textContaining('Hi sir, how are you?'), findsOneWidget);
      expect(find.text('Say "Hi Jerry" or tap'), findsOneWidget);
      expect(find.text('Travel'), findsOneWidget);
      expect(find.text('Signed in'), findsNothing);
      await openAccountSettings(tester);
      expect(find.text('Signed in'), findsOneWidget);
      expect(find.text('alex@example.com'), findsOneWidget);

      await tester.ensureVisible(find.byKey(const Key('household-name')));
      await tester.enterText(find.byKey(const Key('household-name')), 'Morgan');
      await tester.ensureVisible(find.text('Create household'));
      await tester.tap(find.text('Create household'));
      await tester.pumpAndSettle();
      expect(find.textContaining('Morgan is ready'), findsOneWidget);

      await tester.ensureVisible(find.text('Sign out'));
      await tester.tap(find.text('Sign out'));
      await tester.pumpAndSettle();
      expect(find.text('Sign in'), findsOneWidget);
      expect(await store.read(), isNull);
    },
  );

  testWidgets('the voice step speaks a preview and accepts a pronunciation', (
    tester,
  ) async {
    final speech = MemorySpeech();
    await tester.pumpWidget(JerryApp(speech: speech));
    await chooseOwnMachine(tester);
    await tester.ensureVisible(find.text('Set up step by step'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Set up step by step'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Futuristic'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Continue'));
    await tester.pumpAndSettle();
    await tester.enterText(
      find.byKey(const Key('assistant-utterance')),
      'Nova it is.',
    );
    await tester.tap(find.text('Send'));
    await tester.pumpAndSettle();
    await tester.enterText(
      find.byKey(const Key('user-name-field')),
      'Alex',
    );
    await tester.tap(find.text('Continue'));
    await tester.pumpAndSettle();

    await tester.ensureVisible(find.text('Play preview'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Play preview'));
    await tester.pumpAndSettle();

    expect(speech.lines, hasLength(1));
    expect(
      speech.lines.single.text,
      "Hi Alex. I'm Nova. What should we take care of?",
    );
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
    await tester.enterText(
      find.byKey(const Key('pronunciation-field')),
      'Noor',
    );
    await tester.ensureVisible(find.text('Use this pronunciation'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Use this pronunciation'));
    await tester.pumpAndSettle();

    expect(speech.lines.last.text, contains('Noor'));
    expect(speech.lines.last.text.contains('Nova'), isFalse);
    expect(find.textContaining('Hey Nova'), findsWidgets);
  });

  test('arabic names stay isolated and hindi stays left to right', () {
    expect(textDirectionFor('مريم'), 'rtl');
    expect(textDirectionFor('نور'), 'rtl');
    expect(textDirectionFor('किरण'), 'ltr');
    expect(textDirectionFor('Nova'), 'ltr');
    expect(isolateName('مريم'), '\u2067مريم\u2069');
    expect(isolateName('Nova'), '\u2066Nova\u2069');
  });

  testWidgets(
    'an arabic assistant name does not reverse the english sentence',
    (tester) async {
      const snapshot = OnboardingSnapshot(
        step: 'summary',
        variant: 'full',
        prompt: '',
        steps: [],
        stepIndex: 8,
        stepCount: 9,
        assistantName: 'مريم',
        userName: 'Alex',
      );
      await tester.pumpWidget(
        const MaterialApp(
          home: Scaffold(body: HomePage(setup: snapshot)),
        ),
      );
      final name = tester.widget<Text>(find.byKey(const Key('assistant-name')));
      expect(name.data, 'مريم');
      expect(name.textDirection, TextDirection.rtl);
      final line = tester.widget<Text>(find.byKey(const Key('home-name-line')));
      final sentence = line.textSpan!.toPlainText();
      expect(sentence, startsWith('One account'));
      expect(sentence, contains('\u2067مريم\u2069'));
    },
  );

  testWidgets('large text still shows the relay choice', (tester) async {
    tester.platformDispatcher.textScaleFactorTestValue = 2;
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    tester.view.physicalSize = const Size(800, 1600);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(const JerryApp());
    await tester.pumpAndSettle();
    await openAdvanced(tester);
    expect(find.text('JERRY cloud'), findsOneWidget);
    await tester.ensureVisible(find.text('On my own machine'));
    await tester.pumpAndSettle();
    expect(find.text('On my own machine'), findsOneWidget);
    await tester.tap(find.text('On my own machine'));
    await tester.pumpAndSettle();
    expect(find.text('Set up step by step'), findsOneWidget);
  });

  testWidgets('privacy actions require RESET or DELETE', (tester) async {
    tester.view.physicalSize = const Size(800, 3200);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final api = MemoryJerryApi();
    await tester.pumpWidget(JerryApp(api: api));
    await chooseOwnMachine(tester);
    await tester.ensureVisible(find.text('Sign in'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Sign in'));
    await tester.pumpAndSettle();
    await tester.enterText(
      find.byKey(const Key('account-email')),
      'owner@example.com',
    );
    await tester.enterText(
      find.byKey(const Key('account-password')),
      'correct-horse',
    );
    await tester.tap(find.text('Create account'));
    await tester.pumpAndSettle();
    await openAccountSettings(tester);

    await scrollTo(tester, find.byKey(const Key('reset-personality')));
    await tester.tap(find.byKey(const Key('reset-personality')));
    await tester.pumpAndSettle();
    expect(find.text('Type RESET to confirm.'), findsOneWidget);

    await tester.enterText(
      find.byKey(const Key('privacy-confirmation')),
      'RESET',
    );
    await scrollTo(tester, find.byKey(const Key('reset-personality')));
    await tester.tap(find.byKey(const Key('reset-personality')));
    await tester.pumpAndSettle();
    expect(
      find.text('Personality reset. Memories are unchanged.'),
      findsOneWidget,
    );
    expect(api.personalityReset, isTrue);

    await scrollTo(tester, find.byKey(const Key('reset-everything')));
    await tester.tap(find.byKey(const Key('reset-everything')));
    await tester.pumpAndSettle();
    expect(
      find.text('The assistant was reset. The assistant id is unchanged.'),
      findsOneWidget,
    );
    expect(api.everythingReset, isTrue);

    await scrollTo(tester, find.byKey(const Key('parent-pin')));
    await tester.enterText(find.byKey(const Key('parent-pin')), '2468');
    await scrollTo(tester, find.text('Set parent PIN'));
    await tester.tap(find.text('Set parent PIN'));
    await tester.pumpAndSettle();
    expect(api.parentPin, '2468');
    expect(find.text('Parent PIN saved.'), findsOneWidget);

    await scrollTo(tester, find.byKey(const Key('export-account')));
    await tester.tap(find.byKey(const Key('export-account')));
    await tester.pumpAndSettle();
    expect(find.textContaining('Keep the morning note'), findsNothing);
    expect(find.textContaining('Exported owner@example.com'), findsOneWidget);

    await tester.enterText(
      find.byKey(const Key('privacy-confirmation')),
      'DELETE',
    );
    await scrollTo(tester, find.byKey(const Key('delete-account')));
    await tester.tap(find.byKey(const Key('delete-account')));
    await tester.pumpAndSettle();
    expect(api.erased, isTrue);
    expect(find.text('Sign in'), findsOneWidget);
  });

  testWidgets('setup asks for a model and chat works without one', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(800, 3600);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final store = MemoryModelStore();
    final api = MemoryJerryApi();
    final llm = ScriptedDeviceLlm([const LlmTurn(content: "Hello. I'm Nova.")]);
    await tester.pumpWidget(
      JerryApp(api: api, modelStore: store, deviceLlm: llm),
    );
    await tester.pumpAndSettle();
    await chooseOwnMachine(tester);
    await tester.ensureVisible(find.text('Quick setup'));
    await tester.tap(find.text('Quick setup'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Skip for now'));
    await tester.pumpAndSettle();

    expect(find.textContaining('will not pick one'), findsOneWidget);
    await tester.ensureVisible(find.byKey(const Key('model-route-device')));
    await tester.tap(find.byKey(const Key('model-route-device')));
    await tester.pumpAndSettle();
    expect(find.text('On this device (chosen)'), findsOneWidget);
    await tester.ensureVisible(find.byKey(const Key('model-add')));
    await tester.tap(find.byKey(const Key('model-add')));
    await tester.pumpAndSettle();
    await tester.enterText(
      find.byKey(const Key('model-base-url')),
      'https://models.example/v1',
    );
    await tester.enterText(
      find.byKey(const Key('model-name')),
      'example-model',
    );
    await tester.enterText(
      find.byKey(const Key('model-api-key')),
      'sk-test-secret',
    );
    await tester.ensureVisible(find.text('Save model'));
    await tester.tap(find.text('Save model'));
    await tester.pumpAndSettle();
    expect(
      find.descendant(
        of: find.byKey(const Key('summary-card')),
        matching: find.textContaining('sk-test-secret'),
      ),
      findsNothing,
    );
    expect(find.textContaining('example-model'), findsWidgets);
    expect(store.choice?.apiKey, 'sk-test-secret');
    expect(store.choice?.route, 'device');
    expect(store.choice?.connected, isTrue);

    await tester.ensureVisible(find.text('Looks right'));
    await tester.tap(find.text('Looks right'));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text('Go to home'));
    await tester.tap(find.text('Go to home'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Settings'));
    await tester.pumpAndSettle();
    expect(find.text('Language model'), findsWidgets);
    expect(find.textContaining('No key is included'), findsWidgets);
    expect(find.textContaining('sk-test-secret'), findsNothing);

    await tester.ensureVisible(find.text('Add a device'));
    await tester.tap(find.text('Add a device'));
    await tester.pumpAndSettle();
    await tester.enterText(
      find.byKey(const Key('account-email')),
      'owner@example.com',
    );
    await tester.enterText(
      find.byKey(const Key('account-password')),
      'correct-horse',
    );
    await tester.tap(find.text('Create account'));
    await tester.pumpAndSettle();
    await openAccountSettings(tester);
    await tester.tap(find.text('Chat'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('chat-field')), 'Hello');
    await tester.tap(find.text('Send'));
    await tester.pumpAndSettle();
    expect(find.textContaining("I'm Nova"), findsOneWidget);
    expect(api.relayBodies, isEmpty);
    expect(llm.calls.single['api_key'], 'sk-test-secret');
  });

  testWidgets('tapping the orb shows the spoken reply on the home screen', (
    tester,
  ) async {
    final speech = MemorySpeech();
    final heard = ScriptedSpeech(['what is my bank balance']);
    await tester.pumpWidget(
      MaterialApp(
        home: AccountHome(
          api: MemoryJerryApi(),
          session: const AccountSession(
            token: 'token',
            userId: 'user',
            email: 'demo@example.com',
            assistantId: 'JRY-1234-ABCD',
          ),
          onSignedOut: () {},
          speech: speech,
          speechToText: heard,
          voiceId: 'male',
          wakeEnabled: true,
          wakePhrase: 'Hey Jerry',
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Signed in'), findsNothing);
    expect(find.text('Music'), findsOneWidget);
    expect(find.text('YouTube'), findsOneWidget);
    await tester.tap(find.byKey(const Key('home-orb')));
    await tester.pumpAndSettle();
    expect(speech.lines.first.text, contains('Hi sir, how are you?'));
    expect(speech.label, 'male');
    expect(find.textContaining("I don't access banking"), findsOneWidget);
    expect(find.text('Listening'), findsNothing);
  });
}
