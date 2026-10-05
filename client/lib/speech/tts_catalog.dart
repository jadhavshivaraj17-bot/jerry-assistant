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

const geminiTtsModel = 'gemini-2.5-flash-preview-tts';
const openAiTtsModel = 'gpt-4o-mini-tts';

/// Natural male defaults. Setup can pre-select the device male voice. Cloud stays unselected until asked.
const geminiMaleVoice = 'Charon';
const openAiMaleVoice = 'onyx';

const geminiTtsVoices = [
  TtsVoiceOption(engine: 'gemini', id: 'Charon', label: 'Charon', male: true),
  TtsVoiceOption(engine: 'gemini', id: 'Fenrir', label: 'Fenrir', male: true),
  TtsVoiceOption(engine: 'gemini', id: 'Orus', label: 'Orus', male: true),
  TtsVoiceOption(engine: 'gemini', id: 'Kore', label: 'Kore', male: false),
];

const openAiTtsVoices = [
  TtsVoiceOption(engine: 'openai', id: 'onyx', label: 'Onyx', male: true),
  TtsVoiceOption(engine: 'openai', id: 'echo', label: 'Echo', male: true),
  TtsVoiceOption(engine: 'openai', id: 'ash', label: 'Ash', male: true),
  TtsVoiceOption(engine: 'openai', id: 'nova', label: 'Nova', male: false),
];

class TtsRequest {
  const TtsRequest({required this.engine, required this.url, required this.headers, required this.body});

  final String engine;
  final String url;
  final Map<String, String> headers;
  final Map<String, Object?> body;
}

/// Null when the key is empty, so a preview never calls a provider without one.
TtsRequest? buildTtsRequest({
  required String engine,
  required String voice,
  required String text,
  required String apiKey,
}) {
  final key = apiKey.trim();
  if (key.isEmpty || text.trim().isEmpty) {
    return null;
  }
  if (engine == 'gemini') {
    return TtsRequest(
      engine: 'gemini',
      url: 'https://generativelanguage.googleapis.com/v1beta/models/$geminiTtsModel:generateContent',
      headers: {'x-goog-api-key': key, 'Content-Type': 'application/json'},
      body: {
        'contents': [
          {
            'parts': [
              {'text': text},
            ],
          },
        ],
        'generationConfig': {
          'responseModalities': ['AUDIO'],
          'speechConfig': {
            'voiceConfig': {
              'prebuiltVoiceConfig': {'voiceName': voice},
            },
          },
        },
      },
    );
  }
  if (engine == 'openai') {
    return TtsRequest(
      engine: 'openai',
      url: 'https://api.openai.com/v1/audio/speech',
      headers: {'Authorization': 'Bearer $key', 'Content-Type': 'application/json'},
      body: {'model': openAiTtsModel, 'voice': voice, 'input': text},
    );
  }
  return null;
}

String cloudPreviewRefusal(String engine) {
  final name = engine == 'gemini' ? 'Gemini' : 'OpenAI';
  return 'Add the $name key in Studio first. Nothing was spoken.';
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
