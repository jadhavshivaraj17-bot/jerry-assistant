import 'package:speech_to_text/speech_to_text.dart';

import 'speech_engine.dart';

/// Platform speech recognition. Unavailable when this device has no recognizer.
class PlatformSpeechToText implements SpeechToTextEngine {
  SpeechToText? _engine;
  var _ready = false;

  SpeechToText get _speech => _engine ??= SpeechToText();

  @override
  bool get available => _ready || _engine == null;

  @override
  Future<MicPermission> requestPermission() async {
    try {
      _ready = await _speech.initialize(
        onError: (_) {},
        onStatus: (_) {},
      );
    } catch (_) {
      _ready = false;
    }
    if (!_ready) {
      return _speech.isAvailable ? MicPermission.denied : MicPermission.unavailable;
    }
    return MicPermission.granted;
  }

  @override
  Future<String?> listenOnce() async {
    if (!_ready) {
      final permission = await requestPermission();
      if (permission != MicPermission.granted) {
        return null;
      }
    }
    final words = <String>[];
    try {
      await _speech.listen(
        onResult: (result) {
          if (result.recognizedWords.isNotEmpty) {
            words
              ..clear()
              ..add(result.recognizedWords);
          }
        },
        listenOptions: SpeechListenOptions(
          listenMode: ListenMode.confirmation,
          partialResults: true,
          onDevice: false,
          listenFor: const Duration(seconds: 8),
          pauseFor: const Duration(seconds: 2),
        ),
      );
      await Future<void>.delayed(const Duration(seconds: 8));
      await _speech.stop();
    } catch (_) {
      return null;
    }
    final text = words.join(' ').trim();
    return text.isEmpty ? null : text;
  }

  @override
  Future<void> stop() async {
    try {
      await _engine?.stop();
    } catch (_) {}
  }
}
