import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:jerry/onboarding/controller.dart';
import 'package:jerry/onboarding/flow.dart';
import 'package:jerry/onboarding/onboarding_copy.dart';
import 'package:jerry/session/token_store.dart';
import 'package:jerry/speech/desktop_session.dart';
import 'package:jerry/speech/speech_preview.dart';
import 'package:jerry/speech/tts_catalog.dart';
import 'package:jerry/speech/voice_match.dart';
import 'package:jerry/speech/wake_answer.dart';

void main() {
  test('Jerry starts on a male voice and the step still asks', () {
    final setup = DemoOnboarding();
    setup.chooseRelay('self_hosted');
    setup.chooseVariant('full');
    setup.togglePersonality('Friendly');
    setup.continuePersonality();
    setup.submitUtterance('Jerry');
    setup.submitUtterance('yes');
    setup.setUserName('Alex');
    expect(setup.snapshot.step, 'voice');
    expect(setup.snapshot.assistantName, 'Jerry');
    expect(setup.snapshot.voiceId, 'male');
    expect(setup.snapshot.voiceChosen, isFalse);
    expect(setup.snapshot.ttsEngine, 'device');
    expect(setup.snapshot.prompt, contains('he/him'));
    expect(OnboardingCopy.voicePrompt('Nova'), isNot(contains('he/him')));

    setup.selectVoice('bright');
    expect(setup.snapshot.voiceId, 'bright');
    expect(setup.snapshot.voiceChosen, isTrue);
    setup.selectVoice('male');
    expect(setup.snapshot.voiceLabel, 'Male');
  });

  test('a different name stays on Clear until a voice is chosen', () {
    final setup = DemoOnboarding();
    setup.chooseVariant('full');
    setup.togglePersonality('Friendly');
    setup.continuePersonality();
    setup.submitUtterance('Nova');
    setup.submitUtterance('yes');
    setup.setUserName('Alex');
    expect(setup.snapshot.voiceId, 'default');
    expect(setup.snapshot.voiceLabel, 'Clear');
  });

  test('male system hints and cloud voices can be previewed', () {
    final picked = matchInstalledVoice('male', const [
      InstalledVoice('Microsoft Zira'),
      InstalledVoice('Microsoft David'),
    ]);
    expect(picked, 'Microsoft David');
    expect(geminiTtsVoices.where((voice) => voice.male).map((voice) => voice.id), contains('Charon'));
    expect(openAiTtsVoices.where((voice) => voice.male).map((voice) => voice.id), contains('onyx'));

    expect(buildTtsRequest(engine: 'gemini', voice: 'Charon', text: 'Hello', apiKey: ''), isNull);
    final gemini = buildTtsRequest(engine: 'gemini', voice: 'Charon', text: "I'm Jerry.", apiKey: 'gem-key');
    expect(gemini!.url, contains('gemini-2.5-flash-preview-tts'));
    expect(gemini.url, isNot(contains('gem-key')));
    expect(gemini.headers['x-goog-api-key'], 'gem-key');
    expect(gemini.body.toString(), contains('Charon'));

    final openai = buildTtsRequest(engine: 'openai', voice: 'onyx', text: "I'm Jerry.", apiKey: 'sk-test');
    expect(openai!.url, 'https://api.openai.com/v1/audio/speech');
    expect(openai.headers['Authorization'], 'Bearer sk-test');
    expect(openai.body['voice'], 'onyx');
    expect(openai.body['model'], openAiTtsModel);

    final wav = pcm16ToWav([0, 0, 1, 0]);
    expect(String.fromCharCodes(wav.take(4)), 'RIFF');
    expect(wav.length, 48);
  });

  test('background listening and login start off, and a locked phone will not run a sensitive request', () async {
    final store = MemorySpeechSettings();
    expect(await store.readWake(), isFalse);
    expect(await store.readAlwaysListening(), isFalse);
    expect(await store.readTray(), isFalse);
    expect(await store.readLaunchAtLogin(), isFalse);
    expect(await store.readVoiceId(), isEmpty);

    final desktop = ScriptedDesktopSession();
    expect(desktop.launchAtLogin, isFalse);
    expect(desktop.tray, isFalse);
    await desktop.setTray(true);
    await desktop.hideToBackground();
    expect(desktop.windowVisible, isFalse);
    await desktop.showWindow();
    expect(desktop.windowVisible, isTrue);
    await desktop.setLaunchAtLogin(true);
    expect(desktop.launchAtLogin, isTrue);

    expect(planWakeAnswer('', locked: true).speech, defaultWakeGreeting);
    expect(planWakeAnswer('', locked: true).listenAgain, isTrue);
    expect(planWakeAnswer('', locked: true).run, isFalse);
    expect(planWakeAnswer('what time is it', locked: true).run, isTrue);
    final blocked = planWakeAnswer('buy milk', locked: true);
    expect(blocked.run, isFalse);
    expect(blocked.needsUnlock, isTrue);
    expect(blocked.speech, contains('Unlock'));
    expect(planWakeAnswer('buy milk', locked: false).run, isTrue);
    expect(commandNeedsUnlock('tell me a joke'), isFalse);
  });

  testWidgets('the voice step shows he/him, a male preview, and switches that start off', (tester) async {
    final setup = DemoOnboarding();
    setup.chooseRelay('self_hosted');
    setup.chooseVariant('full');
    setup.togglePersonality('Friendly');
    setup.continuePersonality();
    setup.submitUtterance('Jerry');
    setup.submitUtterance('yes');
    setup.setUserName('Alex');
    tester.view.physicalSize = const Size(800, 2400);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: OnboardingFlow(
            controller: setup,
            onHome: () {},
            speech: MemorySpeech(),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('jerry-pronouns')), findsOneWidget);
    expect(find.textContaining('he/him'), findsWidgets);
    expect(find.byKey(const Key('preview-gemini-Charon')), findsOneWidget);
    expect(find.byKey(const Key('preview-openai-onyx')), findsOneWidget);
    expect(tester.widget<SwitchListTile>(find.byKey(const Key('setup-wake-toggle'))).value, isFalse);
    expect(tester.widget<SwitchListTile>(find.byKey(const Key('start-at-login'))).value, isFalse);
    expect(tester.widget<SwitchListTile>(find.byKey(const Key('tray-mode'))).value, isFalse);

    await tester.ensureVisible(find.byKey(const Key('preview-gemini-Charon')));
    await tester.tap(find.byKey(const Key('preview-gemini-Charon')));
    await tester.pumpAndSettle();
    expect(find.textContaining('Add the Gemini key in Studio'), findsOneWidget);
  });
}
