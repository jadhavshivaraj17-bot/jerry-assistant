import 'dart:convert';

import 'package:http/http.dart' as http;

import 'protocol.dart';

/// One Gemini vision call. The PNG bytes are not written anywhere.
/// The caller should drop the list after this returns.
Future<String?> describeScreenFrame({
  required List<int> pngBytes,
  required String apiKey,
  http.Client? client,
  String model = screenVisionModel,
}) async {
  if (pngBytes.isEmpty || apiKey.trim().isEmpty) {
    return null;
  }
  final body = geminiVisionBody(pngBytes: pngBytes, model: model);
  final encoded = jsonEncode({'contents': body['contents']});
  final transport = client ?? http.Client();
  final close = client == null;
  try {
    final response = await transport.post(
      Uri.parse(
        'https://generativelanguage.googleapis.com/v1beta/models/$model:generateContent?key=${Uri.encodeQueryComponent(apiKey)}',
      ),
      headers: {'content-type': 'application/json'},
      body: encoded,
    );
    if (response.statusCode < 200 || response.statusCode >= 300) {
      return null;
    }
    final decoded = jsonDecode(response.body);
    if (decoded is! Map) {
      return null;
    }
    final candidates = decoded['candidates'];
    if (candidates is! List || candidates.isEmpty || candidates.first is! Map) {
      return null;
    }
    final content = (candidates.first as Map)['content'];
    if (content is! Map) {
      return null;
    }
    final parts = content['parts'];
    if (parts is! List) {
      return null;
    }
    final lines = [
      for (final part in parts)
        if (part is Map && part['text'] is String)
          (part['text'] as String).trim(),
    ].where((line) => line.isNotEmpty);
    if (lines.isEmpty) {
      return null;
    }
    return lines.join(' ');
  } catch (_) {
    return null;
  } finally {
    if (close) {
      transport.close();
    }
  }
}
