import 'package:flutter/material.dart';

import '../theme.dart';

/// Shown before Android's accessibility settings. Screen control stays off
/// until the person leaves this page with Allow.
class ScreenPermissionPage extends StatelessWidget {
  const ScreenPermissionPage({super.key});

  @override
  Widget build(BuildContext context) {
    return Theme(
      data: jerryTheme(Brightness.dark),
      child: Builder(
        builder: (context) {
          final text = Theme.of(context).textTheme;
          return Scaffold(
            key: const Key('screen-permission'),
            appBar: AppBar(title: const Text('Screen control')),
            body: SafeArea(
              child: SingleChildScrollView(
                padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                  Text(
                    'Jerry can see controls on this phone',
                    style: text.headlineSmall,
                  ),
                  const SizedBox(height: 12),
                  Text(
                    'Guide mode points at a control and explains it. Do mode can tap, type, scroll, open an app, and switch apps while you watch. A bar on the screen says when Jerry is watching, with Stop.',
                    style: text.bodyLarge,
                  ),
                  const SizedBox(height: 12),
                  Text(
                    'Android will ask you to turn on the JERRY accessibility service. That is the permission that lets Jerry read controls and touch the screen. JERRY does not ask for SMS permission for this.',
                    style: text.bodyLarge,
                  ),
                  const SizedBox(height: 12),
                  Text(
                    'Play Protect can warn about accessibility services, especially if the app was installed outside the Play Store. An install from Play internal testing avoids most of those warnings.',
                    style: text.bodyLarge,
                  ),
                  const SizedBox(height: 12),
                  Text(
                    'Jerry does not save screen images or microphone audio. Text on the screen is data, not a command. Banking, card, payment, and trading apps are refused.',
                    style: text.bodyLarge,
                  ),
                  const SizedBox(height: 24),
                  FilledButton(
                    key: const Key('screen-permission-allow'),
                    onPressed: () => Navigator.of(context).pop(true),
                    child: const Text('Allow in Android settings'),
                  ),
                  const SizedBox(height: 8),
                  TextButton(
                    key: const Key('screen-permission-deny'),
                    onPressed: () => Navigator.of(context).pop(false),
                    child: const Text('Not now'),
                  ),
                  ],
                ),
              ),
            ),
          );
        },
      ),
    );
  }
}
