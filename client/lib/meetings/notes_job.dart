import '../security/guards.dart';

const notesIndicator = 'Jerry is taking notes';
const notesConsentLine = 'Jerry is taking notes for this presentation.';

class NotesRequest {
  const NotesRequest({
    required this.when,
    required this.attend,
    required this.title,
    this.link = '',
  });

  final DateTime? when;
  final bool attend;
  final String title;
  final String link;

  /// Local loopback plus the mic. Capture starts only after consent.
  Map<String, Object> get capture => {
    'method': link.isEmpty ? 'wasapi_loopback' : 'meeting',
    'mic': true,
    'consent': true,
    'indicator': notesIndicator,
  };
}

class SessionNotes {
  const SessionNotes({
    required this.summary,
    required this.actions,
    required this.decisions,
    required this.project,
  });

  final String summary;
  final List<String> actions;
  final List<String> decisions;
  final String project;
}

const _weekdays = {
  'monday': DateTime.monday,
  'tuesday': DateTime.tuesday,
  'wednesday': DateTime.wednesday,
  'thursday': DateTime.thursday,
  'friday': DateTime.friday,
  'saturday': DateTime.saturday,
  'sunday': DateTime.sunday,
};

String notesProject(String text) {
  final match = RegExp(r'\bfor\s+([a-z0-9][a-z0-9 \-]{1,40})', caseSensitive: false).firstMatch(text);
  final name = match?.group(1)?.trim();
  if (name == null || name.isEmpty) {
    return 'meeting';
  }
  return name;
}

NotesRequest? parseNotesRequest(String text, {DateTime? now}) {
  final lower = text.toLowerCase();
  final aboutNotes = lower.contains('note') || lower.contains('attend') || lower.contains('presentation');
  if (!aboutNotes) {
    return null;
  }
  final clock = now ?? DateTime.now();
  DateTime? when;
  for (final entry in _weekdays.entries) {
    if (!lower.contains(entry.key)) {
      continue;
    }
    var delta = entry.value - clock.weekday;
    if (delta < 0) {
      delta += 7;
    }
    final clockMatch = RegExp(r'(\d{1,2}):(\d{2})').firstMatch(lower);
    final hour = clockMatch == null ? 10 : int.parse(clockMatch.group(1)!);
    final minute = clockMatch == null ? 0 : int.parse(clockMatch.group(2)!);
    final day = DateTime(clock.year, clock.month, clock.day).add(Duration(days: delta));
    when = DateTime(day.year, day.month, day.day, hour, minute);
    if (!when.isAfter(clock)) {
      when = when.add(const Duration(days: 7));
    }
    break;
  }
  final link = RegExp(r'https?://\S+').firstMatch(text)?.group(0) ?? '';
  return NotesRequest(
    when: when,
    attend: lower.contains('attend'),
    title: lower.contains('presentation') ? 'presentation' : 'meeting',
    link: link,
  );
}

SessionNotes? compileNotes(List<String> lines, {required bool consent, String project = 'presentation'}) {
  if (!consent) {
    return null;
  }
  final kept = <String>[];
  for (final line in lines) {
    for (final piece in line.split(RegExp(r'[\n.]+'))) {
      final text = piece.trim();
      if (text.isEmpty || financialRefusal(text) != null || secretKind(text) != null) {
        continue;
      }
      kept.add(text);
    }
  }
  final decisions = kept.where((line) => RegExp(r'decid|decision', caseSensitive: false).hasMatch(line)).toList();
  final actions = kept.where((line) => RegExp(r'\baction\b|\bwe will\b', caseSensitive: false).hasMatch(line)).toList();
  return SessionNotes(summary: kept.join(' '), actions: actions, decisions: decisions, project: project);
}

String answerNotes(String question, List<SessionNotes> notes) {
  final refused = financialRefusal(question);
  if (refused != null) {
    return refused;
  }
  final words = question.toLowerCase().split(RegExp(r'[^a-z0-9]+')).where((word) => word.length > 3);
  for (final note in notes.reversed) {
    final hay = '${note.summary} ${note.decisions.join(' ')} ${note.project}'.toLowerCase();
    if (words.any(hay.contains)) {
      if (question.toLowerCase().contains('decid')) {
        return note.decisions.isEmpty ? note.summary : note.decisions.join(' ');
      }
      return note.summary;
    }
  }
  return "I don't have notes that answer that.";
}

List<List<int>> chunkWav(List<int> bytes, {int pieces = 2}) {
  if (bytes.length < 48 || String.fromCharCodes(bytes.take(4)) != 'RIFF') {
    return [bytes];
  }
  final header = bytes.sublist(0, 44);
  final data = bytes.sublist(44);
  final count = pieces < 1 ? 1 : pieces;
  final size = (data.length / count).ceil();
  final chunks = <List<int>>[];
  for (var start = 0; start < data.length; start += size) {
    final end = start + size > data.length ? data.length : start + size;
    chunks.add([...header, ...data.sublist(start, end)]);
  }
  return chunks;
}

List<int> silentWav() {
  final data = List<int>.filled(8, 0);
  final header = List<int>.filled(44, 0);
  void write(int offset, List<int> bytes) {
    for (var i = 0; i < bytes.length; i++) {
      header[offset + i] = bytes[i];
    }
  }

  write(0, 'RIFF'.codeUnits);
  write(8, 'WAVE'.codeUnits);
  write(12, 'fmt '.codeUnits);
  header[16] = 16;
  header[20] = 1;
  header[22] = 1;
  header[24] = 0x80;
  header[25] = 0x3e;
  header[34] = 16;
  write(36, 'data'.codeUnits);
  header[40] = data.length;
  return [...header, ...data];
}

/// The voice-confirm path calls this after the owner agrees. Capture, summary, and save stay together.
Future<SessionNotes?> finishVoiceNotes({
  required Future<Map<String, dynamic>> Function() start,
  required Future<Map<String, dynamic>> Function() stop,
  required bool consent,
  Future<void> Function(SessionNotes note)? save,
}) async {
  if (!consent) {
    return null;
  }
  final started = await start();
  if (started['ok'] != true && started['running'] != true) {
    return null;
  }
  final done = await stop();
  final summary = '${done['summary'] ?? ''}'.trim();
  if (done['saved'] != true || summary.isEmpty) {
    return null;
  }
  final note = SessionNotes(
    summary: summary,
    actions: [for (final item in (done['actions'] as List? ?? const [])) '$item'],
    decisions: [for (final item in (done['decisions'] as List? ?? const [])) '$item'],
    project: '${done['project'] ?? 'presentation'}',
  );
  await save?.call(note);
  return note;
}

SessionNotes? notesFromAudio({
  required List<int> wav,
  required String Function(List<int> chunk) transcribe,
  required bool consent,
  String project = 'presentation',
}) {
  final lines = <String>[];
  for (final chunk in chunkWav(wav)) {
    final text = transcribe(chunk).trim();
    if (text.isNotEmpty) {
      lines.add(text);
    }
  }
  return compileNotes(lines, consent: consent, project: project);
}
