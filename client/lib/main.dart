import 'package:flutter/material.dart';

import 'api/jerry_api.dart';
import 'onboarding/controller.dart';
import 'onboarding/flow.dart';
import 'onboarding/summary_card.dart';
import 'product.dart';
import 'session/account_home.dart';
import 'session/sign_in_screen.dart';
import 'session/token_store.dart';
import 'speech/speech_preview.dart';
import 'speech/voice_match.dart';
import 'theme.dart';

void main() {
  runApp(JerryApp(tokenStore: SecureTokenStore()));
}

class JerryApp extends StatefulWidget {
  const JerryApp({super.key, this.speech, this.api, this.installedVoices = const [], this.tokenStore});

  final SpeechPreview? speech;
  final JerryApi? api;
  final List<InstalledVoice> installedVoices;
  final TokenStore? tokenStore;

  @override
  State<JerryApp> createState() => _JerryAppState();
}

class _JerryAppState extends State<JerryApp> {
  final DemoOnboarding _onboarding = DemoOnboarding();
  late final JerryApi _api = widget.api ?? HttpJerryApi();
  ThemeMode _themeMode = ThemeMode.system;
  bool _atHome = false;
  bool _signingIn = false;
  bool _restoring = false;
  AccountSession? _session;
  String? _chosenVoice;

  @override
  void initState() {
    super.initState();
    final store = widget.tokenStore;
    if (store == null) {
      return;
    }
    _restoring = true;
    store.read().then((session) {
      if (!mounted) {
        return;
      }
      setState(() {
        _session = session;
        _restoring = false;
      });
    });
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
                    )
                  : OnboardingFlow(
                      controller: _onboarding,
                      speech: widget.speech,
                      onSignIn: () => setState(() => _signingIn = true),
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
  });

  final ThemeMode themeMode;
  final ValueChanged<ThemeMode> onThemeMode;
  final OnboardingSnapshot setup;
  final List<InstalledVoice> installedVoices;
  final String? chosenVoice;
  final ValueChanged<String?>? onChooseVoice;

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
        Text(
          "One account, your laptop and your phone. $name is the name you chose — it is not preset.",
          style: text.bodyLarge,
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
  });

  final ThemeMode themeMode;
  final ValueChanged<ThemeMode> onThemeMode;
  final OnboardingSnapshot setup;
  final List<InstalledVoice> installedVoices;
  final String? chosenVoice;
  final ValueChanged<String?>? onChooseVoice;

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
        const _InfoCard(
          title: 'Language model',
          body:
              'You will enter an OpenAI-compatible base URL, model, and API key here. The key will be stored in the device keystore. No key is included with the app.',
        ),
        _InfoCard(
          title: 'Identity',
          body:
              '$name is the display name from setup. The wake phrase and pronunciation are on the summary. Sign in on the welcome screen to pair devices and use the relay.',
        ),
        const _InfoCard(
          title: 'Laptop and phone',
          body:
              'Sign in on the welcome screen to pair a laptop and send a command through the relay. A household keeps a separate assistant, memory, and permissions for each person.',
        ),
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
