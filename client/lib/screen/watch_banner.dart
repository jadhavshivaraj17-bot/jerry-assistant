import 'package:flutter/material.dart';

/// In-app copy of the accessibility overlay. Stop ends the current watch.
class ScreenWatchBanner extends StatelessWidget {
  const ScreenWatchBanner({
    super.key,
    required this.label,
    required this.onStop,
  });

  final String label;
  final VoidCallback onStop;

  @override
  Widget build(BuildContext context) {
    return Material(
      key: const Key('screen-indicator'),
      color: const Color(0xFF3A2418),
      borderRadius: BorderRadius.circular(14),
      child: Padding(
        padding: const EdgeInsets.fromLTRB(12, 8, 4, 8),
        child: Row(
          children: [
            const Icon(Icons.visibility, color: Color(0xFFE2A07A), size: 20),
            const SizedBox(width: 8),
            Expanded(
              child: Text(
                label,
                style: const TextStyle(
                  color: Color(0xFFF6F1EA),
                  fontWeight: FontWeight.w600,
                ),
              ),
            ),
            TextButton(
              key: const Key('screen-stop'),
              onPressed: onStop,
              child: const Text('Stop'),
            ),
          ],
        ),
      ),
    );
  }
}
