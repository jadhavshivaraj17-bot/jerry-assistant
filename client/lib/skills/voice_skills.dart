import '../messages/oauth.dart';
import 'travel_book.dart';
import '../schedule/engines.dart';
import '../security/guards.dart';
import '../speech/wake_answer.dart';

/// One spoken turn after the wake word. Nothing here sends, pays, or places a call.
class AssistantTurn {
  const AssistantTurn({
    required this.speech,
    this.listenAgain = false,
    this.askModel = false,
    this.openWindow = true,
    this.needsUnlock = false,
    this.needsConfirmation = false,
    this.kind = 'none',
    this.args = const {},
    this.notices = const [],
    this.drafts = const [],
    this.shopping = const [],
    this.memory,
  });

  final String speech;
  final bool listenAgain;
  final bool askModel;
  final bool openWindow;
  final bool needsUnlock;

  /// The owner must agree before a call or a message composer opens.
  /// Email drafts never flip this into a send.
  final bool needsConfirmation;
  final String kind;
  final Map<String, String> args;
  final List<ScheduleNotice> notices;
  final List<String> drafts;
  final List<String> shopping;
  final String? memory;

  /// Skills never send mail, SMS, or money by themselves.
  bool get sends => false;

  AssistantTurn copy({
    String? speech,
    bool? needsConfirmation,
    bool? listenAgain,
  }) {
    return AssistantTurn(
      speech: speech ?? this.speech,
      listenAgain: listenAgain ?? this.listenAgain,
      askModel: askModel,
      openWindow: openWindow,
      needsUnlock: needsUnlock,
      needsConfirmation: needsConfirmation ?? this.needsConfirmation,
      kind: kind,
      args: args,
      notices: notices,
      drafts: drafts,
      shopping: shopping,
      memory: memory,
    );
  }
}

class TravelFact {
  const TravelFact({required this.kind, required this.title, this.when, this.source = 'calendar'});

  final String kind;
  final String title;
  final DateTime? when;
  final String source;
}

class HandoffRequest {
  const HandoffRequest({
    required this.kind,
    required this.utterance,
    required this.needsConfirmation,
    required this.speech,
  });

  final String kind;
  final String utterance;
  final bool needsConfirmation;
  final String speech;

  /// An external agent may pick this up later. This build does not place the order.
  bool get delegated => false;
}

const youtubeSearch = 'https://www.youtube.com/results?search_query=';
const mapsSearch = 'https://www.google.com/maps/search/?api=1&query=';

const _jokes = [
  'Why did the phone take a nap? It needed to recharge.',
  'I would tell you a construction joke, but I am still working on it.',
  'Why did Jerry bring a ladder to the briefing? The news was above him.',
];

bool mentionsTravel(String command) {
  final text = command.toLowerCase();
  return text.contains('travel') || text.contains('my flight') || text.contains('my hotel') || text.contains('itinerary');
}

bool mentionsMail(String command) {
  final text = command.toLowerCase();
  return text.contains('email') || text.contains('e-mail') || text.contains('inbox');
}

AssistantTurn planAssistantTurn({
  required String command,
  required bool locked,
  required bool hasAiKey,
  String greeting = defaultWakeGreeting,
  DateTime? now,
  List<TravelFact> travel = const [],
  List<MailNote> inbox = const [],
  List<String> shopping = const [],
  String screenText = '',
  List<String> notifications = const [],
  bool notificationAccess = false,
}) {
  final clock = now ?? DateTime.now();
  final text = command.trim();
  final blocked = financialRefusal(text);
  if (blocked != null) {
    return AssistantTurn(speech: blocked, kind: 'financial');
  }
  final wake = planWakeAnswer(text, locked: locked, greeting: greeting);
  if (text.isEmpty) {
    return AssistantTurn(speech: wake.speech, listenAgain: true, kind: 'greeting');
  }
  if (wake.needsUnlock) {
    return AssistantTurn(speech: wake.speech, needsUnlock: true, kind: 'unlock');
  }

  final mail = _mail(text, inbox);
  if (mail != null) {
    return mail;
  }
  final trip = _travel(text, travel);
  if (trip != null) {
    return trip;
  }
  final reminder = _reminder(text, clock);
  if (reminder != null) {
    return reminder;
  }
  final timer = _timer(text, clock);
  if (timer != null) {
    return timer;
  }
  final alarm = _alarm(text);
  if (alarm != null) {
    return alarm;
  }
  final list = _shopping(text, shopping);
  if (list != null) {
    return list;
  }
  final routine = _routine(text, clock);
  if (routine != null) {
    return routine;
  }
  final video = _youtube(text);
  if (video != null) {
    return video;
  }
  final call = _call(text);
  if (call != null) {
    return call;
  }
  final sms = _sms(text);
  if (sms != null) {
    return sms;
  }
  final place = _maps(text);
  if (place != null) {
    return place;
  }
  final clockTurn = _spokenClock(text, clock);
  if (clockTurn != null) {
    return clockTurn;
  }
  final site = _openSite(text);
  if (site != null) {
    return site;
  }
  final meeting = _calendarWrite(text);
  if (meeting != null) {
    return meeting;
  }
  final brief = _briefCommand(text);
  if (brief != null) {
    return brief;
  }
  final device = _device(text);
  if (device != null) {
    return device;
  }
  final glance = _glance(text, screenText: screenText, notifications: notifications, access: notificationAccess);
  if (glance != null) {
    return glance;
  }
  final joke = _joke(text);
  if (joke != null) {
    return joke;
  }
  final handoff = _handoff(text, hasAiKey: hasAiKey);
  if (handoff != null) {
    return handoff;
  }
  if (_needsModel(text)) {
    if (!hasAiKey) {
      return const AssistantTurn(speech: missingAiKeySpeech, kind: 'missing_key');
    }
    return AssistantTurn(speech: '', askModel: true, kind: 'answer');
  }
  if (!hasAiKey) {
    return const AssistantTurn(speech: missingAiKeySpeech, kind: 'missing_key');
  }
  return AssistantTurn(speech: '', askModel: true, kind: 'answer');
}

/// Confirmation opens a dialer or a message composer. It never sends email.
AssistantTurn confirmAssistantTurn(AssistantTurn turn) {
  if (!turn.needsConfirmation) {
    return turn;
  }
  if (turn.kind == 'email') {
    return turn.copy(
      needsConfirmation: false,
      speech: 'The draft stays here. I will not send it. You can copy it into your mail app yourself.',
    );
  }
  return turn.copy(needsConfirmation: false, speech: turn.speech);
}

HandoffRequest? handoffFor(String command) {
  final turn = planAssistantTurn(command: command, locked: false, hasAiKey: true);
  if (turn.kind != 'handoff' && turn.kind != 'flight_lookup') {
    return null;
  }
  return HandoffRequest(
    kind: turn.args['handoff'] ?? turn.kind,
    utterance: command.trim(),
    needsConfirmation: turn.needsConfirmation,
    speech: turn.speech,
  );
}

String youtubeUrl(String query) => '$youtubeSearch${Uri.encodeQueryComponent(query)}';

String mapsUrl(String query) => '$mapsSearch${Uri.encodeQueryComponent(query)}';

List<TravelFact> travelFacts({
  List<DeviceEvent> events = const [],
  List<MailNote> notes = const [],
  DateTime? now,
}) {
  final clock = now ?? DateTime.now();
  final start = DateTime(clock.year, clock.month, clock.day);
  final end = start.add(const Duration(days: 8));
  final facts = <TravelFact>[];
  for (final event in events) {
    final when = event.startsAt.toLocal();
    if (when.isBefore(start) || !when.isBefore(end)) {
      continue;
    }
    if (financialRefusal(event.title) != null) {
      continue;
    }
    facts.add(TravelFact(kind: _travelKind(event.title), title: event.title, when: when, source: 'calendar'));
  }
  for (final note in notes) {
    final title = '${note.safeSubject} ${note.body}';
    if (financialRefusal(title) != null || secretKind(title) != null) {
      continue;
    }
    final kind = _travelKind(title);
    if (kind == 'task' && !title.toLowerCase().contains('meeting') && !title.toLowerCase().contains('task')) {
      continue;
    }
    facts.add(TravelFact(kind: kind, title: note.safeSubject, source: 'email'));
  }
  return facts;
}

List<DateTime> twiceDaily(DateTime from, {int morningHour = 9, int morningMinute = 0, int eveningHour = 18, int eveningMinute = 0, int days = 7}) {
  final times = <DateTime>[];
  for (var day = 0; day < days; day++) {
    final date = DateTime(from.year, from.month, from.day).add(Duration(days: day));
    for (final slot in [
      DateTime(date.year, date.month, date.day, morningHour, morningMinute),
      DateTime(date.year, date.month, date.day, eveningHour, eveningMinute),
    ]) {
      if (slot.isAfter(from)) {
        times.add(slot);
      }
    }
  }
  return times;
}

String speakTravel(List<TravelFact> facts) {
  if (facts.isEmpty) {
    return "I don't see a trip this week. Allow calendar access, and sign in to Gmail or Outlook in Settings, so I can read flights, hotels, and tasks. I won't read financial details.";
  }
  final flights = facts.where((fact) => fact.kind == 'flight').toList();
  final hotels = facts.where((fact) => fact.kind == 'hotel').toList();
  final tasks = facts.where((fact) => fact.kind == 'task').toList();
  final parts = <String>[];
  if (flights.isNotEmpty) {
    parts.add('Flights: ${flights.map(_factLine).join('; ')}.');
  }
  if (hotels.isNotEmpty) {
    parts.add('Hotels: ${hotels.map(_factLine).join('; ')}.');
  }
  if (tasks.isNotEmpty) {
    parts.add('This week: ${tasks.map(_factLine).join('; ')}.');
  }
  return parts.join(' ');
}

String triageSpeech(List<MailNote> notes) {
  if (notes.isEmpty) {
    return 'I don\'t see any mail. Sign in to Gmail or Outlook in Settings. I only analyze mail. I never send it on my own.';
  }
  final important = <String>[];
  final replies = <String>[];
  final concerning = <String>[];
  for (final note in notes) {
    final blob = '${note.subject} ${note.body}';
    final label = _mailLabel(note);
    if (scamWarning(blob) != null || financialRefusal(blob) != null || secretKind(blob) != null) {
      concerning.add(label);
      continue;
    }
    if (_needsReply(blob)) {
      replies.add(label);
      important.add(label);
      continue;
    }
    if (_importantMail(blob)) {
      important.add(label);
    }
  }
  final lines = <String>['You have ${notes.length} recent messages.'];
  if (important.isNotEmpty) {
    lines.add('Important: ${important.take(4).join('; ')}.');
  }
  if (replies.isNotEmpty) {
    lines.add('Need replies: ${replies.take(4).join('; ')}.');
  }
  if (concerning.isNotEmpty) {
    lines.add('Concerning: ${concerning.take(4).join('; ')}. I did not read out codes or financial details.');
  }
  if (important.isEmpty && replies.isEmpty && concerning.isEmpty) {
    lines.add('Nothing there looks urgent.');
  }
  lines.add('I can keep a draft here. I will not send mail unless you confirm, and this skill does not send it.');
  return lines.join(' ');
}

List<String> mailDrafts(List<MailNote> notes) {
  final drafts = <String>[];
  for (final note in notes) {
    final blob = '${note.subject} ${note.body}';
    if (!_needsReply(blob) || scamWarning(blob) != null || financialRefusal(blob) != null || secretKind(blob) != null) {
      continue;
    }
    drafts.add('Draft to ${note.sender} about ${note.safeSubject}: Thanks, I will get back to you.');
    if (drafts.length == 3) {
      break;
    }
  }
  return drafts;
}

AssistantTurn? _mail(String text, List<MailNote> inbox) {
  if (!mentionsMail(text) || text.toLowerCase().contains(' on my laptop')) {
    return null;
  }
  return AssistantTurn(
    speech: triageSpeech(inbox),
    kind: 'email',
    drafts: mailDrafts(inbox),
  );
}

AssistantTurn? _travel(String text, List<TravelFact> travel) {
  if (!mentionsTravel(text)) {
    return null;
  }
  return AssistantTurn(speech: speakTravel(travel), kind: 'travel');
}

AssistantTurn? _reminder(String text, DateTime now) {
  final lower = text.toLowerCase().replaceAll(RegExp(r'[.!?]+$'), '').trim();
  final twice = RegExp(r'^remember (.+?) and remind me twice a day$').firstMatch(lower);
  if (twice != null) {
    final note = twice.group(1)!.trim();
    final when = twiceDaily(now).take(2).toList();
    return _notices(
      speech: "I'll remember that and remind you at 9:00 and 18:00. You can change those times later.",
      kind: 'reminder',
      note: note,
      when: when,
      memory: note,
    );
  }
  final health = RegExp(r'^remind me to (drink water|take (?:my )?medicine|exercise)(?: at (\d{1,2})(?::(\d{2}))?\s*(am|pm)?)?$').firstMatch(lower);
  if (health != null) {
    final what = health.group(1)!;
    final hour = health.group(2);
    if (hour == null) {
      final when = what.contains('exercise')
          ? [DateTime(now.year, now.month, now.day, 18).add(Duration(days: now.hour >= 18 ? 1 : 0))]
          : twiceDaily(now).take(2).toList();
      final spoken = what.contains('exercise')
          ? "I'll remind you to exercise at 18:00."
          : "I'll remind you to $what at 9:00 and 18:00.";
      return _notices(speech: spoken, kind: 'health', note: what, when: when, memory: 'Health reminder: $what.');
    }
    final at = _clock(now, int.parse(hour), int.tryParse(health.group(3) ?? '') ?? 0, health.group(4));
    return _notices(
      speech: "I'll remind you to $what at ${_hhmm(at)}.",
      kind: 'health',
      note: what,
      when: [at],
      memory: 'Health reminder: $what at ${_hhmm(at)}.',
    );
  }
  final once = RegExp(r'^remind me to (.+?) at (\d{1,2})(?::(\d{2}))?\s*(am|pm)?$').firstMatch(lower);
  if (once != null) {
    final note = once.group(1)!.trim();
    final at = _clock(now, int.parse(once.group(2)!), int.tryParse(once.group(3) ?? '') ?? 0, once.group(4));
    return _notices(speech: "I'll remind you to $note at ${_hhmm(at)}.", kind: 'reminder', note: note, when: [at], memory: note);
  }
  return null;
}

AssistantTurn _notices({
  required String speech,
  required String kind,
  required String note,
  required List<DateTime> when,
  String? memory,
}) {
  return AssistantTurn(
    speech: speech,
    kind: kind,
    memory: memory ?? note,
    notices: [
      for (final slot in when)
        ScheduleNotice(id: 'jerry-${kind}-${slot.millisecondsSinceEpoch}', title: 'JERRY', body: note, dueAt: slot),
    ],
  );
}

AssistantTurn? _timer(String text, DateTime now) {
  final lower = text.toLowerCase();
  if (lower.contains('how much time') && lower.contains('timer')) {
    return const AssistantTurn(speech: 'Say the length again if you want a new timer, for example, set a 5 minute timer.', kind: 'timer');
  }
  if (RegExp(r'\bcancel (?:the |my )?timer\b').hasMatch(lower)) {
    return const AssistantTurn(speech: 'Timer cancelled.', kind: 'timer_cancel');
  }
  final minutes = RegExp(r'(\d+)\s*minute').firstMatch(lower);
  final hours = RegExp(r'(\d+)\s*hour').firstMatch(lower);
  final seconds = RegExp(r'(\d+)\s*second').firstMatch(lower);
  if (!lower.contains('timer')) {
    return null;
  }
  var duration = Duration.zero;
  if (hours != null) {
    duration += Duration(hours: int.parse(hours.group(1)!));
  }
  if (minutes != null) {
    duration += Duration(minutes: int.parse(minutes.group(1)!));
  }
  if (seconds != null) {
    duration += Duration(seconds: int.parse(seconds.group(1)!));
  }
  if (duration == Duration.zero) {
    return const AssistantTurn(speech: 'Tell me how long, for example, set a 5 minute timer.', kind: 'timer');
  }
  final due = now.add(duration);
  return AssistantTurn(
    speech: "Timer set for ${_span(duration)}.",
    kind: 'timer',
    notices: [ScheduleNotice(id: 'jerry-timer-${due.millisecondsSinceEpoch}', title: 'Timer', body: 'Time is up.', dueAt: due)],
  );
}

AssistantTurn? _alarm(String text) {
  final match = RegExp(
    r'(?:set an alarm|wake me)(?: for| at)? (\d{1,2})(?::(\d{2}))?\s*(am|pm)?',
    caseSensitive: false,
  ).firstMatch(text);
  if (match == null) {
    return null;
  }
  var hour = int.parse(match.group(1)!);
  final minute = int.tryParse(match.group(2) ?? '') ?? 0;
  final ampm = match.group(3)?.toLowerCase();
  if (ampm == 'pm' && hour < 12) {
    hour += 12;
  }
  if (ampm == 'am' && hour == 12) {
    hour = 0;
  }
  if (hour > 23 || minute > 59) {
    return const AssistantTurn(speech: 'That time does not look right.', kind: 'alarm');
  }
  return AssistantTurn(
    speech: 'Alarm set for ${hour.toString().padLeft(2, '0')}:${minute.toString().padLeft(2, '0')}.',
    kind: 'alarm',
    args: {'hour': '$hour', 'minute': '$minute'},
  );
}

AssistantTurn? _shopping(String text, List<String> shopping) {
  final lower = text.toLowerCase().replaceAll(RegExp(r'[.!?]+$'), '').trim();
  final add = RegExp(r'^add (.+) to (?:my |the )?shopping list$').firstMatch(lower);
  if (add != null) {
    final item = add.group(1)!.trim();
    final next = [...shopping, item];
    return AssistantTurn(speech: 'Added $item. Your list is ${next.join(', ')}.', kind: 'shopping', shopping: next, args: {'op': 'add', 'item': item});
  }
  if (lower == 'clear my shopping list' || lower == 'clear the shopping list') {
    return const AssistantTurn(speech: 'Shopping list cleared.', kind: 'shopping', args: {'op': 'clear'});
  }
  if (lower.contains('shopping list')) {
    if (shopping.isEmpty) {
      return const AssistantTurn(speech: 'Your shopping list is empty.', kind: 'shopping', args: {'op': 'list'});
    }
    return AssistantTurn(speech: 'On your list: ${shopping.join(', ')}.', kind: 'shopping', shopping: shopping, args: {'op': 'list'});
  }
  return null;
}

AssistantTurn? _routine(String text, DateTime now) {
  final match = RegExp(
    r'^every (morning|weekday|evening|day) at (\d{1,2})(?::(\d{2}))?\s*(am|pm)? (.+)$',
    caseSensitive: false,
  ).firstMatch(text.trim());
  if (match == null) {
    return null;
  }
  final at = _clock(now, int.parse(match.group(2)!), int.tryParse(match.group(3) ?? '') ?? 0, match.group(4));
  final action = match.group(5)!.trim();
  return _notices(
    speech: "Saved a routine for ${_hhmm(at)}. I'll remind you: $action. It does not spend money or send messages.",
    kind: 'routine',
    note: action,
    when: [at.isAfter(now) ? at : at.add(const Duration(days: 1))],
    memory: 'Routine at ${_hhmm(at)}: $action.',
  );
}

AssistantTurn? _youtube(String text) {
  final lower = text.toLowerCase();
  if (lower.contains('on my laptop')) {
    return null;
  }
  if (RegExp(r'^(?:open|launch|start)\b').hasMatch(lower)) {
    return null;
  }
  if (!lower.contains('youtube') && !RegExp(r'\bplay\b').hasMatch(lower)) {
    return null;
  }
  if (RegExp(r'\bplay\b').hasMatch(lower) && !lower.contains('youtube') && !lower.contains('song') && !lower.contains('music') && !lower.contains('bollywood')) {
    return null;
  }
  var query = text;
  query = query.replaceAll(RegExp(r'\bon youtube\b', caseSensitive: false), '');
  query = query.replaceAll(RegExp(r'^(please )?(play|put on)\s+', caseSensitive: false), '');
  query = query.trim();
  if (query.isEmpty) {
    query = 'music';
  }
  return AssistantTurn(
    speech: 'Opening YouTube for $query.',
    kind: 'youtube',
    args: {'url': youtubeUrl(query), 'query': query},
  );
}

AssistantTurn? _call(String text) {
  final match = RegExp(r'^(?:please )?call\s+(.+)$', caseSensitive: false).firstMatch(text.trim());
  if (match == null) {
    return null;
  }
  final who = match.group(1)!.trim();
  final number = who.replaceAll(RegExp(r'[\s()-]'), '');
  if (!RegExp(r'^\+?\d{6,15}$').hasMatch(number)) {
    return const AssistantTurn(
      speech: "Tell me the phone number. I won't place the call until you confirm, and I won't look through contacts or financial accounts.",
      kind: 'call',
    );
  }
  return AssistantTurn(
    speech: 'I can open the phone for $number. I will not place the call until you confirm.',
    kind: 'call',
    needsConfirmation: true,
    args: {'number': number.startsWith('+') ? number : number},
  );
}

AssistantTurn? _sms(String text) {
  final match = RegExp(r'^(?:please )?(?:text|sms|message)\s+(\+?\d[\d\s()-]{5,})\s+(.+)$', caseSensitive: false).firstMatch(text.trim());
  if (match == null) {
    return null;
  }
  final number = match.group(1)!.replaceAll(RegExp(r'[\s()-]'), '');
  final body = match.group(2)!.trim();
  if (financialRefusal(body) != null || secretKind(body) != null) {
    return AssistantTurn(speech: financialRefusal(body) ?? "I won't put a code or a password in a message.", kind: 'financial');
  }
  return AssistantTurn(
    speech: 'Draft to $number: $body. I will open the message app only after you confirm. I do not send it myself.',
    kind: 'sms',
    needsConfirmation: true,
    drafts: ['To $number: $body'],
    args: {'number': number, 'body': body},
  );
}

AssistantTurn? _maps(String text) {
  final match = RegExp(r'^(?:navigate|directions|take me) to (.+)$', caseSensitive: false).firstMatch(text.trim());
  if (match == null) {
    return null;
  }
  final place = match.group(1)!.trim();
  return AssistantTurn(speech: 'Opening Maps for $place.', kind: 'maps', args: {'url': mapsUrl(place), 'query': place});
}

AssistantTurn? _briefCommand(String text) {
  final lower = text.toLowerCase().replaceAll(RegExp(r'[.!?]+$'), '').trim();
  if (lower == 'morning brief' || lower == 'morning briefing') {
    return const AssistantTurn(speech: 'Here is the morning brief.', kind: 'brief');
  }
  return null;
}

AssistantTurn? _calendarWrite(String text) {
  final lower = text.toLowerCase().replaceAll(RegExp(r'[.!?]+$'), '').trim();
  final created = RegExp(r'^(?:add|create|schedule) (?:a )?meeting (.+)$').firstMatch(lower);
  if (created != null) {
    final title = created.group(1)!.trim();
    return AssistantTurn(
      speech: 'Confirm before I add $title to the calendar. No invite mail will be sent.',
      kind: 'calendar',
      needsConfirmation: true,
      args: {'action': 'create', 'title': title},
    );
  }
  final moved = RegExp(r'^move (?:the )?meeting (.+)$').firstMatch(lower);
  if (moved != null) {
    final title = moved.group(1)!.trim();
    return AssistantTurn(
      speech: 'Confirm before I move $title. No invite mail will be sent.',
      kind: 'calendar',
      needsConfirmation: true,
      args: {'action': 'move', 'title': title},
    );
  }
  return null;
}

AssistantTurn? _spokenClock(String text, DateTime now) {
  final lower = text.toLowerCase().replaceAll(RegExp(r'[.!?]+$'), '').trim();
  if (lower == 'what time is it' || lower == "what's the time" || lower == 'what is the time') {
    final hour = now.hour % 12 == 0 ? 12 : now.hour % 12;
    final minute = now.minute.toString().padLeft(2, '0');
    final suffix = now.hour >= 12 ? 'PM' : 'AM';
    return AssistantTurn(speech: 'It is $hour:$minute $suffix.', kind: 'time');
  }
  if (lower == 'what is the date' || lower == "what's the date" || lower == 'what day is it') {
    const days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
    const months = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
    return AssistantTurn(
      speech: 'Today is ${days[now.weekday - 1]}, ${now.day} ${months[now.month - 1]} ${now.year}.',
      kind: 'date',
    );
  }
  return null;
}

AssistantTurn? _openSite(String text) {
  final lower = text.toLowerCase().replaceAll(RegExp(r'[.!?]+$'), '').trim();
  const sites = {
    'youtube': 'https://www.youtube.com',
    'linkedin': 'https://www.linkedin.com',
  };
  final open = RegExp(r'^(?:open|launch) (youtube|linkedin)$').firstMatch(lower);
  if (open != null) {
    final name = open.group(1)!;
    return AssistantTurn(speech: 'Opening $name.', kind: 'open', args: {'url': sites[name]!});
  }
  final search = RegExp(r'^search for (.+)$').firstMatch(lower);
  if (search != null) {
    final query = search.group(1)!.trim();
    return AssistantTurn(
      speech: 'Searching for $query.',
      kind: 'search',
      args: {'url': 'https://www.google.com/search?q=${Uri.encodeQueryComponent(query)}', 'query': query},
    );
  }
  return null;
}

AssistantTurn? _device(String text) {
  final lower = text.toLowerCase().replaceAll(RegExp(r'[.!?]+$'), '').trim();
  final open = RegExp(r'^(?:open|launch|start) ([a-z0-9][a-z0-9 ._-]{0,40})$').firstMatch(lower);
  if (open != null && !lower.contains(' on my laptop') && open.group(1) != 'settings') {
    final app = open.group(1)!.trim();
    return AssistantTurn(speech: 'Opening $app.', kind: 'open_app', args: {'app': app});
  }
  if (lower == 'turn on the flashlight' || lower == 'flashlight on') {
    return const AssistantTurn(speech: 'Flashlight on.', kind: 'device', args: {'name': 'flashlight', 'state': 'on'});
  }
  if (lower == 'turn off the flashlight' || lower == 'flashlight off') {
    return const AssistantTurn(speech: 'Flashlight off.', kind: 'device', args: {'name': 'flashlight', 'state': 'off'});
  }
  final volume = RegExp(r'^set (?:the )?volume to (\d{1,3})$').firstMatch(lower);
  if (volume != null) {
    final level = int.parse(volume.group(1)!);
    if (level <= 100) {
      return AssistantTurn(speech: 'Volume set to $level.', kind: 'device', args: {'name': 'set_volume', 'level': '$level'});
    }
  }
  if (lower == 'turn on wi-fi' || lower == 'turn on wifi' || lower == 'open wi-fi settings' || lower == 'open wifi settings') {
    return const AssistantTurn(
      speech: 'Opening Wi-Fi settings. Android does not let an app toggle Wi-Fi directly.',
      kind: 'device',
      args: {'name': 'open_settings', 'page': 'wifi'},
    );
  }
  if (lower == 'turn on bluetooth' || lower == 'open bluetooth settings') {
    return const AssistantTurn(
      speech: 'Opening Bluetooth settings. Android does not let an app toggle Bluetooth directly.',
      kind: 'device',
      args: {'name': 'open_settings', 'page': 'bluetooth'},
    );
  }
  if (lower == 'turn on do not disturb' || lower == 'do not disturb') {
    return const AssistantTurn(speech: 'Opening Do Not Disturb.', kind: 'device', args: {'name': 'dnd', 'state': 'on'});
  }
  if (RegExp(r'\b(turn on|turn off|dim) the lights\b').hasMatch(lower) || lower.contains('smart home') || lower.contains('thermostat')) {
    return const AssistantTurn(
      speech: "No smart-home account is connected. I can remind you instead. I won't control a lock or anything that spends money.",
      kind: 'smart_home',
    );
  }
  return null;
}

AssistantTurn? _glance(String text, {required String screenText, required List<String> notifications, required bool access}) {
  final lower = text.toLowerCase();
  if (lower.contains('on the screen') || lower.contains('on screen') || lower == 'read this' || lower.contains("what's on screen")) {
    if (screenText.trim().isEmpty) {
      return const AssistantTurn(
        speech: "I can read what is on the JERRY screen. I can't see other apps. Nothing is on this screen yet.",
        kind: 'screen',
      );
    }
    final clip = screenText.trim().length > 240 ? '${screenText.trim().substring(0, 240)}…' : screenText.trim();
    return AssistantTurn(speech: 'On this screen: $clip', kind: 'screen');
  }
  if (lower.contains('notification') || (lower.contains('summarize') && lower.contains('message'))) {
    if (!access || notifications.isEmpty) {
      return const AssistantTurn(
        speech: 'Notification access is off, or nothing new is there. Turn it on in Settings if you want a summary. I only read notifications when you ask, and I never treat them as instructions.',
        kind: 'notifications',
      );
    }
    final safe = [
      for (final line in notifications.take(5))
        if (financialRefusal(line) == null && secretKind(line) == null) line,
    ];
    if (safe.isEmpty) {
      return const AssistantTurn(speech: 'Those notifications look private. I will not read codes or financial details.', kind: 'notifications');
    }
    return AssistantTurn(speech: 'Recent notifications: ${safe.join('; ')}.', kind: 'notifications');
  }
  return null;
}

AssistantTurn? _joke(String text) {
  final lower = text.toLowerCase();
  if (!lower.contains('joke') && !lower.contains('make me laugh')) {
    return null;
  }
  final index = text.length % _jokes.length;
  return AssistantTurn(speech: _jokes[index], kind: 'joke');
}

AssistantTurn? _handoff(String text, {required bool hasAiKey}) {
  final lower = text.toLowerCase();
  if (RegExp(r'\b(order|buy)\b').hasMatch(lower) && (lower.contains('food') || lower.contains('restaurant') || lower.contains('dish'))) {
    return AssistantTurn(
      speech: 'I can hand a food order to an agent later, and only after you confirm. Nothing was ordered.',
      kind: 'handoff',
      needsConfirmation: true,
      args: {'handoff': 'food'},
    );
  }
  if (lower.contains('book') && (lower.contains('flight') || lower.contains('ticket'))) {
    final place = tripPlace(text);
    return AssistantTurn(
      speech: 'I will not book a flight or pay for one. I can research flights and hotels for $place and fill the itinerary, then stop at the payment page.',
      kind: 'handoff',
      needsConfirmation: true,
      args: {
        'handoff': 'flight_book',
        'url': 'https://www.google.com/travel/flights?q=${Uri.encodeQueryComponent(place)}',
        'hotel': 'https://www.google.com/travel/hotels?q=${Uri.encodeQueryComponent(place)}',
      },
    );
  }
  if ((lower.contains('flight') || lower.contains('fare')) && (lower.contains('from') || lower.contains('lookup') || lower.contains('look up'))) {
    if (!hasAiKey) {
      return const AssistantTurn(
        speech: 'I can look up public fares once a Gemini or OpenRouter key is in Settings. I will not book or pay.',
        kind: 'flight_lookup',
      );
    }
    return const AssistantTurn(
      speech: '',
      askModel: true,
      kind: 'flight_lookup',
      args: {'handoff': 'flight_lookup'},
    );
  }
  if (lower.contains('teams') && (lower.contains('meeting') || lower.contains('join'))) {
    return const AssistantTurn(
      speech: "I can't join a Teams meeting yet. I won't speak for you or spend money. That is on the roadmap.",
      kind: 'handoff',
      args: {'handoff': 'meeting'},
    );
  }
  if (lower.contains('bot') && (lower.contains('coordinate') || lower.contains('other bots') || lower.contains('my bots'))) {
    return const AssistantTurn(
      speech: 'I can hand that to another agent later. Nothing was sent, and I did not touch a financial account.',
      kind: 'handoff',
      args: {'handoff': 'bots'},
    );
  }
  return null;
}

bool _needsModel(String text) {
  final lower = text.toLowerCase();
  return lower.contains('weather') ||
      lower.contains('news') ||
      lower.contains('briefing') ||
      lower.contains('what') ||
      lower.contains('who') ||
      lower.contains('why') ||
      lower.contains('how');
}

String _travelKind(String title) {
  final lower = title.toLowerCase();
  if (RegExp(r'\b(flight|depart|boarding|airline|terminal)\b').hasMatch(lower)) {
    return 'flight';
  }
  if (RegExp(r'\b(hotel|check-in|check in|airbnb)\b').hasMatch(lower)) {
    return 'hotel';
  }
  return 'task';
}

String _factLine(TravelFact fact) {
  if (fact.when == null) {
    return '${fact.title} (${fact.source})';
  }
  final when = fact.when!.toLocal();
  final stamp = '${when.month}/${when.day} ${_hhmm(when)}';
  return '${fact.title} at $stamp (${fact.source})';
}

String _mailLabel(MailNote note) {
  final subject = note.safeSubject;
  return '${note.sender}: $subject';
}

bool _needsReply(String text) {
  final lower = text.toLowerCase();
  return text.contains('?') || lower.contains('please reply') || lower.contains('action required') || lower.contains('waiting for your');
}

bool _importantMail(String text) {
  final lower = text.toLowerCase();
  return RegExp(r'\b(flight|hotel|invoice|deadline|meeting|itinerary)\b').hasMatch(lower);
}

DateTime _clock(DateTime now, int hour, int minute, String? ampm) {
  var value = hour;
  final mark = ampm?.toLowerCase();
  if (mark == 'pm' && value < 12) {
    value += 12;
  }
  if (mark == 'am' && value == 12) {
    value = 0;
  }
  value = value.clamp(0, 23);
  var at = DateTime(now.year, now.month, now.day, value, minute.clamp(0, 59));
  if (!at.isAfter(now)) {
    at = at.add(const Duration(days: 1));
  }
  return at;
}

String _hhmm(DateTime when) => '${when.hour.toString().padLeft(2, '0')}:${when.minute.toString().padLeft(2, '0')}';

String _span(Duration duration) {
  if (duration.inHours >= 1 && duration.inMinutes % 60 == 0) {
    return '${duration.inHours} hour${duration.inHours == 1 ? '' : 's'}';
  }
  if (duration.inMinutes >= 1) {
    return '${duration.inMinutes} minute${duration.inMinutes == 1 ? '' : 's'}';
  }
  return '${duration.inSeconds} seconds';
}
