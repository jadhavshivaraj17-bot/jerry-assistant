import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:audioplayers/audioplayers.dart';

import '../product.dart';
import 'live_session.dart';
import 'mic_recorder.dart';
import 'speech_preview.dart';

/// Plays bytes the relay returned. Tests pass their own sink.
abstract class VoiceSink {
  Future<void> play(Uint8List bytes);
  Future<void> stop();
}

class AudioPlayersSink implements VoiceSink {
  AudioPlayersSink([AudioPlayer? player]) : _player = player ?? AudioPlayer();

  final AudioPlayer _player;

  @override
  Future<void> play(Uint8List bytes) => _player.play(BytesSource(bytes));

  @override
  Future<void> stop() => _player.stop();
}

/// A live socket. The app uses a WebSocket; tests can pass this instead.
class LiveLink {
  LiveLink({required this.incoming, required this.send, this.close});

  final Stream<String> incoming;
  final void Function(String text) send;
  final Future<void> Function()? close;
}

/// Plays Kokoro and Gemini Live audio from the laptop relay. The device voice is only the fallback.
String bundledPairToken() {
  try {
    final file = File('${File(Platform.resolvedExecutable).parent.path}${Platform.pathSeparator}pair.token');
    if (file.existsSync()) {
      return file.readAsStringSync().trim();
    }
  } catch (_) {}
  return '';
}

class RelayVoice {
  RelayVoice({
    this.baseUrl = selfHostedRelayUrl,
    HttpClient? http,
    AudioPlayer? player,
    VoiceSink? sink,
    this.link,
    this.pairToken = '',
  }) : _http = http,
       _sink = sink ?? (player == null ? null : AudioPlayersSink(player));

  String baseUrl;
  final HttpClient? _http;
  final VoiceSink? _sink;
  final LiveLink? link;
  String pairToken;
  var privateMode = false;
  HttpClient? _opened;

  HttpClient get _client => _http ?? (_opened ??= HttpClient());
  var playing = false;
  var stopped = false;
  String? lastError;
  final session = LiveVoiceSession();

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

  Future<Map<String, dynamic>> startNotes() async {
    final body = await _post('/api/assistant/notes/start', {});
    return body ?? {'ok': false, 'running': false, 'method': 'wasapi_loopback', 'reason': 'relay unreachable'};
  }

  Future<Map<String, dynamic>> stopNotes() async {
    final body = await _post('/api/assistant/notes/stop', {});
    return body ?? {'ok': false, 'saved': false, 'summary': '', 'reason': 'relay unreachable'};
  }

  Future<Map<String, dynamic>> cascade(Uint8List wav, {required bool privateMode}) async {
    final body = await _post('/api/assistant/voice/cascade', {
      'wav_base64': base64Encode(wav),
      'private': privateMode,
      'platform': Platform.isAndroid ? 'android' : '',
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
    stopped = false;
    playing = true;
    final sink = _sink;
    if (sink == null) {
      return;
    }
    await sink.play(bytes);
  }

  Future<void> stop() async {
    stopped = true;
    playing = false;
    session.bargeIn();
    await _sink?.stop();
  }

  /// True when the relay has a Gemini key. The key itself is never returned.
  Future<bool> liveReady() async {
    if (link != null) {
      return true;
    }
    final body = await _get('/api/assistant/voice');
    return body?['live_ready'] == true;
  }

  /// After the device recognizer hears the wake phrase, the command microphone streams here.
  /// A Gemini key uses the live socket. Otherwise the same frames go to the cascade.
  Future<VoiceTurn> hear(MicRecorder mic) async {
    if (!await mic.ensurePermission()) {
      lastError = 'microphone permission was not granted';
      return const VoiceTurn();
    }
    try {
      final frames = await mic.start();
      if (await liveReady()) {
        final events = await streamMic(frames);
        final transcript = events.map((event) => '${event['text'] ?? ''}').where((text) => text.trim().isNotEmpty).join(' ').trim();
        return VoiceTurn(transcript: transcript, reply: transcript, played: playing);
      }
      final wav = await _wavFrom(frames);
      final body = await cascade(wav, privateMode: privateMode);
      final audio = body['audio'];
      var played = false;
      if (audio is String && audio.isNotEmpty) {
        await play(base64Decode(audio));
        played = true;
      }
      var reply = '${body['reply'] ?? body['text'] ?? ''}'.trim();
      if (privateMode && reply.isEmpty && Platform.isAndroid) {
        reply = 'Private mode needs the laptop.';
      }
      return VoiceTurn(transcript: '${body['text'] ?? ''}'.trim(), reply: reply, played: played);
    } catch (error) {
      lastError = '$error';
      return const VoiceTurn();
    } finally {
      await mic.stop();
    }
  }

  Future<bool> pushKeys({String gemini = '', String groq = '', String openrouter = ''}) async {
    final body = await _post('/api/assistant/keys', {'gemini': gemini, 'groq': groq, 'openrouter': openrouter});
    return body?['ok'] == true;
  }

  Future<bool> saveNotes({required String project, required String summary}) async {
    final body = await _post('/api/assistant/notes', {'project': project, 'summary': summary});
    return body?['saved'] == true;
  }

  Future<List<Map<String, dynamic>>> listJobs() async {
    final body = await _get('/api/assistant/jobs');
    final rows = body?['jobs'];
    if (rows is! List) {
      return const [];
    }
    return [for (final row in rows) if (row is Map) Map<String, dynamic>.from(row)];
  }

  Future<Map<String, dynamic>?> importJobPack(String path) {
    return _post('/api/assistant/jobs/import', {'path': path}, acceptClientError: true);
  }

  Future<Map<String, dynamic>?> updateJob(String name, List<String> files, {bool preview = false, bool confirmed = false}) {
    return _post('/api/assistant/jobs/update', {
      'name': name,
      'files': files,
      'confirmed': confirmed,
      'preview': preview,
      'private': privateMode,
    });
  }

  Future<Map<String, dynamic>?> prepareDrafts(List<Map<String, dynamic>> messages, {required String owner, required String provider, required bool scheduled}) {
    return _post('/api/assistant/drafts/prepare', {
      'owner': owner,
      'provider': provider,
      'scheduled': scheduled,
      'messages': messages,
    });
  }

  Future<void> openReport(String path) async {
    if (Platform.isWindows) {
      await Process.start('cmd', ['/c', 'start', '', path], mode: ProcessStartMode.detached);
    } else if (Platform.isMacOS) {
      await Process.start('open', [path], mode: ProcessStartMode.detached);
    } else if (Platform.isLinux) {
      await Process.start('xdg-open', [path], mode: ProcessStartMode.detached);
    }
  }

  /// Stream microphone frames to the relay live socket and play whatever audio comes back.
  Future<List<Map<String, dynamic>>> streamMic(Stream<Uint8List> frames) async {
    final local = link;
    if (local != null) {
      return _exchange(frames, local.incoming, local.send, local.close ?? () async {});
    }
    final uri = Uri.parse(baseUrl);
    final socket = await WebSocket.connect(
      uri.replace(scheme: uri.scheme == 'https' ? 'wss' : 'ws', path: '/api/assistant/voice/live').toString(),
      headers: pairToken.isEmpty ? null : {'X-Jerry-Pair': pairToken},
    );
    return _exchange(frames, socket, (text) => socket.add(text), socket.close);
  }

  Future<List<Map<String, dynamic>>> _exchange(
    Stream<Uint8List> frames,
    Stream<dynamic> incomingStream,
    void Function(String text) send,
    Future<void> Function() close,
  ) async {
    final incoming = StreamIterator<dynamic>(incomingStream);
    final events = <Map<String, dynamic>>[];
    session.startListening();
    var spoke = false;
    var silentMs = 0;
    try {
      await for (final frame in frames) {
        final voiced = speechEnergy(frame);
        if (voiced) {
          spoke = true;
          silentMs = 0;
          if (playing) {
            await stop();
            send(jsonEncode({'barge': true}));
            final barge = await _next(incoming);
            if (barge != null) {
              events.add(barge);
            }
          }
        } else if (spoke) {
          silentMs += pcmDurationMs(frame);
          if (silentMs >= 400) {
            send(jsonEncode({'end': true}));
            final ended = await _next(incoming);
            if (ended != null) {
              events.add(ended);
              final audio = ended['audio'];
              if (audio is String && audio.isNotEmpty) {
                await play(base64Decode(audio));
              }
              final heard = '${ended['text'] ?? ''}'.trim();
              if (heard.isNotEmpty) {
                session.hearFinal(heard);
              }
            }
            break;
          }
        }
        if (!voiced && playing) {
          continue;
        }
        stopped = false;
        send(jsonEncode({'pcm': base64Encode(frame)}));
        final event = await _next(incoming);
        if (event == null) {
          break;
        }
        events.add(event);
        if (event['stop_playback'] == true) {
          await stop();
          stopped = false;
        }
        final audio = event['audio'];
        if (audio is String && audio.isNotEmpty) {
          await play(base64Decode(audio));
          session.beginSpeech('${event['text'] ?? ''}');
        }
        final heard = '${event['text'] ?? ''}'.trim();
        if (heard.isNotEmpty) {
          session.hearFinal(heard);
        }
      }
    } catch (error) {
      lastError = '$error';
    } finally {
      unawaited(incoming.cancel().catchError((Object _) {}));
      try {
        await close();
      } catch (_) {}
    }
    return events;
  }

  Future<Uint8List> _wavFrom(Stream<Uint8List> frames) async {
    final pcm = BytesBuilder(copy: false);
    var spoke = false;
    var silentMs = 0;
    await for (final frame in frames) {
      if (speechEnergy(frame)) {
        spoke = true;
        silentMs = 0;
        if (playing) {
          await stop();
        }
      } else if (spoke) {
        silentMs += pcmDurationMs(frame);
        if (silentMs >= 400) {
          break;
        }
      }
      pcm.add(frame);
      if (pcm.length >= 16000 * 2 * 12) {
        break;
      }
    }
    return pcmToWav(pcm.takeBytes());
  }

  Future<Map<String, dynamic>?> _get(String path) async {
    try {
      final uri = Uri.parse(baseUrl).replace(path: path);
      final request = await _client.getUrl(uri).timeout(const Duration(seconds: 8));
      if (pairToken.isNotEmpty) {
        request.headers.set('X-Jerry-Pair', pairToken);
      }
      final response = await request.close().timeout(const Duration(seconds: 8));
      final text = await response.transform(utf8.decoder).join();
      if (response.statusCode < 200 || response.statusCode >= 300) {
        lastError = 'HTTP ${response.statusCode}';
        return null;
      }
      final decoded = jsonDecode(text);
      return decoded is Map<String, dynamic> ? decoded : null;
    } catch (error) {
      lastError = '$error';
      return null;
    }
  }

  Future<Map<String, dynamic>?> _next(StreamIterator<dynamic> incoming) async {
    final arrived = await incoming.moveNext().timeout(const Duration(seconds: 8), onTimeout: () => false);
    if (!arrived) {
      return null;
    }
    final current = incoming.current;
    if (current is! String) {
      return null;
    }
    final decoded = jsonDecode(current);
    return decoded is Map<String, dynamic> ? decoded : null;
  }

  Future<Map<String, dynamic>?> _post(String path, Map<String, dynamic> json, {bool acceptClientError = false}) async {
    try {
      final uri = Uri.parse(baseUrl).replace(path: path);
      final request = await _client.postUrl(uri).timeout(const Duration(seconds: 8));
      request.headers.contentType = ContentType.json;
      if (pairToken.isNotEmpty) {
        request.headers.set('X-Jerry-Pair', pairToken);
      }
      request.add(utf8.encode(jsonEncode(json)));
      final response = await request.close().timeout(const Duration(seconds: 20));
      final text = await response.transform(utf8.decoder).join();
      if (response.statusCode < 200 || response.statusCode >= 300) {
        lastError = 'HTTP ${response.statusCode}';
        if (acceptClientError && response.statusCode == 400 && text.isNotEmpty) {
          final decoded = jsonDecode(text);
          return decoded is Map<String, dynamic> ? decoded : null;
        }
        return null;
      }
      final decoded = jsonDecode(text);
      return decoded is Map<String, dynamic> ? decoded : null;
    } catch (error) {
      lastError = '$error';
      return null;
    }
  }

  Uint8List? _audio(Map<String, dynamic>? body) {
    final raw = body?['audio'];
    if (raw is! String || raw.isEmpty) {
      return null;
    }
    return base64Decode(raw);
  }
}

class VoiceTurn {
  const VoiceTurn({this.transcript = '', this.reply = '', this.played = false});

  final String transcript;
  final String reply;
  final bool played;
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
  static RelayHost? active;

  Process? process;
  String? folder;

  Future<bool> start({String? directory}) async {
    if (!Platform.isWindows) {
      return false;
    }
    folder = directory ?? File(Platform.resolvedExecutable).parent.path;
    final script = File('$folder${Platform.pathSeparator}start-relay.ps1');
    if (!script.existsSync()) {
      return false;
    }
    process = await Process.start('powershell', ['-NoProfile', '-File', script.path], workingDirectory: folder);
    active = this;
    return true;
  }

  Future<void> stop() async {
    final root = folder;
    if (root != null) {
      final pidFile = File('$root${Platform.pathSeparator}relay.pid');
      if (pidFile.existsSync()) {
        final pid = int.tryParse(pidFile.readAsStringSync().trim());
        if (pid != null) {
          Process.killPid(pid);
        }
        pidFile.deleteSync();
      }
    }
    process?.kill();
    process = null;
    if (identical(active, this)) {
      active = null;
    }
  }

  static Future<void> stopActive() async {
    await active?.stop();
  }
}
