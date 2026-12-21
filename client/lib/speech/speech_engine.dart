enum MicPermission { granted, denied, unavailable }

/// Push-to-talk speech recognition. Tests use [ScriptedSpeech].
abstract class SpeechToTextEngine {
  bool get available;

  Future<MicPermission> requestPermission();

  /// One utterance. Resolves when the person stops, or with null if nothing was heard.
  Future<String?> listenOnce();

  Future<void> stop();
}

class ScriptedSpeech implements SpeechToTextEngine {
  ScriptedSpeech(
    this.lines, {
    this.grant = MicPermission.granted,
    this.isAvailable = true,
  });

  final List<String?> lines;
  final MicPermission grant;
  final bool isAvailable;
  var permissionAsks = 0;
  var listens = 0;
  var stopped = false;

  @override
  bool get available => isAvailable;

  @override
  Future<MicPermission> requestPermission() async {
    permissionAsks += 1;
    return grant;
  }

  @override
  Future<String?> listenOnce() async {
    listens += 1;
    stopped = false;
    if (lines.isEmpty) {
      return null;
    }
    return lines.removeAt(0);
  }

  @override
  Future<void> stop() async {
    stopped = true;
  }
}

/// Always accepted, plus whatever phrase setup stored.
const jerryWakeAliases = ['hi jerry', 'hey jerry', 'jerry'];

/// What was said after the wake phrase, or null when no wake phrase was heard.
/// The stored phrase and Hi Jerry, Hey Jerry, and Jerry all count. The longest match wins.
String? commandAfterPhrase(String heard, String phrase) {
  final trimmed = heard.trim();
  final spoken = trimmed.toLowerCase().replaceAll(RegExp(r'[.!?]+$'), '');
  if (spoken.isEmpty) {
    return null;
  }
  final wakes = <String>[];
  final stored = phrase.trim().toLowerCase();
  if (stored.isNotEmpty) {
    wakes.add(stored);
  }
  for (final alias in jerryWakeAliases) {
    if (!wakes.contains(alias)) {
      wakes.add(alias);
    }
  }
  if (wakes.isEmpty) {
    return null;
  }
  wakes.sort((a, b) => b.length.compareTo(a.length));
  final suffix = RegExp(r'[.!?]+$').firstMatch(trimmed)?.group(0)?.length ?? 0;
  final originalBody = trimmed.substring(0, trimmed.length - suffix);
  for (final wake in wakes) {
    if (spoken == wake) {
      return '';
    }
    if (!spoken.startsWith(wake)) {
      continue;
    }
    final rest = spoken.substring(wake.length);
    if (!RegExp(r'^[.!?,]*($|\s)').hasMatch(rest)) {
      continue;
    }
    final originalRest = originalBody.substring(wake.length);
    return originalRest.replaceFirst(RegExp(r'^[.!?,]+\s*'), '').trim();
  }
  return null;
}

/// On-device wake phrase. Listening is foreground-only and starts only when asked.
abstract class WakeWordEngine {
  bool get listening;

  String? get phrase;

  Future<void> start({
    required String phrase,
    required void Function(String command) onWake,
  });

  Future<void> stop();
}

class ScriptedWakeWord implements WakeWordEngine {
  var _listening = false;
  String? _phrase;
  void Function(String command)? _onWake;

  @override
  bool get listening => _listening;

  @override
  String? get phrase => _phrase;

  @override
  Future<void> start({
    required String phrase,
    required void Function(String command) onWake,
  }) async {
    _phrase = phrase;
    _onWake = onWake;
    _listening = phrase.trim().isNotEmpty;
  }

  @override
  Future<void> stop() async {
    _listening = false;
  }

  void heard(String text) {
    if (!_listening || _phrase == null) {
      return;
    }
    final command = commandAfterPhrase(text, _phrase!);
    if (command == null) {
      return;
    }
    _listening = false;
    _onWake?.call(command);
  }
}

/// Listens for the stored phrase with the platform recognizer, one utterance at a time.
/// It does not run unless [isInFront] is true, and it stops when the app leaves the foreground.
class OnDeviceWakeWord implements WakeWordEngine {
  OnDeviceWakeWord(this.speech, {this.isInFront});

  final SpeechToTextEngine speech;
  final bool Function()? isInFront;
  var _listening = false;
  String? _phrase;
  var _generation = 0;

  @override
  bool get listening => _listening;

  @override
  String? get phrase => _phrase;

  bool get _front => isInFront?.call() ?? true;

  @override
  Future<void> start({
    required String phrase,
    required void Function(String command) onWake,
  }) async {
    await stop();
    if (phrase.trim().isEmpty || !speech.available || !_front) {
      return;
    }
    final permission = await speech.requestPermission();
    if (permission != MicPermission.granted || !_front) {
      return;
    }
    _phrase = phrase;
    _listening = true;
    final generation = ++_generation;
    await _loop(generation, onWake);
  }

  Future<void> _loop(
    int generation,
    void Function(String command) onWake,
  ) async {
    while (_listening &&
        generation == _generation &&
        _front &&
        _phrase != null) {
      final heard = await speech.listenOnce();
      if (!_listening || generation != _generation || !_front) {
        break;
      }
      if (heard == null || heard.trim().isEmpty) {
        await Future<void>.delayed(const Duration(milliseconds: 400));
        continue;
      }
      final command = commandAfterPhrase(heard, _phrase!);
      if (command == null) {
        continue;
      }
      _listening = false;
      onWake(command);
      return;
    }
    if (generation == _generation) {
      _listening = false;
      await speech.stop();
    }
  }

  @override
  Future<void> stop() async {
    _generation += 1;
    _listening = false;
    await speech.stop();
  }
}
