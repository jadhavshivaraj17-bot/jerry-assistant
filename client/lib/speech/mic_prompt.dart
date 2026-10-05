import 'package:flutter/material.dart';

const microphoneExplanation =
    'The microphone is used while you tap Talk, and while this app is open if you turn on the wake phrase. It turns off when you leave. This app does not listen in the background.';

Future<bool> confirmMicrophone(BuildContext context) async {
  final allowed = await showDialog<bool>(
    context: context,
    builder: (context) => AlertDialog(
      title: const Text('Use the microphone?'),
      content: const Text(microphoneExplanation),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Not now')),
        FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Allow microphone')),
      ],
    ),
  );
  return allowed == true;
}
