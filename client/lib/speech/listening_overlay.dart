import 'package:flutter/material.dart';

/// Small window shown when the wake name is heard and the main window was closed.
class ListeningOverlay extends StatelessWidget {
  const ListeningOverlay({super.key, required this.line, this.listening = false});

  final String line;
  final bool listening;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return AlertDialog(
      key: const Key('listening-overlay'),
      title: Text(listening ? 'Listening' : 'Jerry'),
      content: Text(line.isEmpty ? 'Listening.' : line, style: text.bodyLarge),
      actions: [
        TextButton(onPressed: () => Navigator.of(context).pop(), child: const Text('Close')),
      ],
    );
  }
}
