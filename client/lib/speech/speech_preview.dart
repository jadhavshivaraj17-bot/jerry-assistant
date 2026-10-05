import 'package:flutter_tts/flutter_tts.dart';

/// A spoken preview. Tests pass [MemorySpeech] so nothing calls the platform.
abstract class SpeechPreview {
  Future<void> speak(String text, {double speed = 1.0, double pitch = 1.0});

  Future<void> stop();
}

class SpokenLine {
  const SpokenLine(this.text, this.speed, this.pitch);

  final String text;
  final double speed;
  final double pitch;
}

class MemorySpeech implements SpeechPreview {
  final List<SpokenLine> lines = [];

  @override
  Future<void> speak(String text, {double speed = 1.0, double pitch = 1.0}) async {
    lines.add(SpokenLine(text, speed, pitch));
  }

  @override
  Future<void> stop() async {}
}

/// Uses the device speech engine when one is installed. Speed 1.0 maps to a
/// mid speaking rate. The sentence is still shown if speaking fails.
class PlatformSpeech implements SpeechPreview {
  FlutterTts? _engine;

  FlutterTts get _tts => _engine ??= FlutterTts();

  @override
  Future<void> speak(String text, {double speed = 1.0, double pitch = 1.0}) async {
    final rate = (0.5 + (speed - 1.0) * 0.75).clamp(0.35, 0.65);
    await _tts.setSpeechRate(rate);
    await _tts.setPitch(pitch.clamp(0.5, 2.0));
    await _tts.speak(text);
  }

  @override
  Future<void> stop() async {
    if (_engine != null) {
      await _engine!.stop();
    }
  }
}
