import 'package:flutter/material.dart';

/// A circle and a caption. Guide mode draws this and does not tap.
class ScreenGuideFrame extends StatelessWidget {
  const ScreenGuideFrame({
    super.key,
    required this.caption,
    this.dx = 0.5,
    this.dy = 0.45,
  });

  final String caption;
  final double dx;
  final double dy;

  @override
  Widget build(BuildContext context) {
    return IgnorePointer(
      child: LayoutBuilder(
        builder: (context, constraints) {
          final x = constraints.maxWidth * dx.clamp(0.08, 0.92);
          final y = constraints.maxHeight * dy.clamp(0.12, 0.94);
          final captionTop = y + 48 > constraints.maxHeight - 64
              ? (y - 88).clamp(8.0, constraints.maxHeight)
              : y + 44;
          return Stack(
            children: [
              Positioned(
                left: x - 36,
                top: y - 36,
                child: Container(
                  key: const Key('screen-guide-ring'),
                  width: 72,
                  height: 72,
                  decoration: BoxDecoration(
                    shape: BoxShape.circle,
                    border: Border.all(
                      color: const Color(0xFFE2A07A),
                      width: 3,
                    ),
                    color: const Color(0x33E2A07A),
                  ),
                ),
              ),
              Positioned(
                left: 16,
                right: 16,
                top: captionTop,
                child: Text(
                  caption,
                  key: const Key('screen-guide-caption'),
                  textAlign: TextAlign.center,
                  style: const TextStyle(
                    color: Color(0xFFF6F1EA),
                    fontSize: 16,
                    fontWeight: FontWeight.w600,
                    shadows: [Shadow(color: Color(0xCC000000), blurRadius: 8)],
                  ),
                ),
              ),
            ],
          );
        },
      ),
    );
  }
}
