import 'package:flutter/material.dart';

import 'api/jerry_api.dart';
import 'onboarding/controller.dart';
import 'onboarding/flow.dart';
import 'onboarding/summary_card.dart';
import 'product.dart';
import 'messages/mail_setup.dart';
import 'messages/oauth.dart';
import 'schedule/briefing_choice.dart';
import 'schedule/engines.dart';
import 'schedule/local_notifications.dart';
import 'schedule/prompts.dart';
import 'studio/vault.dart';
import 'session/account_home.dart';
import 'session/model_panel.dart';
import 'session/sign_in_screen.dart';
import 'session/token_store.dart';
import 'session/device_llm.dart';
import 'speech/platform_speech_to_text.dart';
import 'speech/speech_engine.dart';
import 'speech/speech_preview.dart';
import 'speech/voice_match.dart';
import 'text/bidi.dart';
import 'theme.dart';

void main() {
  final speechToText = PlatformSpeechToText();
  final presence = WakePresence();
  final notifications = PlatformLocalNotifier();
  runApp(
    JerryApp(
      tokenStore: SecureTokenStore(),
      relayStore: SecureRelayStore(),
      modelStore: SecureModelStore(),
      vault: SecureProviderVault(),
      speechSettings: SecureSpeechSettings(),
      speech: PlatformSpeech(),
      speechToText: speechToText,
      wakeWord: OnDeviceWakeWord(speechToText, isInFront: presence.call),
      wakePresence: presence,
      notifier: notifications,
      alarms: PlatformAlarmScheduler(notifications),
      calendar: PlatformDeviceCalendar(),
      backgroundWake: PlatformBackgroundWake(),
    ),
  );
}

class JerryApp extends StatefulWidget {
  const JerryApp({
    super.key,
    this.speech,
    this.api,
    this.installedVoices = const [],
    this.tokenStore,
    this.relayStore,
    this.modelStore,
    this.vault,
    this.speechSettings,
    this.deviceLlm,
    this.speechToText,
    this.wakeWord,
    this.wakePresence,
    this.notifier,
    this.alarms,
    this.calendar,
    this.backgroundWake,
  });

  final SpeechPreview? speech;
  final JerryApi? api;
  final List<InstalledVoice> installedVoices;
  final TokenStore? tokenStore;
  final RelayChoiceStore? relayStore;
  final ModelStore? modelStore;
  final ProviderVaultStore? vault;
  final SpeechSettingsStore? speechSettings;
  final DeviceLlm? deviceLlm;
  final SpeechToTextEngine? speechToText;
  final WakeWordEngine? wakeWord;
  final WakePresence? wakePresence;
  final LocalNotifier? notifier;
  final AlarmScheduler? alarms;
  final DeviceCalendar? calendar;
  final BackgroundWake? backgroundWake;

  @override
  State<JerryApp> createState() => _JerryAppState();
}

class _JerryAppState extends State<JerryApp> {
  final DemoOnboarding _onboarding = DemoOnboarding();
  late JerryApi _api = widget.api ?? HttpJerryApi();
  ThemeMode _themeMode = ThemeMode.system;
  bool _atHome = false;
  bool _signingIn = false;
  bool _restoring = false;
  AccountSession? _session;
  String? _chosenVoice;
  var _wakeEnabled = false;
  var _alwaysListening = false;

  @override
  void initState() {
    super.initState();
    if (widget.tokenStore == null && widget.relayStore == null && widget.modelStore == null && widget.speechSettings == null) {
      return;
    }
    _restoring = true;
    _restore();
  }

  Future<void> _restore() async {
    final session = await widget.tokenStore?.read();
    final relay = await widget.relayStore?.read();
    final model = await widget.modelStore?.read();
    final wake = await widget.speechSettings?.readWake() ?? false;
    final always = await widget.speechSettings?.readAlwaysListening() ?? false;
    if (!mounted) {
      return;
    }
    if (model != null) {
      if (model.choice == 'skipped') {
        _onboarding.skipModel();
      } else if (model.connected) {
        _onboarding.connectModel(model.baseUrl, model.model, route: model.route);
      }
      if (model.route == 'device' || model.route == 'relay') {
        _onboarding.chooseModelRoute(model.route);
      }
    }
    if (relay != null) {
      _onboarding.chooseRelay(relay.mode);
      if (widget.api == null) {
        _api = HttpJerryApi(baseUrl: relay.url);
      }
    }
    setState(() {
      _session = session;
      _wakeEnabled = wake;
      _alwaysListening = always && (widget.backgroundWake?.supported ?? false);
      _restoring = false;
    });
    widget.wakePresence?.alwaysListening = _alwaysListening;
    if (_alwaysListening) {
      await widget.backgroundWake?.start();
    }
  }

  Future<void> _rememberAlways(bool enabled) async {
    await widget.speechSettings?.writeAlwaysListening(enabled);
    if (enabled) {
      await widget.backgroundWake?.start();
    } else {
      await widget.backgroundWake?.stop();
    }
    widget.wakePresence?.alwaysListening = enabled;
    if (mounted) {
      setState(() => _alwaysListening = enabled);
    }
  }

  void _rememberModel(ModelChoice choice) {
    widget.modelStore?.write(choice);
    if (choice.choice == 'skipped') {
      _onboarding.skipModel();
    } else {
      _onboarding.connectModel(choice.baseUrl, choice.model, route: choice.route);
    }
    if (choice.route == 'device' || choice.route == 'relay') {
      _onboarding.chooseModelRoute(choice.route);
    }
  }

  Future<void> _rememberRoute(String route) async {
    _onboarding.chooseModelRoute(route);
    final existing = await widget.modelStore?.read();
    if (existing != null && existing.connected) {
      await widget.modelStore?.write(
        ModelChoice(
          choice: existing.choice,
          baseUrl: existing.baseUrl,
          model: existing.model,
          apiKey: existing.apiKey,
          route: route,
        ),
      );
    }
    if (mounted) {
      setState(() {});
    }
  }

  Future<void> _rememberWake(bool enabled) async {
    await widget.speechSettings?.writeWake(enabled);
    if (mounted) {
      setState(() => _wakeEnabled = enabled);
    }
  }

  void _rememberRelay(String mode) {
    final choice = choiceFor(mode);
    _onboarding.chooseRelay(mode);
    widget.relayStore?.write(choice);
    if (widget.api == null) {
      _api = HttpJerryApi(baseUrl: choice.url);
    }
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: productName,
      debugShowCheckedModeBanner: false,
      theme: jerryTheme(Brightness.light),
      darkTheme: jerryTheme(Brightness.dark),
      themeMode: _themeMode,
      home: _restoring
          ? const Scaffold(body: Center(child: CircularProgressIndicator()))
          : _session != null
              ? AccountHome(
              api: _api,
              session: _session!,
              modelStore: widget.modelStore,
              vault: widget.vault,
              deviceLlm: widget.deviceLlm,
              speech: widget.speech,
              speechToText: widget.speechToText,
              wakeWord: widget.wakeWord,
              wakeEnabled: _wakeEnabled,
              alwaysListening: _alwaysListening,
              onAlwaysListening: _rememberAlways,
              backgroundWake: widget.backgroundWake,
              notifier: widget.notifier,
              alarms: widget.alarms,
              calendar: widget.calendar,
              wakePhrase: _onboarding.snapshot.wakePhrase,
              speed: _onboarding.snapshot.speed,
              pitch: _onboarding.snapshot.pitch,
              onSignedOut: () {
                widget.tokenStore?.clear();
                setState(() => _session = null);
              },
            )
          : _signingIn
              ? SignInScreen(
                  api: _api,
                  onSignedIn: (session) {
                    widget.tokenStore?.write(session);
                    setState(() {
                      _session = session;
                      _signingIn = false;
                    });
                  },
                  onBack: () => setState(() => _signingIn = false),
                )
              : _atHome
                  ? HomeShell(
                      themeMode: _themeMode,
                      onThemeMode: (mode) => setState(() => _themeMode = mode),
                      setup: _onboarding.snapshot,
                      installedVoices: widget.installedVoices,
                      chosenVoice: _chosenVoice,
                      onChooseVoice: (name) => setState(() => _chosenVoice = name),
                      onAddDevice: () => setState(() => _signingIn = true),
                      onRelay: (mode) => setState(() => _rememberRelay(mode)),
                      onModel: (choice) => setState(() => _rememberModel(choice)),
                      onRoute: (route) => _rememberRoute(route),
                      wakeEnabled: _wakeEnabled,
                      onWake: (enabled) => _rememberWake(enabled),
                      alwaysListening: _alwaysListening,
                      onAlwaysListening: _rememberAlways,
                      backgroundSupported: widget.backgroundWake?.supported ?? false,
                      onBriefing: (spoken, time) => setState(() => _onboarding.chooseBriefing(spoken: spoken, time: time)),
                    )
                  : OnboardingFlow(
                      controller: _onboarding,
                      speech: widget.speech,
                      onSignIn: () => setState(() => _signingIn = true),
                      onRelay: (mode) => setState(() => _rememberRelay(mode)),
                      onModel: (choice) => setState(() => _rememberModel(choice)),
                      speechToText: widget.speechToText,
                      onHome: () => setState(() => _atHome = true),
                    ),
    );
  }
}

class HomeShell extends StatefulWidget {
  const HomeShell({
    super.key,
    required this.themeMode,
    required this.onThemeMode,
    required this.setup,
    this.installedVoices = const [],
    this.chosenVoice,
    this.onChooseVoice,
    this.onAddDevice,
    this.onRelay,
    this.onModel,
    this.onRoute,
    this.wakeEnabled = false,
    this.onWake,
    this.alwaysListening = false,
    this.onAlwaysListening,
    this.backgroundSupported = false,
    this.onBriefing,
  });

  final ThemeMode themeMode;
  final ValueChanged<ThemeMode> onThemeMode;
  final OnboardingSnapshot setup;
  final List<InstalledVoice> installedVoices;
  final String? chosenVoice;
  final ValueChanged<String?>? onChooseVoice;
  final VoidCallback? onAddDevice;
  final ValueChanged<String>? onRelay;
  final ValueChanged<ModelChoice>? onModel;
  final ValueChanged<String>? onRoute;
  final bool wakeEnabled;
  final ValueChanged<bool>? onWake;
  final bool alwaysListening;
  final ValueChanged<bool>? onAlwaysListening;
  final bool backgroundSupported;
  final void Function(bool spoken, String? time)? onBriefing;

  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> {
  int _index = 0;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text(productName)),
      body: _index == 0
          ? HomePage(setup: widget.setup)
          : SettingsPage(
              themeMode: widget.themeMode,
              onThemeMode: widget.onThemeMode,
              setup: widget.setup,
              installedVoices: widget.installedVoices,
              chosenVoice: widget.chosenVoice,
              onChooseVoice: widget.onChooseVoice,
              onAddDevice: widget.onAddDevice,
              onRelay: widget.onRelay,
              onModel: widget.onModel,
              onRoute: widget.onRoute,
              wakeEnabled: widget.wakeEnabled,
              onWake: widget.onWake,
              alwaysListening: widget.alwaysListening,
              onAlwaysListening: widget.onAlwaysListening,
              backgroundSupported: widget.backgroundSupported,
              onBriefing: widget.onBriefing,
            ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _index,
        onDestinationSelected: (value) => setState(() => _index = value),
        destinations: const [
          NavigationDestination(
            icon: Icon(Icons.home_outlined),
            selectedIcon: Icon(Icons.home),
            label: 'Home',
          ),
          NavigationDestination(
            icon: Icon(Icons.settings_outlined),
            selectedIcon: Icon(Icons.settings),
            label: 'Settings',
          ),
        ],
      ),
    );
  }
}

class HomePage extends StatelessWidget {
  const HomePage({super.key, required this.setup});

  final OnboardingSnapshot setup;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final name = setup.assistantName ?? 'your assistant';
    return ListView(
      padding: const EdgeInsets.fromLTRB(20, 8, 20, 28),
      children: [
        Text('Personal assistant', style: text.headlineMedium),
        const SizedBox(height: 8),
        Text.rich(
          TextSpan(
            style: text.bodyLarge,
            children: [
              const TextSpan(text: 'One account, your laptop and your phone. '),
              TextSpan(text: isolateName(name)),
              const TextSpan(text: ' is the name you chose — it is not preset.'),
            ],
          ),
          key: const Key('home-name-line'),
        ),
        const SizedBox(height: 20),
        SummaryCard(snapshot: setup),
        const SizedBox(height: 8),
        const _InfoCard(
          title: 'This build',
          body:
              'Setup can play a short preview on this device, and it can finish if the device stays quiet. Sign in to pair a laptop and send it a command through the relay.',
        ),
      ],
    );
  }
}

class SettingsPage extends StatelessWidget {
  const SettingsPage({
    super.key,
    required this.themeMode,
    required this.onThemeMode,
    required this.setup,
    this.installedVoices = const [],
    this.chosenVoice,
    this.onChooseVoice,
    this.onAddDevice,
    this.onRelay,
    this.onModel,
    this.onRoute,
    this.wakeEnabled = false,
    this.onWake,
    this.alwaysListening = false,
    this.onAlwaysListening,
    this.backgroundSupported = false,
    this.onBriefing,
  });

  final ThemeMode themeMode;
  final ValueChanged<ThemeMode> onThemeMode;
  final OnboardingSnapshot setup;
  final List<InstalledVoice> installedVoices;
  final String? chosenVoice;
  final ValueChanged<String?>? onChooseVoice;
  final VoidCallback? onAddDevice;
  final ValueChanged<String>? onRelay;
  final ValueChanged<ModelChoice>? onModel;
  final ValueChanged<String>? onRoute;
  final bool wakeEnabled;
  final ValueChanged<bool>? onWake;
  final bool alwaysListening;
  final ValueChanged<bool>? onAlwaysListening;
  final bool backgroundSupported;
  final void Function(bool spoken, String? time)? onBriefing;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final name = setup.assistantName ?? 'the assistant';
    return ListView(
      padding: const EdgeInsets.fromLTRB(20, 8, 20, 28),
      children: [
        Text('Settings', style: text.headlineMedium),
        const SizedBox(height: 16),
        Text('Appearance', style: text.titleMedium),
        const SizedBox(height: 8),
        SegmentedButton<ThemeMode>(
          segments: const [
            ButtonSegment(value: ThemeMode.system, label: Text('System')),
            ButtonSegment(value: ThemeMode.light, label: Text('Light')),
            ButtonSegment(value: ThemeMode.dark, label: Text('Dark')),
          ],
          selected: {themeMode},
          onSelectionChanged: (selection) => onThemeMode(selection.first),
        ),
        const SizedBox(height: 20),
        Text('Installed voice', style: text.titleMedium),
        const SizedBox(height: 8),
        Text(
          'Clear, Warm, and Bright use the closest installed voice, and fall back to the device default. Pick a specific voice when you want one.',
          style: text.bodyMedium,
        ),
        const SizedBox(height: 8),
        DropdownButton<String?>(
          key: const Key('installed-voice'),
          isExpanded: true,
          value: chosenVoice,
          hint: Text(matchInstalledVoice(setup.voiceId, installedVoices) ?? 'Device default'),
          items: [
            const DropdownMenuItem<String?>(value: null, child: Text('Match the voice label')),
            for (final voice in installedVoices)
              DropdownMenuItem<String?>(value: voice.name, child: Text(voice.name)),
          ],
          onChanged: onChooseVoice,
        ),
        const SizedBox(height: 20),
        ModelPanel(
          route: setup.modelRoute,
          current: setup.modelChoice == null
              ? null
              : ModelChoice(
                  choice: setup.modelChoice!,
                  baseUrl: setup.modelBaseUrl ?? '',
                  model: setup.modelName ?? '',
                  route: setup.modelRoute ?? '',
                ),
          onRoute: onRoute,
          onChoice: onModel ?? (_) {},
        ),
        const SizedBox(height: 12),
        SwitchListTile(
          key: const Key('wake-toggle'),
          contentPadding: EdgeInsets.zero,
          title: const Text('Listen for the wake phrase'),
          subtitle: Text(
            wakeEnabled
                ? (setup.wakePhrase == null || setup.wakePhrase!.isEmpty
                      ? 'Listening while this app is open. The microphone turns off when you leave. Phones do not keep listening in the background.'
                      : 'While this app is open it can hear “${setup.wakePhrase}”. The microphone turns off when you leave. Phones do not keep listening in the background.')
                : 'Off unless you turn this on. It listens only while this app is open. Phones do not keep listening in the background.',
          ),
          value: wakeEnabled,
          onChanged: onWake,
        ),
        AlwaysListeningSwitch(
          enabled: alwaysListening,
          wakeEnabled: wakeEnabled,
          supported: backgroundSupported,
          onChanged: onAlwaysListening ?? (_) {},
        ),
        const SizedBox(height: 12),
        MailClientForm(secrets: SecureMailSecrets()),
        const SizedBox(height: 16),
        BriefingChoice(
          asked: setup.briefingAsked,
          spoken: setup.briefingSpoken,
          time: setup.briefingTime,
          onSave: (spoken, time) async {
            onBriefing?.call(spoken, time);
          },
        ),
        const SizedBox(height: 20),
        _InfoCard(
          title: 'Identity',
          body:
              '${isolateName(name)} is the display name from setup. The wake phrase and pronunciation are on the summary. Sign in on the welcome screen to pair devices and use the relay.',
        ),
        const _InfoCard(
          title: 'Your data',
          body:
              'Sign in to export this account, reset the personality, reset everything, or delete it. Resetting the personality keeps memory. Resetting everything keeps the assistant id. Deleting the account removes personal data. Type RESET or DELETE when you are signed in.',
        ),
        const _InfoCard(
          title: 'Laptop and phone',
          body:
              'Add a phone or a laptop at any time. After you sign in, the account screen shows a pairing code. The new device picks up your assistant, settings, and the data that belongs on it.',
        ),
        Text('Relay', style: text.titleMedium),
        const SizedBox(height: 8),
        Text(
          setup.relayMode == null
              ? 'Choose the JERRY cloud or a relay on your own machine. Nothing is selected until you tap one.'
              : setup.relayMode == 'hosted'
              ? 'Using the JERRY cloud at ${setup.relayUrl}.'
              : 'Using the relay on your machine at ${setup.relayUrl}.',
          style: text.bodyMedium,
        ),
        const SizedBox(height: 8),
        OutlinedButton(onPressed: onRelay == null ? null : () => onRelay!('hosted'), child: const Text('JERRY cloud')),
        const SizedBox(height: 8),
        OutlinedButton(
          onPressed: onRelay == null ? null : () => onRelay!('self_hosted'),
          child: const Text('On my own machine'),
        ),
        const SizedBox(height: 8),
        FilledButton(onPressed: onAddDevice, child: const Text('Add a device')),
      ],
    );
  }
}

class _InfoCard extends StatelessWidget {
  const _InfoCard({required this.title, required this.body});

  final String title;
  final String body;

  @override
  Widget build(BuildContext context) {
    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(title, style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 6),
            Text(body, style: Theme.of(context).textTheme.bodyMedium),
          ],
        ),
      ),
    );
  }
}
