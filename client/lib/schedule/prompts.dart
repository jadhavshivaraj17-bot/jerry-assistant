import 'package:flutter/material.dart';

class AlwaysListeningSwitch extends StatelessWidget {
  const AlwaysListeningSwitch({
    super.key,
    required this.enabled,
    required this.wakeEnabled,
    required this.supported,
    required this.onChanged,
  });

  final bool enabled;
  final bool wakeEnabled;
  final bool supported;
  final ValueChanged<bool> onChanged;

  @override
  Widget build(BuildContext context) {
    return SwitchListTile(
      key: const Key('always-listening'),
      contentPadding: EdgeInsets.zero,
      title: const Text('Always listening'),
      subtitle: Text(
        supported
            ? alwaysListeningExplanation
            : 'Always listening is an Android option. It uses a notification and more battery, and it stays off here. This device listens only while JERRY is open.',
      ),
      value: enabled && supported,
      onChanged: supported
          ? (value) async {
              if (value && !wakeEnabled) {
                ScaffoldMessenger.of(context).showSnackBar(
                  const SnackBar(content: Text('Turn on the wake phrase first. Always listening stays off.')),
                );
                return;
              }
              if (value) {
                final allowed = await confirmAlwaysListening(context);
                if (!allowed) {
                  return;
                }
              }
              onChanged(value);
            }
          : null,
    );
  }
}

const calendarExplanation =
    'JERRY can read upcoming events on this device and add ones you ask for. Nothing is read until you allow it. You can keep using the account calendar either way.';

const alwaysListeningExplanation =
    'On Android, JERRY stays in the foreground of the system with a notification that does not go away. The microphone stays open so the wake phrase can work with the screen off or locked, where Android allows it, and the answer is spoken. A post, a purchase, a call, or any other confirmation still waits until the phone is unlocked. When this is on, listening starts again after a restart. That uses more battery, and it is obvious that JERRY is listening. It is off until you turn it on.';

Future<bool> confirmCalendar(BuildContext context) async {
  final allowed = await showDialog<bool>(
    context: context,
    builder: (context) => AlertDialog(
      title: const Text('Use this device calendar?'),
      content: const Text(calendarExplanation),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Not now')),
        FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Allow calendar')),
      ],
    ),
  );
  return allowed == true;
}

Future<bool> confirmAlwaysListening(BuildContext context) async {
  final allowed = await showDialog<bool>(
    context: context,
    builder: (context) => AlertDialog(
      title: const Text('Listen in the background?'),
      content: const Text(alwaysListeningExplanation),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Not now')),
        FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Turn on')),
      ],
    ),
  );
  return allowed == true;
}
