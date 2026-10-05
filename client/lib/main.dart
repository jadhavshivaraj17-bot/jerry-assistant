import 'package:flutter/material.dart';

import 'onboarding/controller.dart';
import 'onboarding/flow.dart';
import 'onboarding/summary_card.dart';
import 'product.dart';
import 'speech/speech_preview.dart';
import 'theme.dart';

void main() {
  runApp(const JerryApp());
}

class JerryApp extends StatefulWidget {
  const JerryApp({super.key, this.speech});

  final SpeechPreview? speech;

  @override
  State<JerryApp> createState() => _JerryAppState();
}

class _JerryAppState extends State<JerryApp> {
  final DemoOnboarding _onboarding = DemoOnboarding();
  ThemeMode _themeMode = ThemeMode.system;
  bool _atHome = false;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: productName,
      debugShowCheckedModeBanner: false,
      theme: jerryTheme(Brightness.light),
      darkTheme: jerryTheme(Brightness.dark),
      themeMode: _themeMode,
      home: _atHome
          ? HomeShell(
              themeMode: _themeMode,
              onThemeMode: (mode) => setState(() => _themeMode = mode),
              setup: _onboarding.snapshot,
            )
          : OnboardingFlow(
              controller: _onboarding,
              speech: widget.speech,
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
  });

  final ThemeMode themeMode;
  final ValueChanged<ThemeMode> onThemeMode;
  final OnboardingSnapshot setup;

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
              'Setup can play a short preview on this device. The service remembers the step you reached, including names you turned down. Chat, device skills, and phone-to-laptop remote control come later.',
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
  });

  final ThemeMode themeMode;
  final ValueChanged<ThemeMode> onThemeMode;
  final OnboardingSnapshot setup;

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
        const _InfoCard(
          title: 'Language model',
          body:
              'You will enter an OpenAI-compatible base URL, model, and API key here. The key will be stored in the device keystore. No key is included with the app.',
        ),
        _InfoCard(
          title: 'Identity',
          body:
              '$name is the display name from setup. The wake phrase and pronunciation are on the summary. This screen does not rename the assistant.',
        ),
        const _InfoCard(
          title: 'Laptop and phone',
          body:
              'Pairing and the away-from-home relay are not connected yet. Commands will require your account and an audit entry before a laptop runs them.',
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
