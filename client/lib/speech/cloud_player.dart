import 'dart:convert';
import 'dart:typed_data';

import 'package:audioplayers/audioplayers.dart';
import 'package:http/http.dart' as http;

import 'tts_catalog.dart';

class CloudSpeaker {
  CloudSpeaker({http.Client? client, AudioPlayer? player}) : _client = client ?? http.Client(), _player = player ?? AudioPlayer();

  final http.Client _client;
  final AudioPlayer _player;

  /// Speaks [text] with a cloud voice. Returns a message when nothing was spoken.
  Future<String?> speak({
    required String engine,
    required String voice,
    required String text,
    required String apiKey,
  }) async {
    final request = buildTtsRequest(engine: engine, voice: voice, text: text, apiKey: apiKey);
    if (request == null) {
      return cloudPreviewRefusal(engine);
    }
    final response = await _client.post(
      Uri.parse(request.url),
      headers: request.headers,
      body: jsonEncode(request.body),
    );
    if (response.statusCode < 200 || response.statusCode >= 300) {
      return 'The voice preview did not play. Check the key in Studio.';
    }
    final audio = audioBytesFromProvider(engine, response.bodyBytes);
    if (audio.isEmpty) {
      return 'The voice preview came back empty. Nothing was spoken.';
    }
    await _player.play(BytesSource(Uint8List.fromList(audio)));
    return null;
  }
}
