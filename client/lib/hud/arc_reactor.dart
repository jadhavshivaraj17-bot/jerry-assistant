import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../theme.dart';

enum ReactorMood { idle, listening, thinking, speaking }

/// Arc-reactor core. It rotates while Jerry listens, thinks, or speaks.
class ArcReactor extends StatefulWidget {
  const ArcReactor({
    super.key,
    required this.mood,
    required this.onTap,
    this.size = 176,
  });

  final ReactorMood mood;
  final VoidCallback onTap;
  final double size;

  @override
  State<ArcReactor> createState() => _ArcReactorState();
}

class _ArcReactorState extends State<ArcReactor>
    with SingleTickerProviderStateMixin {
  late final AnimationController _spin = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 4200),
  );

  @override
  void initState() {
    super.initState();
    _sync();
  }

  @override
  void didUpdateWidget(ArcReactor oldWidget) {
    super.didUpdateWidget(oldWidget);
    _sync();
  }

  void _sync() {
    final busy = widget.mood != ReactorMood.idle;
    _spin.duration = Duration(milliseconds: widget.mood == ReactorMood.thinking ? 1600 : busy ? 2400 : 5200);
    if (busy) {
      if (!_spin.isAnimating) {
        _spin.repeat();
      }
    } else {
      _spin.stop();
    }
  }

  @override
  void dispose() {
    _spin.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: widget.size,
      height: widget.size,
      child: AnimatedBuilder(
        animation: _spin,
        builder: (context, _) {
          return CustomPaint(
            painter: _ReactorPainter(turn: _spin.value, mood: widget.mood),
            child: SizedBox.expand(
              child: Material(
                color: Colors.transparent,
                shape: const CircleBorder(),
                child: InkWell(
                  key: const Key('home-orb'),
                  customBorder: const CircleBorder(),
                  onTap: widget.onTap,
                ),
              ),
            ),
          );
        },
      ),
    );
  }
}

class _ReactorPainter extends CustomPainter {
  _ReactorPainter({required this.turn, required this.mood});

  final double turn;
  final ReactorMood mood;

  @override
  void paint(Canvas canvas, Size size) {
    final c = Offset(size.width / 2, size.height / 2);
    final r = size.width / 2;
    final busy = mood != ReactorMood.idle;
    final glow = busy ? 0.55 : 0.28;
    final core = Paint()
      ..shader = RadialGradient(
        colors: [
          const Color(0xFFEFFFFF),
          JerryHud.cyan.withValues(alpha: 0.95),
          JerryHud.blue.withValues(alpha: glow),
          const Color(0x00050A10),
        ],
        stops: const [0.0, 0.18, 0.46, 1],
      ).createShader(Rect.fromCircle(center: c, radius: r));
    canvas.drawCircle(c, r * 0.96, core);

    final ring = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.4
      ..color = JerryHud.cyan.withValues(alpha: 0.85);
    canvas.drawCircle(c, r * 0.78, ring);
    canvas.drawCircle(
      c,
      r * 0.58,
      ring..color = JerryHud.blue.withValues(alpha: 0.7),
    );

    _arc(canvas, c, r * 0.9, turn * math.pi * 2, 1.15, JerryHud.cyan, 2.2);
    _arc(canvas, c, r * 0.68, -turn * math.pi * 2, 0.9, JerryHud.blue, 3);
    if (mood == ReactorMood.speaking || mood == ReactorMood.listening) {
      _arc(
        canvas,
        c,
        r * 0.46,
        turn * math.pi * 4,
        0.55,
        const Color(0xFFEFFFFF),
        2,
      );
    }

    final hub = Paint()..color = const Color(0xFF041018);
    canvas.drawCircle(c, r * 0.16, hub);
    canvas.drawCircle(c, r * 0.08, Paint()..color = JerryHud.cyan);
  }

  void _arc(
    Canvas canvas,
    Offset c,
    double radius,
    double start,
    double sweep,
    Color color,
    double width,
  ) {
    final paint = Paint()
      ..style = PaintingStyle.stroke
      ..strokeCap = StrokeCap.round
      ..strokeWidth = width
      ..color = color;
    canvas.drawArc(
      Rect.fromCircle(center: c, radius: radius),
      start,
      sweep,
      false,
      paint,
    );
    canvas.drawArc(
      Rect.fromCircle(center: c, radius: radius),
      start + math.pi,
      sweep * 0.65,
      false,
      paint,
    );
  }

  @override
  bool shouldRepaint(_ReactorPainter oldDelegate) =>
      oldDelegate.turn != turn || oldDelegate.mood != mood;
}

/// Faint scan lines over a HUD surface. They do not take taps.
class HudScan extends StatelessWidget {
  const HudScan({super.key});

  @override
  Widget build(BuildContext context) {
    return const IgnorePointer(
      child: DecoratedBox(
        decoration: BoxDecoration(
          gradient: LinearGradient(
            begin: Alignment.topCenter,
            end: Alignment.bottomCenter,
            colors: [Color(0x103DF0FF), Color(0x0005070C), Color(0x142F7BFF)],
          ),
        ),
        child: CustomPaint(painter: _ScanPainter()),
      ),
    );
  }
}

class _ScanPainter extends CustomPainter {
  const _ScanPainter();

  @override
  void paint(Canvas canvas, Size size) {
    final paint = Paint()..color = JerryHud.cyan.withValues(alpha: 0.045);
    for (var y = 0.0; y < size.height; y += 4) {
      canvas.drawRect(Rect.fromLTWH(0, y, size.width, 1), paint);
    }
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
}
