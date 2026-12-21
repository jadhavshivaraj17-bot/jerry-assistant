import 'package:flutter/material.dart';

import '../theme.dart';
import 'mode.dart';

class BackgroundScreen extends StatefulWidget {
  const BackgroundScreen({super.key, required this.mode, this.onBattery});

  final BackgroundMode mode;
  final Future<void> Function()? onBattery;

  @override
  State<BackgroundScreen> createState() => _BackgroundScreenState();
}

class _BackgroundScreenState extends State<BackgroundScreen> {
  @override
  Widget build(BuildContext context) {
    final mode = widget.mode;
    return Theme(
      data: jerryHudTheme,
      child: Scaffold(
        appBar: AppBar(title: const Text('BACKGROUND')),
        body: ListView(
          padding: const EdgeInsets.all(20),
          children: [
            Text(mode.status, key: const Key('background-status')),
            const SizedBox(height: 12),
            Text('Hotkey ${BackgroundMode.hotkey} pauses or resumes listening.'),
            const SizedBox(height: 16),
            SwitchListTile(
              key: const Key('start-on-boot'),
              contentPadding: EdgeInsets.zero,
              title: const Text('Start on boot'),
              subtitle: const Text('Off until you turn it on. Jerry can start its background service after the device restarts.'),
              value: mode.startOnBoot,
              onChanged: (value) => setState(() => mode.setStartOnBoot(value)),
            ),
            const SizedBox(height: 8),
            FilledButton(
              key: const Key('background-toggle'),
              onPressed: () => setState(() {
                if (!mode.active) {
                  mode.start();
                } else {
                  mode.togglePause();
                }
              }),
              child: Text(mode.listening ? 'Pause' : 'Resume'),
            ),
            const SizedBox(height: 8),
            OutlinedButton(
              key: const Key('background-stop'),
              onPressed: () => setState(mode.stop),
              child: const Text('Stop'),
            ),
            const SizedBox(height: 8),
            OutlinedButton(
              key: const Key('battery-exemption'),
              onPressed: () async {
                setState(mode.markBatteryPrompt);
                await widget.onBattery?.call();
              },
              child: const Text('Keep Jerry running'),
            ),
          ],
        ),
      ),
    );
  }
}
