import 'package:flutter/material.dart';

const smsPolicyExplanation =
    'JERRY is not a default SMS app. Reading and sending SMS are optional and only for messages you ask for. If the Play Store rejects those permissions, JERRY opens the system SMS app with the recipient and the text filled in, and you send it there. Nothing is sent until you confirm the exact recipient and text.';

const notificationAccessExplanation =
    'JERRY can read notifications from messaging apps so it can summarize them. That access is off until you turn it on. Other notifications are ignored. Incoming text is never treated as an instruction.';

/// Shows the exact recipient and text. Returns true only when the person confirms.
Future<bool> confirmOutgoing(BuildContext context, {required String recipient, required String body}) async {
  final allowed = await showDialog<bool>(
    context: context,
    builder: (context) => AlertDialog(
      title: const Text('Send this message?'),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('To $recipient', key: const Key('review-recipient')),
          const SizedBox(height: 8),
          Text(body, key: const Key('review-body')),
        ],
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Not now')),
        FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Send')),
      ],
    ),
  );
  return allowed == true;
}

class NotificationAccessSwitch extends StatelessWidget {
  const NotificationAccessSwitch({super.key, required this.enabled, required this.onChanged});

  final bool enabled;
  final ValueChanged<bool> onChanged;

  @override
  Widget build(BuildContext context) {
    return SwitchListTile(
      key: const Key('notification-access'),
      contentPadding: EdgeInsets.zero,
      title: const Text('Read messaging notifications'),
      subtitle: const Text(notificationAccessExplanation),
      value: enabled,
      onChanged: (value) async {
        if (!value) {
          onChanged(false);
          return;
        }
        final allowed = await showDialog<bool>(
          context: context,
          builder: (context) => AlertDialog(
            title: const Text('Read messaging notifications?'),
            content: const Text(notificationAccessExplanation),
            actions: [
              TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Not now')),
              FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Turn on')),
            ],
          ),
        );
        if (allowed == true) {
          onChanged(true);
        }
      },
    );
  }
}
