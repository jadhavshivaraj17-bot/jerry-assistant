import 'package:flutter/material.dart';

import 'product.dart';
import 'theme.dart';

void main() {
  runApp(const JerryApp());
}

class JerryApp extends StatefulWidget {
  const JerryApp({super.key});

  @override
  State<JerryApp> createState() => _JerryAppState();
}

class _JerryAppState extends State<JerryApp> {
  ThemeMode _themeMode = ThemeMode.system;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: productName,
      debugShowCheckedModeBanner: false,
      theme: jerryTheme(Brightness.light),
      darkTheme: jerryTheme(Brightness.dark),
      themeMode: _themeMode,
      home: HomeShell(
        themeMode: _themeMode,
        onThemeMode: (mode) => setState(() => _themeMode = mode),
      ),
    );
  }
}

class HomeShell extends StatefulWidget {
  const HomeShell({
    super.key,
    required this.themeMode,
    required this.onThemeMode,
  });

  final ThemeMode themeMode;
  final ValueChanged<ThemeMode> onThemeMode;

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
          ? const HomePage()
          : SettingsPage(
              themeMode: widget.themeMode,
              onThemeMode: widget.onThemeMode,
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
  const HomePage({super.key});

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return ListView(
      padding: const EdgeInsets.fromLTRB(20, 8, 20, 28),
      children: [
        Text('Personal assistant', style: text.headlineMedium),
        const SizedBox(height: 8),
        Text(
          'One account, your laptop and your phone. The assistant’s name is chosen with you — it is not preset.',
          style: text.bodyLarge,
        ),
        const SizedBox(height: 20),
        const _InfoCard(
          title: 'Name',
          body:
              'On first run the assistant will propose a name from your personality and language. You can keep it, ask for another, or type your own. “Your name is …” changes the display name only.',
        ),
        const _InfoCard(
          title: 'This build',
          body:
              'Phase 1 is the identity service: a server-issued assistant id, name history, and an append-only audit log. Renaming does not change your account, permissions, subscription, or memories.',
        ),
        const _InfoCard(
          title: 'Not in this build yet',
          body:
              'Voice, chat, device skills, reminders, and phone-to-laptop remote control are later phases. Nothing here sends a message or runs a command.',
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
  });

  final ThemeMode themeMode;
  final ValueChanged<ThemeMode> onThemeMode;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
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
        const _InfoCard(
          title: 'Identity',
          body:
              'Display name, wake phrase, and personality are edited after onboarding. This shell does not assign them.',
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
