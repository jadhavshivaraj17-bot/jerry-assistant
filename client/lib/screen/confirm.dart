import 'package:flutter/material.dart';

/// Shown before a send, call, purchase, delete, install, or settings change.
class ScreenConfirmDialog extends StatelessWidget {
  const ScreenConfirmDialog({super.key, required this.message});

  final String message;

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      key: const Key('screen-confirm'),
      title: const Text('Confirm'),
      content: Text(message),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context, false),
          child: const Text('Not now'),
        ),
        FilledButton(
          onPressed: () => Navigator.pop(context, true),
          child: const Text('Confirm'),
        ),
      ],
    );
  }
}
