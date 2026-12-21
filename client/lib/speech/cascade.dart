import '../screen/protocol.dart';
import 'live_session.dart';

/// Gemini Live free-tier counters. Full duplex is the smaller bucket.
class VoiceQuota {
  VoiceQuota({this.geminiLive = 20, this.geminiDuplex = 5, this.groqSeconds = 7200});

  int geminiLive;
  int geminiDuplex;
  int groqSeconds;
  String active = 'kokoro';

  bool takeGemini({bool duplex = false}) {
    if (duplex) {
      if (geminiDuplex <= 0) {
        return false;
      }
      geminiDuplex -= 1;
      geminiLive = geminiLive > 0 ? geminiLive - 1 : 0;
      return true;
    }
    if (geminiLive <= 0) {
      return false;
    }
    geminiLive -= 1;
    return true;
  }

  String get label => 'Gemini Live $geminiLive left, duplex $geminiDuplex left, Groq audio ${groqSeconds ~/ 60} min left. Speaking with $active.';
}

class SpeechRoute {
  const SpeechRoute({
    required this.stt,
    required this.textModel,
    required this.tts,
    required this.voice,
    required this.notice,
    required this.quota,
  });

  final String stt;
  final String textModel;
  final String tts;
  final String voice;
  final String notice;
  final String quota;
}

/// Private mode keeps email and meeting text off Gemini, which may be reviewed.
class PrivateMode {
  var email = true;
  var notes = true;

  bool covers(String kind) => kind == 'email' ? email : kind == 'notes' ? notes : false;

  String notice(String kind) {
    if (covers(kind)) {
      return 'Private mode is on. This $kind stays on the laptop or a no-log free model. Gemini does not see it.';
    }
    return 'Private mode is off for this $kind. Gemini free tier may be reviewed by people.';
  }
}

SpeechRoute routeSpeech({
  required VoiceQuota quota,
  required bool privateMode,
  bool localWhisper = true,
  bool groq = false,
  bool openRouter = true,
  bool duplex = false,
}) {
  String stt;
  if (!privateMode && quota.takeGemini(duplex: duplex)) {
    stt = duplex ? 'gemini_live_duplex' : 'gemini_live';
  } else if (localWhisper) {
    stt = 'faster_whisper';
  } else if (groq && quota.groqSeconds > 0) {
    stt = 'groq_whisper';
  } else {
    stt = 'device';
  }
  final textModel = privateMode ? (openRouter ? 'openrouter_free_nolog' : 'local') : 'gemini_flash';
  const tts = 'kokoro';
  const voice = 'am_michael';
  quota.active = tts;
  final privacy = privateMode ? 'Private mode is on.' : 'A cloud model may see this turn.';
  return SpeechRoute(
    stt: stt,
    textModel: textModel,
    tts: tts,
    voice: voice,
    notice: '$privacy ${quota.label}',
    quota: quota.label,
  );
}

/// Commands the app can do without calling a model.
String? instantCommand(String text) {
  final lower = text.toLowerCase().trim();
  if (isScreenStop(lower) || lower == 'escape escape') {
    return 'stop';
  }
  if (RegExp(r'^(?:please )?(next slide|previous slide|zoom in|zoom out|scroll up|scroll down)$').hasMatch(lower)) {
    return 'page';
  }
  if (lower.contains('extend') || lower.contains('duplicate') || lower.contains('second screen only') || lower.contains('disconnect') || lower.contains('cast')) {
    return 'display';
  }
  if (lower.contains('inbox') || lower.contains('email')) {
    return 'email';
  }
  if (lower.contains('note') || lower.contains('presentation on')) {
    return 'notes';
  }
  if (lower.contains('flight') || lower.contains('hotel') || lower.contains('trip')) {
    return 'travel';
  }
  if (RegExp(r"^(what time is it|what's the time|what is the date|what's the date|what day is it)$").hasMatch(lower)) {
    return 'clock';
  }
  if (RegExp(r'^(open youtube|open linkedin|search for .+)$').hasMatch(lower)) {
    return 'browse';
  }
  if (lower.contains('tracker') || lower.contains('find the file') || lower.contains('pull the')) {
    return 'files';
  }
  return null;
}

class KillSwitch {
  var _escapes = 0;

  bool press(String key) {
    final name = key.toLowerCase().trim();
    if (name == 'escape' || name == 'esc') {
      _escapes += 1;
      if (_escapes >= 2) {
        _escapes = 0;
        return true;
      }
      return false;
    }
    _escapes = 0;
    return isScreenStop(name);
  }
}
