import 'package:flutter/material.dart';

import '../product.dart';
import '../messages/mail_setup.dart';
import '../messages/oauth.dart';
import '../schedule/briefing_choice.dart';
import '../session/model_panel.dart';
import '../session/token_store.dart';
import '../schedule/prompts.dart';
import '../speech/mic_prompt.dart';
import '../speech/speech_engine.dart';
import '../speech/speech_preview.dart';
import '../speech/tts_catalog.dart';
import 'controller.dart';
import 'voice_commands.dart';
import 'onboarding_copy.dart';
import 'summary_card.dart';

class OnboardingFlow extends StatefulWidget {
  const OnboardingFlow({
    super.key,
    required this.controller,
    required this.onHome,
    this.onSignIn,
    this.onRelay,
    this.onModel,
    this.speech,
    this.speechToText,
    this.wakeEnabled = false,
    this.onWake,
    this.trayMode = false,
    this.launchAtLogin = false,
    this.alwaysListening = false,
    this.backgroundSupported = false,
    this.onTray,
    this.onLaunch,
    this.onAlwaysListening,
    this.onPreviewCloud,
    this.onVoiceSaved,
    this.onPersonal,
  });

  final DemoOnboarding controller;
  final VoidCallback onHome;
  final VoidCallback? onSignIn;
  final ValueChanged<String>? onRelay;
  final ValueChanged<ModelChoice>? onModel;
  final SpeechPreview? speech;
  final SpeechToTextEngine? speechToText;
  final bool wakeEnabled;
  final ValueChanged<bool>? onWake;
  final bool trayMode;
  final bool launchAtLogin;
  final bool alwaysListening;
  final bool backgroundSupported;
  final ValueChanged<bool>? onTray;
  final ValueChanged<bool>? onLaunch;
  final ValueChanged<bool>? onAlwaysListening;
  final Future<String?> Function(String engine, String voice, String text)?
  onPreviewCloud;
  final VoidCallback? onVoiceSaved;
  final VoidCallback? onPersonal;

  @override
  State<OnboardingFlow> createState() => _OnboardingFlowState();
}

class _OnboardingFlowState extends State<OnboardingFlow> {
  final _utterance = TextEditingController();
  final _userName = TextEditingController();
  SpeechPreview? _fallback;
  String? _spokenFor;
  var _explainedMic = false;

  SpeechPreview get _speech =>
      widget.speech ?? (_fallback ??= PlatformSpeech());

  @override
  void dispose() {
    _utterance.dispose();
    _userName.dispose();
    super.dispose();
  }

  void _refresh() => setState(() {});

  Future<void> _talk() async {
    final engine = widget.speechToText;
    if (engine == null) {
      return;
    }
    if (!engine.available) {
      widget.controller.snapshot = widget.controller.snapshot.copy(
        error:
            'This device has no speech recognition. You can tap the buttons.',
      );
      _refresh();
      return;
    }
    if (!_explainedMic) {
      final allowed = await confirmMicrophone(context);
      if (!allowed || !mounted) {
        return;
      }
      _explainedMic = true;
    }
    final permission = await engine.requestPermission();
    if (!mounted) {
      return;
    }
    if (permission != MicPermission.granted) {
      widget.controller.snapshot = widget.controller.snapshot.copy(
        error: 'The microphone stays off. You can tap the buttons, and you can allow the microphone in system settings.',
      );
      _refresh();
      return;
    }
    final heard = await engine.listenOnce();
    if (!mounted || heard == null || heard.trim().isEmpty) {
      return;
    }
    final outcome = applySpoken(widget.controller, heard);
    if (!outcome.handled) {
      widget.controller.snapshot = widget.controller.snapshot.copy(
        error: "I didn't catch a setup answer. The words on the buttons work.",
      );
    } else if (outcome.speak != null) {
      await widget.speech?.speak(
        outcome.speak!,
        speed: widget.controller.snapshot.speed,
        pitch: widget.controller.snapshot.pitch,
      );
    }
    _refresh();
  }

  @override
  Widget build(BuildContext context) {
    final snapshot = widget.controller.snapshot;
    final oneScreen = snapshot.step == 'welcome' || snapshot.step == 'personal';
    if (widget.speech != null &&
        widget.speechToText != null &&
        !oneScreen &&
        _spokenFor != snapshot.step) {
      _spokenFor = snapshot.step;
      final prompt = snapshot.prompt;
      final speed = snapshot.speed;
      final pitch = snapshot.pitch;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        widget.speech?.speak(prompt, speed: speed, pitch: pitch);
      });
    }
    final text = Theme.of(context).textTheme;
    final progress = snapshot.step == 'ready'
        ? 'All set'
        : 'Step ${snapshot.stepIndex + 1} of ${snapshot.stepCount}';
    return Scaffold(
      appBar: AppBar(title: const Text('JERRY')),
      body: SafeArea(
        child: Align(
          alignment: Alignment.topCenter,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 560),
            child: ListView(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
              children: [
                if (!oneScreen) ...[
                  Semantics(
                    header: true,
                    child: Text(progress, style: text.labelLarge),
                  ),
                  const SizedBox(height: 8),
                  Text(
                    snapshot.prompt,
                    key: const Key('onboarding-prompt'),
                    style: text.headlineSmall,
                  ),
                ],
                if (snapshot.reply != null) ...[
                  const SizedBox(height: 12),
                  Semantics(
                    liveRegion: true,
                    child: Text(
                      snapshot.reply!,
                      key: const Key('onboarding-reply'),
                      style: text.titleMedium,
                    ),
                  ),
                ],
                if (snapshot.error != null) ...[
                  const SizedBox(height: 12),
                  Semantics(
                    liveRegion: true,
                    child: Text(
                      snapshot.error!,
                      key: const Key('onboarding-error'),
                      style: text.bodyLarge?.copyWith(
                        color: Theme.of(context).colorScheme.error,
                      ),
                    ),
                  ),
                ],
                const SizedBox(height: 20),
                _StepBody(
                  snapshot: snapshot,
                  controller: widget.controller,
                  utterance: _utterance,
                  userName: _userName,
                  speech: _speech,
                  onChanged: _refresh,
                  onHome: widget.onHome,
                  onSignIn: widget.onSignIn,
                  onRelay: widget.onRelay,
                  onPersonal: widget.onPersonal,
                  onModel: widget.onModel,
                  wakeEnabled: widget.wakeEnabled,
                  onWake: widget.onWake,
                  trayMode: widget.trayMode,
                  launchAtLogin: widget.launchAtLogin,
                  alwaysListening: widget.alwaysListening,
                  backgroundSupported: widget.backgroundSupported,
                  onTray: widget.onTray,
                  onLaunch: widget.onLaunch,
                  onAlwaysListening: widget.onAlwaysListening,
                  onPreviewCloud: widget.onPreviewCloud,
                  onVoiceSaved: widget.onVoiceSaved,
                ),
                if (widget.speechToText != null && !oneScreen) ...[
                  const SizedBox(height: 12),
                  OutlinedButton(
                    key: const Key('onboarding-talk'),
                    onPressed: _talk,
                    child: const Text('Talk'),
                  ),
                  Text(
                    'Tap Talk and speak the step. You can still use the buttons. The microphone is off in the background.',
                    style: text.bodyMedium,
                  ),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _StepBody extends StatelessWidget {
  const _StepBody({
    required this.snapshot,
    required this.controller,
    required this.utterance,
    required this.userName,
    required this.speech,
    required this.onChanged,
    required this.onHome,
    this.onSignIn,
    this.onRelay,
    this.onPersonal,
    this.onModel,
    this.wakeEnabled = false,
    this.onWake,
    this.trayMode = false,
    this.launchAtLogin = false,
    this.alwaysListening = false,
    this.backgroundSupported = false,
    this.onTray,
    this.onLaunch,
    this.onAlwaysListening,
    this.onPreviewCloud,
    this.onVoiceSaved,
  });

  final OnboardingSnapshot snapshot;
  final DemoOnboarding controller;
  final TextEditingController utterance;
  final TextEditingController userName;
  final SpeechPreview speech;
  final VoidCallback onChanged;
  final VoidCallback onHome;
  final VoidCallback? onSignIn;
  final ValueChanged<String>? onRelay;
  final VoidCallback? onPersonal;
  final ValueChanged<ModelChoice>? onModel;
  final bool wakeEnabled;
  final ValueChanged<bool>? onWake;
  final bool trayMode;
  final bool launchAtLogin;
  final bool alwaysListening;
  final bool backgroundSupported;
  final ValueChanged<bool>? onTray;
  final ValueChanged<bool>? onLaunch;
  final ValueChanged<bool>? onAlwaysListening;
  final Future<String?> Function(String engine, String voice, String text)?
  onPreviewCloud;
  final VoidCallback? onVoiceSaved;

  @override
  Widget build(BuildContext context) {
    switch (snapshot.step) {
      case 'welcome':
      case 'personal':
        return _Welcome(
          controller: controller,
          snapshot: snapshot,
          onChanged: onChanged,
          onSignIn: onSignIn,
          onRelay: onRelay,
          onPersonal: onPersonal,
        );
      case 'personality':
        return _Personality(
          controller: controller,
          snapshot: snapshot,
          onChanged: onChanged,
        );
      case 'ai_name_proposal':
      case 'name_confirm':
        return _NameStep(
          controller: controller,
          snapshot: snapshot,
          utterance: utterance,
          onChanged: onChanged,
        );
      case 'user_name':
        return _UserName(
          controller: controller,
          field: userName,
          onChanged: onChanged,
        );
      case 'voice':
        return _Voice(
          controller: controller,
          snapshot: snapshot,
          speech: speech,
          onChanged: onChanged,
          wakeEnabled: wakeEnabled,
          onWake: onWake,
          trayMode: trayMode,
          launchAtLogin: launchAtLogin,
          alwaysListening: alwaysListening,
          backgroundSupported: backgroundSupported,
          onTray: onTray,
          onLaunch: onLaunch,
          onAlwaysListening: onAlwaysListening,
          onPreviewCloud: onPreviewCloud,
          onVoiceSaved: onVoiceSaved,
        );
      case 'devices':
        return _Devices(
          controller: controller,
          snapshot: snapshot,
          onChanged: onChanged,
        );
      case 'permissions':
        return _Permissions(
          controller: controller,
          snapshot: snapshot,
          onChanged: onChanged,
        );
      case 'summary':
        return _SummaryStep(
          controller: controller,
          snapshot: snapshot,
          onChanged: onChanged,
          onModel: onModel,
        );
      case 'ready':
        return _Ready(snapshot: snapshot, onHome: onHome);
      default:
        return const SizedBox.shrink();
    }
  }
}

class _Welcome extends StatefulWidget {
  const _Welcome({
    required this.controller,
    required this.snapshot,
    required this.onChanged,
    this.onSignIn,
    this.onRelay,
    this.onPersonal,
  });

  final DemoOnboarding controller;
  final OnboardingSnapshot snapshot;
  final VoidCallback onChanged;
  final VoidCallback? onSignIn;
  final ValueChanged<String>? onRelay;
  final VoidCallback? onPersonal;

  @override
  State<_Welcome> createState() => _WelcomeState();
}

class _WelcomeState extends State<_Welcome> {
  var _advanced = false;
  late final TextEditingController _relay = TextEditingController(
    text: selfHostedRelayUrl,
  );

  @override
  void dispose() {
    _relay.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final controller = widget.controller;
    final snapshot = widget.snapshot;
    final onChanged = widget.onChanged;
    final onSignIn = widget.onSignIn;
    final onRelay = widget.onRelay;
    final chosen = snapshot.relayMode != null;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (!_advanced) ...[
          Text(
            'Personal mode. One step: sign in to the relay on your laptop. Hi Jerry, a male voice, and Gemini gemini-3.8-flash are filled in. OpenRouter free models are the fallback. Add those keys in Studio. A listening indicator shows while the microphone is on.',
            key: const Key('personal-setup'),
            style: Theme.of(context).textTheme.bodyLarge,
          ),
          const SizedBox(height: 12),
          TextField(
            key: const Key('personal-relay-url'),
            controller: _relay,
            decoration: const InputDecoration(
              labelText: 'Relay on your laptop',
              helperText: 'On a phone, replace 127.0.0.1 with the laptop address, for example http://192.168.1.20:8787.',
            ),
            keyboardType: TextInputType.url,
            autocorrect: false,
          ),
          const SizedBox(height: 12),
          FilledButton(
            key: const Key('personal-sign-in'),
            style: FilledButton.styleFrom(
              minimumSize: const Size.fromHeight(48),
            ),
            onPressed: () {
              controller.personalSetup();
              controller.setSelfHostedUrl(_relay.text);
              widget.onPersonal?.call();
              if (widget.onPersonal == null) {
                onRelay?.call('self_hosted');
                onSignIn?.call();
              }
              onChanged();
            },
            child: const Text('Sign in'),
          ),
          const SizedBox(height: 8),
          TextButton(
            key: const Key('setup-advanced'),
            onPressed: () => setState(() => _advanced = true),
            child: const Text('Advanced'),
          ),
        ],
        if (_advanced) ...[
          Text(
            'Choose how this device reaches the relay. JERRY will not pick one for you.',
            style: Theme.of(context).textTheme.bodyLarge,
          ),
          const SizedBox(height: 12),
          _Primary(
            label: 'JERRY cloud',
            onPressed: () {
              controller.chooseRelay('hosted');
              onRelay?.call('hosted');
              onChanged();
            },
          ),
          const SizedBox(height: 8),
          _Secondary(
            label: 'On my own machine',
            onPressed: () {
              controller.chooseRelay('self_hosted');
              onRelay?.call('self_hosted');
              onChanged();
            },
          ),
          if (snapshot.relayUrl != null) ...[
            const SizedBox(height: 8),
            Text(
              snapshot.relayMode == 'hosted'
                  ? 'Commands go through the JERRY cloud at ${snapshot.relayUrl}.'
                  : 'Commands stay on your machine at ${snapshot.relayUrl}.',
              key: const Key('relay-choice'),
              style: Theme.of(context).textTheme.bodyMedium,
            ),
          ],
          const SizedBox(height: 16),
          Text(
            'You can answer in text. On the voice step, this device can say a short preview out loud. Setup can finish if it stays quiet.',
            style: Theme.of(context).textTheme.bodyLarge,
          ),
          const SizedBox(height: 16),
          if (onSignIn != null)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: _Primary(
                label: 'Sign in',
                onPressed: chosen ? onSignIn : null,
              ),
            ),
          _Primary(
            label: 'Set up step by step',
            onPressed: chosen
                ? () {
                    controller.chooseVariant('full');
                    onChanged();
                  }
                : null,
          ),
          const SizedBox(height: 8),
          _Secondary(
            label: 'Shorter setup',
            onPressed: chosen
                ? () {
                    controller.chooseVariant('commercial');
                    onChanged();
                  }
                : null,
          ),
          const SizedBox(height: 4),
          Text(
            'Seven steps. Voice and device choice wait, and the summary shows the defaults.',
            style: Theme.of(context).textTheme.bodyMedium,
          ),
          const SizedBox(height: 12),
          _Secondary(
            label: 'Quick setup',
            onPressed: chosen
                ? () {
                    controller.quickSetup();
                    onChanged();
                  }
                : null,
          ),
          const SizedBox(height: 4),
          Text(
            'Friendly style and a suggested name. I still ask what to call you, and you can skip that. The summary comes before anything is finished.',
            style: Theme.of(context).textTheme.bodyMedium,
          ),
        ],
      ],
    );
  }
}

class _Personality extends StatelessWidget {
  const _Personality({
    required this.controller,
    required this.snapshot,
    required this.onChanged,
  });

  final DemoOnboarding controller;
  final OnboardingSnapshot snapshot;
  final VoidCallback onChanged;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: [
            for (final name in OnboardingCopy.personalities)
              FilterChip(
                label: Text(name),
                selected: snapshot.personality.contains(name),
                onSelected: (_) {
                  controller.togglePersonality(name);
                  onChanged();
                },
              ),
          ],
        ),
        const SizedBox(height: 16),
        _Primary(
          label: 'Continue',
          onPressed: () {
            controller.continuePersonality();
            onChanged();
          },
        ),
        _Back(controller: controller, onChanged: onChanged),
      ],
    );
  }
}

class _NameStep extends StatelessWidget {
  const _NameStep({
    required this.controller,
    required this.snapshot,
    required this.utterance,
    required this.onChanged,
  });

  final DemoOnboarding controller;
  final OnboardingSnapshot snapshot;
  final TextEditingController utterance;
  final VoidCallback onChanged;

  @override
  Widget build(BuildContext context) {
    final proposal = snapshot.proposal ?? '';
    final confirming = snapshot.step == 'name_confirm';
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(proposal, style: Theme.of(context).textTheme.displaySmall),
        const SizedBox(height: 16),
        if (!confirming)
          _Primary(
            label: 'Use $proposal',
            onPressed: () {
              controller.useProposed();
              onChanged();
            },
          ),
        if (confirming)
          _Primary(
            label: 'Yes, $proposal it is',
            onPressed: () {
              controller.confirmProposed();
              onChanged();
            },
          ),
        const SizedBox(height: 8),
        _Secondary(
          label: 'Choose another',
          onPressed: () {
            controller.chooseAnother();
            utterance.clear();
            onChanged();
          },
        ),
        const SizedBox(height: 16),
        TextField(
          key: const Key('assistant-utterance'),
          controller: utterance,
          textInputAction: TextInputAction.done,
          autofocus: confirming,
          decoration: const InputDecoration(
            labelText: 'Or say it in a sentence',
            helperText: 'For example: Nova it is.',
            border: OutlineInputBorder(),
          ),
          onSubmitted: (_) => _send(),
        ),
        const SizedBox(height: 8),
        _Secondary(label: 'Send', onPressed: _send),
        _Back(controller: controller, onChanged: onChanged),
      ],
    );
  }

  void _send() {
    controller.submitUtterance(utterance.text);
    utterance.clear();
    onChanged();
  }
}

class _UserName extends StatelessWidget {
  const _UserName({
    required this.controller,
    required this.field,
    required this.onChanged,
  });

  final DemoOnboarding controller;
  final TextEditingController field;
  final VoidCallback onChanged;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        TextField(
          key: const Key('user-name-field'),
          controller: field,
          autofocus: true,
          textInputAction: TextInputAction.done,
          decoration: const InputDecoration(
            labelText: 'What would you like me to call you?',
            border: OutlineInputBorder(),
          ),
          onSubmitted: (_) => _save(),
        ),
        const SizedBox(height: 12),
        _Primary(label: 'Continue', onPressed: _save),
        const SizedBox(height: 8),
        _Secondary(
          label: 'Skip for now',
          onPressed: () {
            controller.skipUserName();
            onChanged();
          },
        ),
        _Back(controller: controller, onChanged: onChanged),
      ],
    );
  }

  void _save() {
    controller.setUserName(field.text);
    onChanged();
  }
}

class _Voice extends StatefulWidget {
  const _Voice({
    required this.controller,
    required this.snapshot,
    required this.speech,
    required this.onChanged,
    this.wakeEnabled = false,
    this.onWake,
    this.trayMode = false,
    this.launchAtLogin = false,
    this.alwaysListening = false,
    this.backgroundSupported = false,
    this.onTray,
    this.onLaunch,
    this.onAlwaysListening,
    this.onPreviewCloud,
    this.onVoiceSaved,
  });

  final DemoOnboarding controller;
  final OnboardingSnapshot snapshot;
  final SpeechPreview speech;
  final VoidCallback onChanged;
  final VoidCallback? onVoiceSaved;
  final bool wakeEnabled;
  final ValueChanged<bool>? onWake;
  final bool trayMode;
  final bool launchAtLogin;
  final bool alwaysListening;
  final bool backgroundSupported;
  final ValueChanged<bool>? onTray;
  final ValueChanged<bool>? onLaunch;
  final ValueChanged<bool>? onAlwaysListening;
  final Future<String?> Function(String engine, String voice, String text)?
  onPreviewCloud;

  @override
  State<_Voice> createState() => _VoiceState();
}

class _VoiceState extends State<_Voice> {
  final _pronunciation = TextEditingController();
  final _customWake = TextEditingController();
  String? _cloudMessage;

  @override
  void dispose() {
    _pronunciation.dispose();
    _customWake.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final controller = widget.controller;
    final snapshot = widget.snapshot;
    final onChanged = widget.onChanged;
    final text = Theme.of(context).textTheme;
    final wake = controller.currentWake();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text('Voice', style: text.titleMedium),
        const SizedBox(height: 8),
        if (OnboardingCopy.namedJerry(snapshot.assistantName)) ...[
          Text(
            'Jerry uses he/him. A natural male voice is selected. You can pick another, including a male Gemini or OpenAI voice, and play it before you continue.',
            key: const Key('jerry-pronouns'),
            style: text.bodyLarge,
          ),
          const SizedBox(height: 8),
        ],
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: [
            for (final entry in OnboardingCopy.voiceLabels.entries)
              ChoiceChip(
                label: Text(entry.value),
                selected: snapshot.voiceId == entry.key,
                onSelected: (_) {
                  controller.selectVoice(entry.key);
                  onChanged();
                },
              ),
          ],
        ),
        const SizedBox(height: 12),
        Text(
          'Speed ${snapshot.speed.toStringAsFixed(1)}',
          style: text.labelLarge,
        ),
        Slider(
          value: snapshot.speed,
          min: 0.8,
          max: 1.2,
          divisions: 4,
          label: snapshot.speed.toStringAsFixed(1),
          onChanged: (value) {
            controller.setSpeed(value);
            onChanged();
          },
        ),
        Text(
          'Pitch ${snapshot.pitch.toStringAsFixed(1)}',
          style: text.labelLarge,
        ),
        Slider(
          value: snapshot.pitch,
          min: 0.8,
          max: 1.2,
          divisions: 4,
          label: snapshot.pitch.toStringAsFixed(1),
          onChanged: (value) {
            controller.setPitch(value);
            onChanged();
          },
        ),
        _ChoiceRow(
          label: 'Tone',
          values: const ['warm', 'neutral', 'direct'],
          selected: snapshot.tone,
          onSelected: (value) {
            controller.setTone(value);
            onChanged();
          },
        ),
        _ChoiceRow(
          label: 'Formality',
          values: const ['low', 'medium', 'high'],
          selected: snapshot.formality,
          onSelected: (value) {
            controller.setFormality(value);
            onChanged();
          },
        ),
        _ChoiceRow(
          label: 'Humor',
          values: const ['low', 'medium', 'high'],
          selected: snapshot.humor,
          onSelected: (value) {
            controller.setHumor(value);
            onChanged();
          },
        ),
        _ChoiceRow(
          label: 'Reply length',
          values: const ['short', 'medium', 'long'],
          selected: snapshot.responseLength,
          onSelected: (value) {
            controller.setResponseLength(value);
            onChanged();
          },
        ),
        const SizedBox(height: 8),
        Text('Wake phrase', style: text.titleMedium),
        const SizedBox(height: 8),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: [
            ChoiceChip(
              label: Text('Hey ${snapshot.assistantName ?? 'Name'}'),
              selected: snapshot.wakeStyle == 'hey_name',
              onSelected: (_) {
                controller.setWakeStyle('hey_name');
                onChanged();
              },
            ),
            ChoiceChip(
              label: Text(snapshot.assistantName ?? 'Name'),
              selected: snapshot.wakeStyle == 'name_only',
              onSelected: (_) {
                controller.setWakeStyle('name_only');
                onChanged();
              },
            ),
            ChoiceChip(
              label: const Text('Custom'),
              selected: snapshot.wakeStyle == 'custom',
              onSelected: (_) {
                controller.setWakeStyle('custom');
                onChanged();
              },
            ),
          ],
        ),
        if (snapshot.wakeStyle == 'custom') ...[
          const SizedBox(height: 12),
          TextField(
            key: const Key('custom-wake'),
            controller: _customWake,
            decoration: const InputDecoration(
              labelText: 'Custom wake phrase',
              border: OutlineInputBorder(),
            ),
            onChanged: (value) {
              controller.setCustomWake(value);
              widget.onChanged();
            },
          ),
        ],
        if (wake.isNotEmpty) ...[
          const SizedBox(height: 8),
          Text('I will listen for “$wake”.', style: text.bodyLarge),
        ],
        if (snapshot.wakeWarning != null) ...[
          const SizedBox(height: 8),
          Text(snapshot.wakeWarning!, style: text.bodyMedium),
          if (!snapshot.acceptRisk)
            Align(
              alignment: Alignment.centerLeft,
              child: TextButton(
                onPressed: () {
                  controller.acceptWakeRisk();
                  widget.onChanged();
                },
                child: const Text('Keep it anyway'),
              ),
            ),
        ],
        const SizedBox(height: 16),
        Text(
          'You can continue if this device stays quiet. The written sentence is enough.',
          style: text.bodyMedium,
        ),
        const SizedBox(height: 8),
        Text('If I say the name wrong', style: text.titleMedium),
        const SizedBox(height: 8),
        TextField(
          key: const Key('pronunciation-field'),
          controller: _pronunciation,
          decoration: const InputDecoration(
            labelText: 'Say it like this',
            helperText: 'Leave this blank to use the spelling.',
            border: OutlineInputBorder(),
          ),
          onSubmitted: (_) => _savePronunciation(),
        ),
        const SizedBox(height: 8),
        _Secondary(
          label: 'Use this pronunciation',
          onPressed: _savePronunciation,
        ),
        if (snapshot.pronunciationPrompt != null) ...[
          const SizedBox(height: 8),
          Text(
            snapshot.pronunciationPrompt!,
            key: const Key('pronunciation-prompt'),
            style: text.titleMedium,
          ),
        ],
        if (snapshot.spokenLine != null) ...[
          const SizedBox(height: 8),
          Text(
            snapshot.spokenLine!,
            key: const Key('spoken-line'),
            style: text.bodyLarge,
          ),
        ],
        const SizedBox(height: 12),
        _Primary(
          label: 'Play preview',
          onPressed: () => _speak(controller.playPreview()),
        ),
        const SizedBox(height: 16),
        Text('Gemini voice', style: text.titleMedium),
        const SizedBox(height: 8),
        Text(
          'Male voices are Charon, Fenrir, and Orus. Nothing is sent until you tap Preview, and that needs the Gemini key in Studio.',
          style: text.bodyMedium,
        ),
        const SizedBox(height: 8),
        _CloudVoices(
          voices: geminiTtsVoices,
          selected: snapshot.ttsEngine == 'gemini' ? snapshot.cloudVoice : '',
          onSelect: (voice) {
            controller.selectCloudVoice('gemini', voice);
            onChanged();
          },
          onPreview: (voice) => _previewCloud('gemini', voice),
        ),
        const SizedBox(height: 16),
        Text('OpenAI voice', style: text.titleMedium),
        const SizedBox(height: 8),
        Text(
          'Male voices are Onyx, Echo, and Ash. Preview uses the OpenAI key from Studio. The key stays on this device.',
          style: text.bodyMedium,
        ),
        const SizedBox(height: 8),
        _CloudVoices(
          voices: openAiTtsVoices,
          selected: snapshot.ttsEngine == 'openai' ? snapshot.cloudVoice : '',
          onSelect: (voice) {
            controller.selectCloudVoice('openai', voice);
            onChanged();
          },
          onPreview: (voice) => _previewCloud('openai', voice),
        ),
        if (_cloudMessage != null) ...[
          const SizedBox(height: 8),
          Text(
            _cloudMessage!,
            key: const Key('cloud-voice-message'),
            style: text.bodyMedium,
          ),
        ],
        const SizedBox(height: 8),
        _Secondary(
          label: 'Say it again',
          onPressed: () => _speak(controller.sayItAgain()),
        ),
        const SizedBox(height: 8),
        _Secondary(
          label: "That's wrong",
          onPressed: () {
            controller.thatsWrong();
            widget.onChanged();
          },
        ),
        const SizedBox(height: 16),
        Text('Listening', style: text.titleMedium),
        const SizedBox(height: 8),
        Text(
          'These stay off until you turn one on. Saying the name does nothing until listening is on.',
          style: text.bodyMedium,
        ),
        const SizedBox(height: 8),
        FilledButton(
          key: const Key('enable-hi-jerry'),
          onPressed: () => widget.onWake?.call(true),
          child: const Text('Enable Hi Jerry'),
        ),
        SwitchListTile(
          key: const Key('setup-wake-toggle'),
          contentPadding: EdgeInsets.zero,
          title: const Text('Listen for the wake phrase'),
          subtitle: Text(
            widget.wakeEnabled
                ? 'On. Saying the name can get a spoken answer without opening a chat first.'
                : 'Off until you turn this on. The name by itself can then get an answer.',
          ),
          value: widget.wakeEnabled,
          onChanged: widget.onWake,
        ),
        SwitchListTile(
          key: const Key('start-at-login'),
          contentPadding: EdgeInsets.zero,
          title: const Text('Start when I sign in'),
          subtitle: const Text(
            'Off. On Windows this is Start with Windows. On a Mac this opens JERRY at login.',
          ),
          value: widget.launchAtLogin,
          onChanged: widget.onLaunch,
        ),
        SwitchListTile(
          key: const Key('tray-mode'),
          contentPadding: EdgeInsets.zero,
          title: const Text('Keep listening when the window is closed'),
          subtitle: Text(
            widget.trayMode
                ? 'On. An icon stays in the system tray or the menu bar. Saying the name opens a small listening window and the answer is spoken.'
                : 'Off. Turn this on if the wake name should work after you close the window.',
          ),
          value: widget.trayMode,
          onChanged: (value) {
            if (value && !widget.wakeEnabled) {
              ScaffoldMessenger.of(context).showSnackBar(
                const SnackBar(
                  content: Text(
                    'Turn on the wake phrase first. The menu bar stays off.',
                  ),
                ),
              );
              return;
            }
            widget.onTray?.call(value);
          },
        ),
        AlwaysListeningSwitch(
          enabled: widget.alwaysListening,
          wakeEnabled: widget.wakeEnabled,
          supported: widget.backgroundSupported,
          onChanged: widget.onAlwaysListening ?? (_) {},
        ),
        const SizedBox(height: 12),
        _Primary(
          label: 'Continue',
          onPressed: () {
            controller.continueVoice();
            widget.onVoiceSaved?.call();
            widget.onChanged();
          },
        ),
        _Back(controller: controller, onChanged: widget.onChanged),
      ],
    );
  }

  void _savePronunciation() {
    if (_pronunciation.text.trim().isEmpty) {
      return;
    }
    widget.controller.savePronunciation(_pronunciation.text);
    final line = widget.controller.snapshot.spokenLine;
    if (widget.controller.snapshot.error != null || line == null) {
      widget.onChanged();
      return;
    }
    _speak(line);
  }

  Future<void> _speak(String line) async {
    widget.onChanged();
    try {
      await widget.speech.useLabel(widget.snapshot.voiceId);
      await widget.speech.speak(
        line,
        speed: widget.snapshot.speed,
        pitch: widget.snapshot.pitch,
      );
    } catch (_) {
      // The written line stays on screen when this device has no speech engine.
    }
  }

  Future<void> _previewCloud(String engine, String voice) async {
    final preview = widget.onPreviewCloud;
    final line = widget.controller.playPreview();
    widget.onChanged();
    if (preview == null) {
      setState(() => _cloudMessage = cloudPreviewRefusal(engine));
      return;
    }
    final message = await preview(engine, voice, line);
    if (!mounted) {
      return;
    }
    setState(() => _cloudMessage = message);
  }
}

class _CloudVoices extends StatelessWidget {
  const _CloudVoices({
    required this.voices,
    required this.selected,
    required this.onSelect,
    required this.onPreview,
  });

  final List<TtsVoiceOption> voices;
  final String selected;
  final ValueChanged<String> onSelect;
  final ValueChanged<String> onPreview;

  @override
  Widget build(BuildContext context) {
    return Wrap(
      spacing: 8,
      runSpacing: 8,
      children: [
        for (final voice in voices)
          Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              ChoiceChip(
                label: Text(voice.male ? '${voice.label} (male)' : voice.label),
                selected: selected == voice.id,
                onSelected: (_) => onSelect(voice.id),
              ),
              const SizedBox(width: 4),
              TextButton(
                key: Key('preview-${voice.engine}-${voice.id}'),
                onPressed: () => onPreview(voice.id),
                child: const Text('Preview'),
              ),
            ],
          ),
      ],
    );
  }
}

class _ChoiceRow extends StatelessWidget {
  const _ChoiceRow({
    required this.label,
    required this.values,
    required this.selected,
    required this.onSelected,
  });

  final String label;
  final List<String> values;
  final String selected;
  final ValueChanged<String> onSelected;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(label, style: Theme.of(context).textTheme.labelLarge),
          const SizedBox(height: 4),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final value in values)
                ChoiceChip(
                  label: Text(value),
                  selected: selected == value,
                  onSelected: (_) => onSelected(value),
                ),
            ],
          ),
        ],
      ),
    );
  }
}

class _Devices extends StatefulWidget {
  const _Devices({
    required this.controller,
    required this.snapshot,
    required this.onChanged,
  });

  final DemoOnboarding controller;
  final OnboardingSnapshot snapshot;
  final VoidCallback onChanged;

  @override
  State<_Devices> createState() => _DevicesState();
}

class _DevicesState extends State<_Devices> {
  final _name = TextEditingController();

  @override
  void dispose() {
    _name.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final snapshot = widget.snapshot;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        for (final name in const ['Phone', 'Laptop'])
          CheckboxListTile(
            value: snapshot.devices.contains(name),
            onChanged: (_) {
              widget.controller.toggleDevice(name);
              widget.onChanged();
            },
            title: Text(name),
            contentPadding: EdgeInsets.zero,
            controlAffinity: ListTileControlAffinity.leading,
          ),
        const SizedBox(height: 8),
        TextField(
          key: const Key('device-name-field'),
          controller: _name,
          decoration: const InputDecoration(
            labelText: 'Friendly name',
            border: OutlineInputBorder(),
          ),
        ),
        const SizedBox(height: 8),
        _Secondary(
          label: 'Add a device',
          onPressed: () {
            widget.controller.addDevice(_name.text);
            widget.onChanged();
          },
        ),
        const SizedBox(height: 4),
        Text(
          'After you sign in, Settings shows a pairing code. The new device syncs your assistant and settings on its own.',
          style: Theme.of(context).textTheme.bodyMedium,
        ),
        if (snapshot.devices.isNotEmpty) ...[
          const SizedBox(height: 8),
          Text(snapshot.devices.join(', '), key: const Key('device-list')),
        ],
        const SizedBox(height: 8),
        _Primary(
          label: 'Continue',
          onPressed: () {
            widget.controller.continueDevices();
            widget.onChanged();
          },
        ),
        _Back(controller: widget.controller, onChanged: widget.onChanged),
      ],
    );
  }
}

class _Permissions extends StatelessWidget {
  const _Permissions({
    required this.controller,
    required this.snapshot,
    required this.onChanged,
  });

  final DemoOnboarding controller;
  final OnboardingSnapshot snapshot;
  final VoidCallback onChanged;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _PermissionChoice(
          title: 'Messages',
          levels: const {
            'confirm': 'Confirm first',
            'ask': 'Ask each time',
            'deny': "Don't allow",
          },
          selected: snapshot.permissions['messages'] ?? 'confirm',
          onSelected: (level) {
            controller.setPermission('messages', level);
            onChanged();
          },
        ),
        _PermissionChoice(
          title: 'Notifications',
          levels: const {
            'ask': 'Ask each time',
            'allow': 'Allow',
            'deny': "Don't allow",
          },
          selected: snapshot.permissions['notifications'] ?? 'ask',
          onSelected: (level) {
            controller.setPermission('notifications', level);
            onChanged();
          },
        ),
        _PermissionChoice(
          title: 'Files',
          levels: const {
            'ask': 'Ask each time',
            'allow': 'Allow',
            'deny': "Don't allow",
          },
          selected: snapshot.permissions['files'] ?? 'ask',
          onSelected: (level) {
            controller.setPermission('files', level);
            onChanged();
          },
        ),
        const ListTile(
          contentPadding: EdgeInsets.zero,
          title: Text('Microphone'),
          subtitle: Text(
            'Asked when Hi Jerry is turned on. A listening indicator shows while the microphone is on.',
          ),
        ),
        const SizedBox(height: 12),
        MailClientForm(secrets: SecureMailSecrets()),
        const SizedBox(height: 12),
        BriefingChoice(
          asked: snapshot.briefingAsked,
          spoken: snapshot.briefingSpoken,
          time: snapshot.briefingTime,
          onSave: (spoken, time) async {
            controller.chooseBriefing(spoken: spoken, time: time);
            onChanged();
          },
        ),
        _Primary(
          label: 'Continue',
          onPressed: () {
            controller.continuePermissions();
            onChanged();
          },
        ),
        _Back(controller: controller, onChanged: onChanged),
      ],
    );
  }
}

class _PermissionChoice extends StatelessWidget {
  const _PermissionChoice({
    required this.title,
    required this.levels,
    required this.selected,
    required this.onSelected,
  });

  final String title;
  final Map<String, String> levels;
  final String selected;
  final ValueChanged<String> onSelected;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(title, style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 6),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final entry in levels.entries)
                ChoiceChip(
                  label: Text(entry.value),
                  selected: selected == entry.key,
                  onSelected: (_) => onSelected(entry.key),
                ),
            ],
          ),
        ],
      ),
    );
  }
}

class _SummaryStep extends StatelessWidget {
  const _SummaryStep({
    required this.controller,
    required this.snapshot,
    required this.onChanged,
    this.onModel,
  });

  final DemoOnboarding controller;
  final OnboardingSnapshot snapshot;
  final VoidCallback onChanged;
  final ValueChanged<ModelChoice>? onModel;

  @override
  Widget build(BuildContext context) {
    final modelReady = snapshot.modelChoice != null;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        SummaryCard(snapshot: snapshot),
        const SizedBox(height: 16),
        Text(
          'Choose a language model before you finish. JERRY will not pick one for you.',
          style: Theme.of(context).textTheme.bodyLarge,
        ),
        const SizedBox(height: 8),
        ModelPanel(
          route: snapshot.modelRoute,
          current: snapshot.modelChoice == null
              ? null
              : ModelChoice(
                  choice: snapshot.modelChoice!,
                  baseUrl: snapshot.modelBaseUrl ?? '',
                  model: snapshot.modelName ?? '',
                  route: snapshot.modelRoute ?? '',
                ),
          onRoute: (route) {
            controller.chooseModelRoute(route);
            onChanged();
          },
          onChoice: (choice) {
            if (choice.choice == 'skipped') {
              controller.skipModel();
            } else {
              controller.connectModel(
                choice.baseUrl,
                choice.model,
                route: choice.route,
              );
            }
            onModel?.call(choice);
            onChanged();
          },
        ),
        const SizedBox(height: 16),
        _Primary(
          label: 'Looks right',
          onPressed: modelReady
              ? () {
                  controller.finish();
                  onChanged();
                }
              : null,
        ),
        _Back(controller: controller, onChanged: onChanged),
      ],
    );
  }
}

class _Ready extends StatelessWidget {
  const _Ready({required this.snapshot, required this.onHome});

  final OnboardingSnapshot snapshot;
  final VoidCallback onHome;

  @override
  Widget build(BuildContext context) {
    final greeting = snapshot.userName == null
        ? null
        : OnboardingCopy.introduced(
            snapshot.userName!,
            snapshot.assistantName ?? '',
          );
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (greeting != null)
          Text(greeting, style: Theme.of(context).textTheme.titleLarge),
        const SizedBox(height: 12),
        SummaryCard(snapshot: snapshot),
        const SizedBox(height: 16),
        _Primary(label: 'Go to home', onPressed: onHome),
      ],
    );
  }
}

class _Back extends StatelessWidget {
  const _Back({required this.controller, required this.onChanged});

  final DemoOnboarding controller;
  final VoidCallback onChanged;

  @override
  Widget build(BuildContext context) {
    return Align(
      alignment: Alignment.centerLeft,
      child: TextButton(
        onPressed: () {
          controller.back();
          onChanged();
        },
        child: const Text('Back'),
      ),
    );
  }
}

class _Primary extends StatelessWidget {
  const _Primary({required this.label, required this.onPressed});

  final String label;
  final VoidCallback? onPressed;

  @override
  Widget build(BuildContext context) {
    return FilledButton(
      style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(48)),
      onPressed: onPressed,
      child: Text(label),
    );
  }
}

class _Secondary extends StatelessWidget {
  const _Secondary({required this.label, required this.onPressed});

  final String label;
  final VoidCallback? onPressed;

  @override
  Widget build(BuildContext context) {
    return OutlinedButton(
      style: OutlinedButton.styleFrom(minimumSize: const Size.fromHeight(48)),
      onPressed: onPressed,
      child: Text(label),
    );
  }
}
