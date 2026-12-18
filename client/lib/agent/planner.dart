import '../meetings/notes_job.dart';
import '../present/desk.dart';
import '../screen/protocol.dart';
import '../security/guards.dart';
import '../skills/travel_book.dart';

class AgentStep {
  const AgentStep({
    required this.tool,
    required this.narration,
    this.needsConfirmation = false,
    this.args = const {},
  });

  final String tool;
  final String narration;
  final bool needsConfirmation;
  final Map<String, String> args;
}

class AgentPlan {
  const AgentPlan({
    required this.speech,
    this.steps = const [],
    this.pending = const [],
    this.refused = false,
    this.stopped = false,
  });

  final String speech;
  final List<AgentStep> steps;
  final List<AgentStep> pending;
  final bool refused;
  final bool stopped;
}

final _payment = RegExp(r'\b(transfer|pay|payment|send money|wire)\b|\b\d+\s*aed\b', caseSensitive: false);

AgentPlan planAgent(String request, {DateTime? now, List<String> files = const []}) {
  if (financialRefusal(request) != null || secretKind(request) != null || _payment.hasMatch(request)) {
    return AgentPlan(speech: financialRefusalSpeech, refused: true);
  }
  if (isScreenStop(request)) {
    return const AgentPlan(speech: 'Stopped.', stopped: true);
  }
  final parts = request.split(RegExp(r'\s+and\s+', caseSensitive: false)).map((part) => part.trim()).where((part) => part.isNotEmpty);
  final built = <AgentStep>[];
  for (final part in parts) {
    final step = _one(part, now: now, files: files);
    if (step == null) {
      continue;
    }
    built.add(step);
  }
  if (built.isEmpty) {
    return const AgentPlan(speech: 'Tell me the next step, such as a file, a screen, or a reminder.');
  }
  if (built.any((step) => step.needsConfirmation)) {
    return AgentPlan(
      speech: 'I can do the safe steps. The rest waits until you confirm.',
      steps: built.where((step) => !step.needsConfirmation).toList(),
      pending: built.where((step) => step.needsConfirmation).toList(),
    );
  }
  return AgentPlan(speech: built.map((step) => step.narration).join(' '), steps: built);
}

AgentStep? _one(String text, {DateTime? now, List<String> files = const []}) {
  final display = planDisplay(text);
  if (display != null) {
    return AgentStep(
      tool: 'display',
      narration: display.speech,
      needsConfirmation: display.needsConfirmation,
      args: {'command': display.command, 'mode': display.mode},
    );
  }
  final page = planPage(text);
  if (page != null) {
    return AgentStep(tool: 'page', narration: page.speech, args: {'key': page.key});
  }
  if (RegExp(r'\bscroll (up|down)\b', caseSensitive: false).hasMatch(text)) {
    final down = text.toLowerCase().contains('down');
    return AgentStep(tool: 'scroll', narration: down ? 'Scrolling down.' : 'Scrolling up.', args: {'direction': down ? 'down' : 'up'});
  }
  if (RegExp(r'\b(find|pull|open|search)\b', caseSensitive: false).hasMatch(text) &&
      (text.toLowerCase().contains('file') || text.toLowerCase().contains('tracker') || text.toLowerCase().contains('drive') || files.isNotEmpty)) {
    final hits = searchFiles(text, files);
    final open = text.toLowerCase().contains('open') || text.toLowerCase().contains('pull');
    if (hits.isEmpty) {
      return AgentStep(tool: 'files', narration: "I can't see a matching file in the folders you allowed.");
    }
    final planned = planOpen(hits.first.path);
    return AgentStep(
      tool: 'files',
      narration: open ? planned.speech : 'Top match: ${hits.first.name}.',
      needsConfirmation: open && planned.needsConfirmation,
      args: {'path': hits.first.path, 'command': planned.command, 'keys': planned.keys},
    );
  }
  final lowerJob = text.toLowerCase();
  if (lowerJob.contains('list my jobs') || lowerJob.contains('new job') || lowerJob.contains('weekly report') || lowerJob.contains('last report')) {
    return AgentStep(
      tool: 'jobs',
      narration: 'I can prepare that report on this machine. I will not email it.',
      args: {'request': text},
    );
  }
  if (text.toLowerCase().contains('email') || text.toLowerCase().contains('inbox')) {
    return const AgentStep(
      tool: 'email',
      narration: 'I can summarize the inbox and keep a draft here. I will not send it.',
      needsConfirmation: true,
    );
  }
  if (text.toLowerCase().contains('book') || text.toLowerCase().contains('flight') || text.toLowerCase().contains('hotel') || text.toLowerCase().contains('trip')) {
    final trip = planTrip(text, now: now);
    return AgentStep(
      tool: 'travel',
      narration: trip.speech,
      needsConfirmation: trip.needsConfirmation,
      args: {'stops': 'payment'},
    );
  }
  final notes = parseNotesRequest(text, now: now);
  if (notes != null) {
    return AgentStep(
      tool: 'notes',
      narration: notes.attend
          ? '$notesConsentLine I will join in listen mode or capture audio only after you agree.'
          : '$notesConsentLine I saved the reminder.',
      needsConfirmation: notes.attend,
      args: {'when': notes.when?.toIso8601String() ?? '', 'project': notesProject(text)},
    );
  }
  if (text.toLowerCase().contains('youtube')) {
    return const AgentStep(tool: 'youtube', narration: 'I will open YouTube with the words you used.');
  }
  if (text.toLowerCase().contains('remind')) {
    return const AgentStep(tool: 'reminder', narration: 'I will keep that reminder on this device.');
  }
  if (text.toLowerCase().contains('search') || text.toLowerCase().contains('look up')) {
    return AgentStep(tool: 'web', narration: 'I will look that up.', args: {'query': text});
  }
  return null;
}
