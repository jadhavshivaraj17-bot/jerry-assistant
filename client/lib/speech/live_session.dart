/// Continuous voice. Speech stays on the device. Listening can use a free
/// cloud tier, then a local model, then the device recognizer.
enum LivePhase { idle, listening, thinking, speaking }

class VoicePlan {
  const VoicePlan({
    required this.stt,
    required this.tts,
    required this.voice,
    required this.sttChain,
    required this.ttsChain,
    this.refusedPaid,
  });

  final String stt;
  final String tts;
  final String voice;
  final List<String> sttChain;
  final List<String> ttsChain;
  final String? refusedPaid;

  bool get paid => false;
}

const _paidTts = {'elevenlabs', 'eleven', 'openai', 'openai_tts', 'gemini', 'gemini_tts', 'playht', 'cartesia'};
const _maleVoices = {
  'kokoro': 'am_michael',
  'edge': 'en-GB-RyanNeural',
  'chatterbox': 'default',
  'piper': 'en_US-ryan-medium',
  'system': 'male',
};
const freeTtsChain = ['kokoro', 'system'];

/// [gemini] and [groq] are booleans. The key itself never enters this function.
VoicePlan resolveVoicePlan({
  String tts = 'kokoro',
  String stt = 'auto',
  bool gemini = false,
  bool groq = false,
  bool whisperCpp = false,
  bool fasterWhisper = false,
  bool vosk = false,
  bool edge = false,
  bool chatterbox = false,
  bool piperBinary = false,
}) {
  var speech = tts.trim().toLowerCase();
  String? refused;
  if (_paidTts.contains(speech)) {
    refused = speech;
    speech = 'system';
  }
  final allowed = {
    'kokoro',
    'system',
    if (edge) 'edge',
    if (chatterbox) 'chatterbox',
    if (piperBinary) 'piper',
  };
  if (!allowed.contains(speech)) {
    speech = 'kokoro';
  }
  final sttReady = <String>[
    if (gemini) 'gemini_live',
    if (groq) 'groq_whisper',
    if (whisperCpp) 'whisper_cpp',
    if (fasterWhisper) 'faster_whisper',
    if (vosk) 'vosk',
    'device',
  ];
  final asked = stt.trim().toLowerCase();
  final chosen = asked == 'auto' || !sttReady.contains(asked) ? sttReady.first : asked;
  return VoicePlan(
    stt: chosen,
    tts: speech,
    voice: _maleVoices[speech]!,
    sttChain: sttReady,
    ttsChain: [
      'kokoro',
      if (edge) 'edge',
      if (chatterbox) 'chatterbox',
      if (piperBinary) 'piper',
      'system',
    ],
    refusedPaid: refused,
  );
}

class VoiceChunk {
  const VoiceChunk.partial(this.text) : kind = 'partial';
  const VoiceChunk.finalText(this.text) : kind = 'final';
  const VoiceChunk.audio() : kind = 'audio', text = '';

  final String kind;
  final String text;
}

/// Two-way session. A partial from the user while Jerry is speaking cancels speech.
class LiveVoiceSession {
  LivePhase phase = LivePhase.idle;
  String heard = '';
  String spoken = '';
  var interrupted = false;
  var ttsCancelled = false;
  final played = <String>[];

  void startListening() {
    phase = LivePhase.listening;
    ttsCancelled = false;
  }

  void feed(VoiceChunk chunk) {
    if (chunk.kind == 'partial') {
      hearPartial(chunk.text);
    } else if (chunk.kind == 'final') {
      hearFinal(chunk.text);
    } else if (chunk.kind == 'audio' && phase == LivePhase.speaking) {
      played.add(spoken);
    }
  }

  void hearPartial(String text) {
    if (phase == LivePhase.speaking && text.trim().isNotEmpty) {
      bargeIn();
    }
    heard = text;
  }

  void hearFinal(String text) {
    heard = text.trim();
    if (heard.isEmpty) {
      phase = LivePhase.listening;
      return;
    }
    phase = LivePhase.thinking;
  }

  void beginSpeech(String text) {
    spoken = text;
    phase = LivePhase.speaking;
    ttsCancelled = false;
  }

  void bargeIn() {
    interrupted = true;
    ttsCancelled = true;
    phase = LivePhase.listening;
  }

  void finishSpeech() {
    if (phase == LivePhase.speaking) {
      phase = LivePhase.listening;
    }
  }
}
