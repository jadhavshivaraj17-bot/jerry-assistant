import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:audioplayers/audioplayers.dart';

import '../product.dart';
import 'speech_preview.dart';

/// Plays Kokoro audio from the laptop relay. The device voice is only the fallback.
class RelayVoice {
  RelayVoice({
    this.baseUrl = selfHostedRelayUrl,
    HttpClient? http,
    AudioPlayer? player,
  }) : _http = http ?? HttpClient(),
       _player = player;

  final String baseUrl;
  final HttpClient _http;
  final AudioPlayer? _player;
  var playing = false;
  var stopped = false;
  String? lastError;

  Future<Uint8List?> preview({required String engine, required String voice, required String text}) async {
    final body = await _post('/api/assistant/voice/preview', {'engine': engine, 'voice': voice, 'text': text});
    return _audio(body);
  }

  Future<Map<String, dynamic>> listen(Uint8List wav) async {
    final body = await _post('/api/assistant/voice/listen', {'wav_base64': base64Encode(wav)});
    return body ?? {'provider': 'device', 'text': ''};
  }

  Future<Map<String, dynamic>> captureNotes() async {
    final body = await _post('/api/assistant/notes/capture', {});
    return body ?? {'ok': false, 'method': 'wasapi_loopback', 'reason': 'relay unreachable'};
  }

  Future<Map<String, dynamic>> cascade(Uint8List wav, {required bool privateMode}) async {
    final body = await _post('/api/assistant/voice/cascade', {
      'wav_base64': base64Encode(wav),
      'private': privateMode,
    });
    return body ?? {'stt': 'device', 'tts': 'system'};
  }

  /// True when Kokoro audio played. False means the caller should use the device voice.
  Future<bool> speak(String text, {String voice = 'am_michael'}) async {
    stopped = false;
    try {
      final bytes = await preview(engine: 'kokoro', voice: voice, text: text);
      if (bytes == null || stopped) {
        return false;
      }
      await play(bytes);
      return !stopped;
    } catch (error) {
      lastError = '$error';
      return false;
    }
  }

  Future<void> play(Uint8List bytes) async {
    final player = _player;
    if (player == null) {
      playing = true;
      return;
    }
    playing = true;
    await player.play(BytesSource(bytes));
  }

  Future<void> stop() async {
    stopped = true;
    playing = false;
    await _player?.stop();
  }

  Future<Map<String, dynamic>?> _post(String path, Map<String, dynamic> json) async {
    final uri = Uri.parse(baseUrl).replace(path: path);
    final request = await _http.postUrl(uri).timeout(const Duration(seconds: 8));
    request.headers.contentType = ContentType.json;
    request.add(utf8.encode(jsonEncode(json)));
    final response = await request.close().timeout(const Duration(seconds: 20));
    final text = await response.transform(utf8.decoder).join();
    if (response.statusCode < 200 || response.statusCode >= 300) {
      return null;
    }
    final decoded = jsonDecode(text);
    return decoded is Map<String, dynamic> ? decoded : null;
  }

  Uint8List? _audio(Map<String, dynamic>? body) {
    final raw = body?['audio'];
    if (raw is! String || raw.isEmpty) {
      return null;
    }
    return base64Decode(raw);
  }
}

class RelayFirstSpeech implements SpeechPreview {
  RelayFirstSpeech({required this.relay, required this.device});

  final RelayVoice relay;
  final SpeechPreview device;

  @override
  Future<void> useLabel(String voiceId) => device.useLabel(voiceId);

  @override
  Future<void> speak(String text, {double speed = 1.0, double pitch = 1.0}) async {
    if (await relay.speak(text)) {
      return;
    }
    await device.speak(text, speed: speed, pitch: pitch);
  }

  @override
  Future<void> stop() async {
    await relay.stop();
    await device.stop();
  }
}

class RelayHost {
  Process? process;

  Future<bool> start({String? directory}) async {
    if (!Platform.isWindows) {
      return false;
    }
    final folder = directory ?? File(Platform.resolvedExecutable).parent.path;
    final script = File('$folder${Platform.pathSeparator}start-relay.ps1');
    if (!script.existsSync()) {
      return false;
    }
    process = await Process.start('powershell', ['-NoProfile', '-File', script.path], workingDirectory: folder);
    return true;
  }

  Future<void> stop() async {
    process?.kill();
    process = null;
  }
}
