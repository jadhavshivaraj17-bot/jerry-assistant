import '../security/guards.dart';

const meetingFallback =
    'We will come back to you shortly after analysing this issue or risk.';

class MeetingLink {
  const MeetingLink({
    required this.platform,
    required this.joinUrl,
    required this.webUrl,
  });

  final String platform;
  final String joinUrl;
  final String webUrl;
}

class MeetingNote {
  const MeetingNote({
    required this.project,
    required this.platform,
    required this.lines,
    this.notes = '',
  });

  final String project;
  final String platform;
  final List<String> lines;
  final String notes;

  String get transcript => lines.join('\n');
}

class MeetingReply {
  const MeetingReply({
    required this.text,
    required this.needsConfirmation,
    required this.unsure,
    this.refused = false,
  });

  final String text;
  final bool needsConfirmation;
  final bool unsure;
  final bool refused;
}

/// Listen and suggest. A live reply is a per-meeting opt-in.
class MeetingAssistant {
  final history = <String, List<MeetingNote>>{};

  MeetingLink? parseLink(String raw) {
    final url = raw.trim();
    final lower = url.toLowerCase();
    if (lower.contains('zoom.us') || lower.startsWith('zoommtg:')) {
      final id = RegExp(r'(?:/j/|confno=)(\d+)').firstMatch(url)?.group(1) ?? '';
      final web = id.isEmpty ? url : 'https://zoom.us/wc/join/$id';
      return MeetingLink(platform: 'zoom', joinUrl: url, webUrl: web);
    }
    if (lower.contains('teams.microsoft.com') || lower.contains('teams.live.com')) {
      return MeetingLink(platform: 'teams', joinUrl: url, webUrl: url);
    }
    return null;
  }

  void remember(MeetingNote note) {
    history.putIfAbsent(note.project, () => []).add(note);
  }

  List<MeetingNote> projectHistory(String project) {
    return List.unmodifiable(history[project] ?? const []);
  }

  MeetingReply draft({
    required String project,
    required String question,
    required List<String> rules,
    bool liveReplies = false,
  }) {
    final sensitive = financialRefusal(question) != null || secretKind(question) != null;
    if (sensitive) {
      return const MeetingReply(
        text: meetingFallback,
        needsConfirmation: true,
        unsure: true,
        refused: true,
      );
    }
    final prior = projectHistory(project);
    final grounded = [
      for (final note in prior)
        if (_shares(question, '${note.transcript}\n${note.notes}')) note,
    ];
    if (grounded.isEmpty && rules.isEmpty) {
      return MeetingReply(
        text: meetingFallback,
        needsConfirmation: !liveReplies,
        unsure: true,
      );
    }
    final bits = <String>[
      if (rules.isNotEmpty) 'Rules: ${rules.join('; ')}.',
      for (final note in grounded) note.notes.isEmpty ? note.transcript : note.notes,
    ];
    final text = bits.where((line) => line.trim().isNotEmpty).join(' ');
    return MeetingReply(
      text: text.isEmpty ? meetingFallback : text,
      needsConfirmation: !liveReplies,
      unsure: text.isEmpty,
    );
  }
}

bool _shares(String question, String source) {
  final words = question
      .toLowerCase()
      .split(RegExp(r'[^a-z0-9]+'))
      .where((word) => word.length > 3);
  final hay = source.toLowerCase();
  return words.any(hay.contains);
}
