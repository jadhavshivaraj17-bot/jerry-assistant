import 'onboarding_copy.dart';

class OnboardingSnapshot {
  const OnboardingSnapshot({
    required this.step,
    required this.variant,
    required this.prompt,
    required this.steps,
    required this.stepIndex,
    required this.stepCount,
    this.reply,
    this.proposal,
    this.error,
    this.alternatives = const [],
    this.assistantName,
    this.userName,
    this.personality = const [],
    this.voiceId = 'default',
    this.devices = const ['Phone'],
    this.permissions = OnboardingCopy.defaultPermissions,
    this.ready = false,
  });

  final String step;
  final String variant;
  final String prompt;
  final String? reply;
  final String? proposal;
  final String? error;
  final List<String> alternatives;
  final List<String> steps;
  final int stepIndex;
  final int stepCount;
  final String? assistantName;
  final String? userName;
  final List<String> personality;
  final String voiceId;
  final List<String> devices;
  final Map<String, String> permissions;
  final bool ready;

  String get voiceLabel => OnboardingCopy.voiceLabels[voiceId] ?? 'Clear';

  OnboardingSnapshot copy({
    String? step,
    String? variant,
    String? prompt,
    String? reply,
    String? proposal,
    String? error,
    List<String>? alternatives,
    List<String>? steps,
    int? stepIndex,
    int? stepCount,
    String? assistantName,
    String? userName,
    List<String>? personality,
    String? voiceId,
    List<String>? devices,
    Map<String, String>? permissions,
    bool? ready,
    bool clearError = false,
    bool clearReply = false,
    bool clearUserName = false,
  }) {
    return OnboardingSnapshot(
      step: step ?? this.step,
      variant: variant ?? this.variant,
      prompt: prompt ?? this.prompt,
      reply: clearReply ? null : (reply ?? this.reply),
      proposal: proposal ?? this.proposal,
      error: clearError ? null : (error ?? this.error),
      alternatives: alternatives ?? this.alternatives,
      steps: steps ?? this.steps,
      stepIndex: stepIndex ?? this.stepIndex,
      stepCount: stepCount ?? this.stepCount,
      assistantName: assistantName ?? this.assistantName,
      userName: clearUserName ? null : (userName ?? this.userName),
      personality: personality ?? this.personality,
      voiceId: voiceId ?? this.voiceId,
      devices: devices ?? this.devices,
      permissions: permissions ?? this.permissions,
      ready: ready ?? this.ready,
    );
  }
}

class DemoOnboarding {
  OnboardingSnapshot snapshot = OnboardingSnapshot(
    step: 'welcome',
    variant: 'full',
    prompt: OnboardingCopy.welcome,
    steps: OnboardingCopy.stepsFor('full'),
    stepIndex: 0,
    stepCount: OnboardingCopy.stepCount('full'),
  );

  final List<String> _rejected = [];

  void chooseVariant(String variant) {
    final steps = OnboardingCopy.stepsFor(variant);
    snapshot = snapshot.copy(
      variant: variant,
      steps: steps,
      stepCount: OnboardingCopy.stepCount(variant),
      clearError: true,
    );
    _go('personality');
  }

  void quickSetup() {
    const personality = ['Friendly'];
    final name = _offer(personality);
    snapshot = OnboardingSnapshot(
      step: 'summary',
      variant: 'quick',
      prompt: OnboardingCopy.summary,
      reply: OnboardingCopy.summary,
      steps: OnboardingCopy.stepsFor('quick'),
      stepIndex: 0,
      stepCount: 1,
      proposal: name,
      assistantName: name,
      personality: personality,
      voiceId: 'default',
      devices: const ['Phone'],
      permissions: OnboardingCopy.defaultPermissions,
    );
  }

  void back() {
    final steps = snapshot.steps;
    final index = steps.indexOf(snapshot.step);
    if (index <= 0 || snapshot.ready) {
      return;
    }
    _go(steps[index - 1], clearReply: true);
  }

  void togglePersonality(String name) {
    final current = [...snapshot.personality];
    if (current.contains(name)) {
      current.remove(name);
    } else {
      current.add(name);
    }
    snapshot = snapshot.copy(personality: current, clearError: true);
  }

  void continuePersonality() {
    if (snapshot.step != 'personality') {
      return;
    }
    if (snapshot.personality.isEmpty) {
      snapshot = snapshot.copy(error: 'Pick a style from the list.');
      return;
    }
    _rejected.clear();
    final name = _offer(snapshot.personality);
    snapshot = snapshot.copy(proposal: name, assistantName: snapshot.assistantName);
    _go('ai_name_proposal');
  }

  void chooseAnother() {
    if (snapshot.step != 'ai_name_proposal' && snapshot.step != 'name_confirm') {
      return;
    }
    final current = snapshot.proposal;
    if (current != null && !_rejected.contains(current)) {
      _rejected.add(current);
    }
    final name = _offer(snapshot.personality, previous: current, rejected: _rejected);
    snapshot = snapshot.copy(proposal: name, clearError: true, clearReply: true);
    _go('ai_name_proposal', reply: OnboardingCopy.proposal(name));
  }

  void useProposed() {
    if (snapshot.proposal == null) {
      return;
    }
    _go('name_confirm');
  }

  void submitUtterance(String raw) {
    final text = raw.trim();
    if (snapshot.step == 'user_name') {
      setUserName(text);
      return;
    }
    if (snapshot.step != 'ai_name_proposal' && snapshot.step != 'name_confirm') {
      snapshot = snapshot.copy(error: 'This step needs a button. Voice for every step comes later.');
      return;
    }
    if (OnboardingCopy.another.hasMatch(text)) {
      chooseAnother();
      return;
    }
    final itIs = OnboardingCopy.itIs.firstMatch(text);
    if (itIs != null) {
      _confirmName(itIs.group(1) ?? '');
      return;
    }
    if (OnboardingCopy.yes.hasMatch(text)) {
      if (snapshot.step == 'ai_name_proposal') {
        useProposed();
      } else {
        _confirmName(snapshot.proposal ?? '');
      }
      return;
    }
    _stageTypedName(text);
  }

  void confirmProposed() {
    _confirmName(snapshot.proposal ?? '');
  }

  void setUserName(String raw) {
    if (snapshot.step != 'user_name') {
      return;
    }
    final name = OnboardingCopy.normalizePerson(raw);
    if (name == null) {
      snapshot = snapshot.copy(
        error: 'Use 2–20 letters. No emoji or links.',
        clearReply: true,
      );
      return;
    }
    final assistant = snapshot.assistantName ?? snapshot.proposal ?? 'your assistant';
    final steps = snapshot.steps;
    final next = steps[steps.indexOf('user_name') + 1];
    snapshot = snapshot.copy(userName: name);
    _go(next, reply: OnboardingCopy.introduced(name, assistant));
  }

  void setVoice(String id) {
    if (!OnboardingCopy.voiceLabels.containsKey(id)) {
      return;
    }
    snapshot = snapshot.copy(voiceId: id, clearError: true);
    _go('devices');
  }

  void toggleDevice(String name) {
    final next = [...snapshot.devices];
    if (next.contains(name)) {
      next.remove(name);
    } else {
      next.add(name);
    }
    snapshot = snapshot.copy(devices: next, clearError: true);
  }

  void continueDevices() {
    _go('permissions');
  }

  void setPermission(String key, String level) {
    final next = Map<String, String>.from(snapshot.permissions);
    next[key] = level;
    snapshot = snapshot.copy(permissions: next, clearError: true);
  }

  void continuePermissions() {
    _go('summary');
  }

  void finish() {
    final name = snapshot.assistantName;
    if (name == null || name.isEmpty) {
      snapshot = snapshot.copy(error: 'Choose an assistant name before finishing.');
      return;
    }
    snapshot = snapshot.copy(
      step: 'ready',
      ready: true,
      prompt: OnboardingCopy.ready(name),
      reply: OnboardingCopy.ready(name),
      stepIndex: snapshot.stepCount,
      clearError: true,
    );
  }

  void _confirmName(String raw) {
    final name = OnboardingCopy.normalizeAssistant(raw);
    if (name == null) {
      snapshot = snapshot.copy(
        error: 'Names need 2–20 letters. No emoji or links.',
        alternatives: const [],
        clearReply: true,
      );
      return;
    }
    if (OnboardingCopy.isBlocked(name)) {
      snapshot = snapshot.copy(
        error: '$name is too close to another product\'s name. I can be Aria, Kai, or Luna instead.',
        alternatives: const ['Aria', 'Kai', 'Luna'],
        clearReply: true,
      );
      return;
    }
    final steps = snapshot.steps;
    final next = steps[steps.indexOf('user_name')];
    snapshot = snapshot.copy(proposal: name, assistantName: name);
    _go(next, reply: OnboardingCopy.nameAccepted(name));
  }

  void _stageTypedName(String raw) {
    final name = OnboardingCopy.normalizeAssistant(raw);
    if (name == null) {
      snapshot = snapshot.copy(error: 'Names need 2–20 letters. No emoji or links.');
      return;
    }
    if (OnboardingCopy.isBlocked(name)) {
      snapshot = snapshot.copy(
        error: '$name is too close to another product\'s name. I can be Aria, Kai, or Luna instead.',
        alternatives: const ['Aria', 'Kai', 'Luna'],
      );
      return;
    }
    snapshot = snapshot.copy(proposal: name, clearError: true);
    _go('name_confirm');
  }

  void _go(String step, {String? reply, bool clearReply = false}) {
    final steps = snapshot.steps.where((item) => item != 'ready').toList();
    final index = step == 'ready' ? steps.length : steps.indexOf(step);
    final name = snapshot.assistantName ?? snapshot.proposal;
    snapshot = snapshot.copy(
      step: step,
      stepIndex: index < 0 ? 0 : index,
      prompt: OnboardingCopy.promptFor(step, name: name),
      reply: reply,
      clearReply: clearReply && reply == null,
      clearError: true,
      ready: step == 'ready',
    );
  }

  String _offer(List<String> personality, {String? previous, List<String> rejected = const []}) {
    final preferred = <String>[
      if (personality.contains('Futuristic')) ...['Nova', 'Neo', 'Echo'],
      if (personality.contains('Friendly')) ...['Buddy', 'Max', 'Leo'],
      if (personality.contains('Professional')) ...['Atlas', 'Orion', 'Alex'],
      if (personality.contains('Executive')) 'Orion',
      'Aria',
      'Kai',
      'Luna',
      'Ava',
      'Friday',
      'Jarvis',
      'Jerry',
      'Alex',
    ];
    final skipped = rejected.map((item) => item.toLowerCase()).toSet();
    for (final name in preferred) {
      if (skipped.contains(name.toLowerCase())) {
        continue;
      }
      if (previous != null && previous.toLowerCase() == name.toLowerCase()) {
        continue;
      }
      if (OnboardingCopy.isBlocked(name)) {
        continue;
      }
      return name;
    }
    return 'Aria';
  }
}
