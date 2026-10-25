import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:jerry/onboarding/controller.dart';
import 'package:jerry/onboarding/flow.dart';
import 'package:jerry/onboarding/voice_commands.dart';
import 'package:jerry/speech/speech_preview.dart';
import 'package:jerry/session/chat_coordinator.dart';
import 'package:jerry/session/device_llm.dart';
import 'package:jerry/session/token_store.dart';
import 'package:jerry/speech/speech_engine.dart';
import 'package:jerry/api/jerry_api.dart';

void main() {
  test('the full onboarding dialogue can be completed by voice', () {
    final setup = DemoOnboarding();
    void say(String line) {
      final outcome = applySpoken(setup, line);
      expect(outcome.handled, isTrue, reason: line);
    }

    say('on my own machine');
    say('set up step by step');
    expect(setup.snapshot.step, 'personality');
    expect(setup.snapshot.stepCount, 9);
    say('Friendly');
    say('continue');
    expect(setup.snapshot.step, 'ai_name_proposal');
    say('Nova');
    expect(setup.snapshot.step, 'name_confirm');
    say('yes');
    expect(setup.snapshot.assistantName, 'Nova');
    expect(setup.snapshot.wakePhrase, 'Hey Nova');
    say('call me Alex');
    expect(setup.snapshot.userName, 'Alex');
    expect(setup.snapshot.step, 'voice');
    final again = applySpoken(setup, 'say it again');
    expect(again.handled, isTrue);
    expect(again.speak, contains('Nova'));
    say('warm');
    say('continue');
    expect(setup.snapshot.step, 'devices');
    expect(setup.snapshot.voiceId, 'warm');
    say('laptop');
    say('continue');
    expect(setup.snapshot.devices, contains('Laptop'));
    say('microphone ask');
    say('continue');
    expect(setup.snapshot.permissions['microphone'], 'ask');
    expect(setup.snapshot.step, 'summary');
    say('on this device');
    expect(setup.snapshot.modelRoute, 'device');
    say('not now');
    say('looks right');
    expect(setup.snapshot.ready, isTrue);
    expect(setup.snapshot.step, 'ready');
  });

  test(
    'wake listening is off until opted in and stays quiet in the background',
    () async {
      final settings = MemorySpeechSettings();
      expect(await settings.readWake(), isFalse);
      final speech = ScriptedSpeech(['Hey Nova']);
      final background = OnDeviceWakeWord(speech, isInFront: () => false);
      var woke = false;
      await background.start(phrase: 'Hey Nova', onWake: (_) => woke = true);
      expect(background.listening, isFalse);
      expect(speech.listens, 0);
      expect(woke, isFalse);

      final foreground = OnDeviceWakeWord(
        ScriptedSpeech(['hello', 'Hey Nova open notes']),
        isInFront: () => true,
      );
      String? command;
      await foreground.start(
        phrase: 'Hey Nova',
        onWake: (value) => command = value,
      );
      expect(command, 'open notes');
      expect(foreground.listening, isFalse);

      final scripted = ScriptedWakeWord();
      var heard = 0;
      await scripted.start(phrase: 'Hey Nova', onWake: (_) => heard += 1);
      scripted.heard('hello');
      expect(heard, 0);
      expect(scripted.listening, isTrue);
      scripted.heard('Hey Nova');
      expect(heard, 1);
      expect(scripted.listening, isFalse);
      scripted.heard('Hey Nova');
      expect(heard, 1);
    },
  );

  test('the device calls the model and the relay request has no key', () async {
    final api = MemoryJerryApi();
    final llm = ScriptedDeviceLlm([const LlmTurn(content: "Hello. I'm Nova.")]);
    final coordinator = ChatCoordinator(api: api, deviceLlm: llm);
    const session = AccountSession(
      token: 'token',
      userId: 'user',
      email: 'owner@example.com',
    );
    final device = await coordinator.send(
      session,
      text: 'Hello',
      model: const ModelChoice(
        choice: 'connected',
        baseUrl: 'https://models.example/v1',
        model: 'example-model',
        apiKey: 'sk-test-secret',
        route: 'device',
      ),
    );
    expect(device, "Hello. I'm Nova.");
    expect(api.relayBodies, isEmpty);
    expect(llm.calls.single['api_key'], 'sk-test-secret');
    expect(llm.calls.single['tools'], isA<List>());

    final missing = await coordinator.send(
      session,
      text: 'Hello',
      model: const ModelChoice(
        choice: 'connected',
        baseUrl: 'https://models.example/v1',
        model: 'example-model',
        apiKey: 'sk-test-secret',
      ),
    );
    expect(missing, routeRequired);
    expect(api.relayBodies, isEmpty);

    final relay = await coordinator.send(
      session,
      text: 'Hello',
      model: const ModelChoice(
        choice: 'connected',
        baseUrl: 'https://models.example/v1',
        model: 'example-model',
        apiKey: 'sk-test-secret',
        route: 'relay',
      ),
    );
    expect(relay, "Hello. I'm Nova.");
    expect(api.relayBodies.single['api_key'], 'sk-test-secret');
  });

  testWidgets('voice-guided setup speaks the current prompt', (tester) async {
    final speech = MemorySpeech();
    final setup = DemoOnboarding();
    await tester.pumpWidget(
      MaterialApp(
        home: OnboardingFlow(
          controller: setup,
          onHome: () {},
          speech: speech,
          speechToText: ScriptedSpeech(const []),
        ),
      ),
    );
    await tester.pump();
    expect(speech.lines, isEmpty);
    expect(find.textContaining('Step '), findsNothing);
    setup.chooseRelay('self_hosted');
    setup.chooseVariant('full');
    await tester.pumpWidget(
      MaterialApp(
        home: OnboardingFlow(
          controller: setup,
          onHome: () {},
          speech: speech,
          speechToText: ScriptedSpeech(const []),
        ),
      ),
    );
    await tester.pump();
    expect(speech.lines.single.text, setup.snapshot.prompt);
  });
}
