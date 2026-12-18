import 'dart:convert';
import 'dart:typed_data';

/// One speakable voice. [male] is true for a masculine voice the owner can preview.
class TtsVoiceOption {
  const TtsVoiceOption({
    required this.engine,
    required this.id,
    required this.label,
    required this.male,
  });

  final String engine;
  final String id;
  final String label;
  final bool male;
}

const kokoroMaleVoice = 'am_adam';
const piperMaleVoice = 'en_US-ryan-medium';

/// On-device male voices. Kokoro and Piper run locally. The device voice is the fallback.
const localTtsVoices = [
  TtsVoiceOption(engine: 'kokoro', id: kokoroMaleVoice, label: 'Adam', male: true),
  TtsVoiceOption(engine: 'piper', id: piperMaleVoice, label: 'Ryan', male: true),
  TtsVoiceOption(engine: 'system', id: 'male', label: 'Device male', male: true),
];

const paidTtsEngines = {'elevenlabs', 'eleven', 'openai', 'openai_tts', 'gemini', 'gemini_tts', 'playht', 'cartesia'};

class TtsRequest {
  const TtsRequest({required this.engine, required this.url, required this.headers, required this.body});

  final String engine;
  final String url;
  final Map<String, String> headers;
  final Map<String, Object?> body;
}

/// Speech is never sent to a paid voice service. Kokoro, Piper, and the device
/// voice are spoken locally, so this returns null instead of an HTTP call.
TtsRequest? buildTtsRequest({
  required String engine,
  required String voice,
  required String text,
  required String apiKey,
}) {
  final named = engine.trim().isEmpty || voice.trim().isEmpty || text.trim().isEmpty || apiKey.trim().isEmpty;
  if (named || paidTtsEngines.contains(engine) || engine == 'kokoro' || engine == 'piper' || engine == 'system') {
    return null;
  }
  return null;
}

String cloudPreviewRefusal(String engine) {
  if (paidTtsEngines.contains(engine)) {
    return 'Paid voices are off. Jerry uses Kokoro, Piper, or the male device voice.';
  }
  return 'This preview uses the male device voice. Kokoro and Piper run on the machine when they are installed.';
}

/// Gemini returns base64 PCM in the JSON body. OpenAI returns audio bytes directly.
List<int> audioBytesFromProvider(String engine, List<int> body) {
  if (engine != 'gemini') {
    return body;
  }
  final decoded = jsonDecode(utf8.decode(body));
  if (decoded is! Map) {
    return const [];
  }
  final candidates = decoded['candidates'];
  if (candidates is! List || candidates.isEmpty || candidates.first is! Map) {
    return const [];
  }
  final content = (candidates.first as Map)['content'];
  if (content is! Map) {
    return const [];
  }
  final parts = content['parts'];
  if (parts is! List) {
    return const [];
  }
  for (final part in parts) {
    if (part is! Map) {
      continue;
    }
    final inline = part['inlineData'] ?? part['inline_data'];
    if (inline is Map && inline['data'] is String) {
      return pcm16ToWav(base64Decode(inline['data'] as String));
    }
  }
  return const [];
}

List<int> pcm16ToWav(List<int> pcm, {int sampleRate = 24000}) {
  final dataSize = pcm.length;
  final out = BytesBuilder();
  out.add(ascii.encode('RIFF'));
  out.add(_le32(36 + dataSize));
  out.add(ascii.encode('WAVE'));
  out.add(ascii.encode('fmt '));
  out.add(_le32(16));
  out.add(_le16(1));
  out.add(_le16(1));
  out.add(_le32(sampleRate));
  out.add(_le32(sampleRate * 2));
  out.add(_le16(2));
  out.add(_le16(16));
  out.add(ascii.encode('data'));
  out.add(_le32(dataSize));
  out.add(pcm);
  return out.toBytes();
}

List<int> _le16(int value) => [value & 0xff, (value >> 8) & 0xff];

List<int> _le32(int value) => [value & 0xff, (value >> 8) & 0xff, (value >> 16) & 0xff, (value >> 24) & 0xff];
