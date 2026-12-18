import '../product.dart';
import '../studio/router.dart';
import 'onboarding_copy.dart';
import 'wake_check.dart';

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
    this.voiceChosen = false,
    this.ttsEngine = 'device',
    this.cloudVoice = '',
    this.speed = 1.0,
    this.pitch = 1.0,
    this.tone = 'warm',
    this.formality = 'medium',
    this.humor = 'medium',
    this.responseLength = 'medium',
    this.wakeStyle = 'hey_name',
    this.wakePhrase,
    this.customWake = '',
    this.acceptRisk = false,
    this.pronunciation,
    this.wakeWarning,
    this.spokenLine,
    this.pronunciationPrompt,
    this.devices = const ['Phone'],
    this.permissions = OnboardingCopy.defaultPermissions,
    this.ready = false,
    this.relayMode,
    this.relayUrl,
    this.modelChoice,
    this.modelBaseUrl,
    this.modelName,
    this.modelRoute,
    this.briefingAsked = false,
    this.briefingSpoken = false,
    this.briefingTime,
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
  final bool voiceChosen;
  final String ttsEngine;
  final String cloudVoice;
  final double speed;
  final double pitch;
  final String tone;
  final String formality;
  final String humor;
  final String responseLength;
  final String wakeStyle;
  final String? wakePhrase;
  final String customWake;
  final bool acceptRisk;
  final String? pronunciation;
  final String? wakeWarning;
  final String? spokenLine;
  final String? pronunciationPrompt;
  final List<String> devices;
  final Map<String, String> permissions;
  final bool ready;
  final String? relayMode;
  final String? relayUrl;
  final String? modelChoice;
  final String? modelBaseUrl;
  final String? modelName;
  final String? modelRoute;
  final bool briefingAsked;
  final bool briefingSpoken;
  final String? briefingTime;

  String get voiceLabel => OnboardingCopy.voiceLabels[voiceId] ?? 'Clear';

  String get spokenName {
    final override = pronunciation;
    if (override != null && override.isNotEmpty) {
      return override;
    }
    return assistantName ?? 'your assistant';
  }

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
    bool? voiceChosen,
    String? ttsEngine,
    String? cloudVoice,
    double? speed,
    double? pitch,
    String? tone,
    String? formality,
    String? humor,
    String? responseLength,
    String? wakeStyle,
    String? wakePhrase,
    String? customWake,
    bool? acceptRisk,
    String? pronunciation,
    String? wakeWarning,
    String? spokenLine,
    String? pronunciationPrompt,
    List<String>? devices,
    Map<String, String>? permissions,
    bool? ready,
    String? relayMode,
    String? relayUrl,
    String? modelChoice,
    String? modelBaseUrl,
    String? modelName,
    String? modelRoute,
    bool? briefingAsked,
    bool? briefingSpoken,
    String? briefingTime,
    bool clearBriefingTime = false,
    bool clearError = false,
    bool clearReply = false,
    bool clearUserName = false,
    bool clearSpoken = false,
    bool clearPronunciationPrompt = false,
    bool clearWakeWarning = false,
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
      voiceChosen: voiceChosen ?? this.voiceChosen,
      ttsEngine: ttsEngine ?? this.ttsEngine,
      cloudVoice: cloudVoice ?? this.cloudVoice,
      speed: speed ?? this.speed,
      pitch: pitch ?? this.pitch,
      tone: tone ?? this.tone,
      formality: formality ?? this.formality,
      humor: humor ?? this.humor,
      responseLength: responseLength ?? this.responseLength,
      wakeStyle: wakeStyle ?? this.wakeStyle,
      wakePhrase: wakePhrase ?? this.wakePhrase,
      customWake: customWake ?? this.customWake,
      acceptRisk: acceptRisk ?? this.acceptRisk,
      pronunciation: pronunciation ?? this.pronunciation,
      wakeWarning: clearWakeWarning ? null : (wakeWarning ?? this.wakeWarning),
      spokenLine: clearSpoken ? null : (spokenLine ?? this.spokenLine),
      pronunciationPrompt: clearPronunciationPrompt ? null : (pronunciationPrompt ?? this.pronunciationPrompt),
      devices: devices ?? this.devices,
      permissions: permissions ?? this.permissions,
      ready: ready ?? this.ready,
      relayMode: relayMode ?? this.relayMode,
      relayUrl: relayUrl ?? this.relayUrl,
      modelChoice: modelChoice ?? this.modelChoice,
      modelBaseUrl: modelBaseUrl ?? this.modelBaseUrl,
      modelName: modelName ?? this.modelName,
      modelRoute: modelRoute ?? this.modelRoute,
      briefingAsked: briefingAsked ?? this.briefingAsked,
      briefingSpoken: briefingSpoken ?? this.briefingSpoken,
      briefingTime: clearBriefingTime ? null : (briefingTime ?? this.briefingTime),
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
    final steps = OnboardingCopy.stepsFor('quick');
    snapshot = OnboardingSnapshot(
      step: 'user_name',
      variant: 'quick',
      prompt: OnboardingCopy.userName,
      reply: OnboardingCopy.userName,
      steps: steps,
      stepIndex: 0,
      stepCount: OnboardingCopy.stepCount('quick'),
      proposal: name,
      assistantName: name,
      personality: personality,
      voiceId: 'default',
      devices: const ['Phone'],
      permissions: OnboardingCopy.defaultPermissions,
      wakeStyle: 'hey_name',
      wakePhrase: 'Hey $name',
      relayMode: snapshot.relayMode,
      relayUrl: snapshot.relayUrl,
    );
  }

  /// One question after this: sign in. Wake, voice, relay, and the model names are filled in.
  void personalSetup() {
    const personality = ['Friendly'];
    final steps = OnboardingCopy.stepsFor('personal');
    snapshot = OnboardingSnapshot(
      step: 'personal',
      variant: 'personal',
      prompt: 'Sign in to pair this phone with the relay on your laptop.',
      reply: 'Hi Jerry is ready after you allow the microphone.',
      steps: steps,
      stepIndex: 0,
      stepCount: OnboardingCopy.stepCount('personal'),
      proposal: 'Jerry',
      assistantName: 'Jerry',
      personality: personality,
      voiceId: 'male',
      voiceChosen: true,
      ttsEngine: 'device',
      devices: const ['Phone'],
      permissions: const {
        'microphone': 'ask',
        'notifications': 'ask',
        'files': 'ask',
        'messages': 'confirm',
      },
      wakeStyle: 'hey_name',
      wakePhrase: 'Hey Jerry',
      relayMode: 'self_hosted',
      relayUrl: selfHostedRelayUrl,
      modelChoice: 'skipped',
      modelBaseUrl: providerBaseDefaults['gemini'],
      modelName: modelDefaults['gemini'],
      modelRoute: 'device',
    );
  }

  void chooseBriefing({required bool spoken, String? time}) {
    snapshot = snapshot.copy(
      briefingAsked: true,
      briefingSpoken: spoken,
      briefingTime: time,
      clearBriefingTime: !spoken,
      clearError: true,
    );
  }

  void chooseRelay(String mode) {
    final hosted = mode == 'hosted';
    snapshot = snapshot.copy(
      relayMode: hosted ? 'hosted' : 'self_hosted',
      relayUrl: hosted ? hostedRelayUrl : selfHostedRelayUrl,
      clearError: true,
    );
  }

  /// Phone installs need the laptop's LAN address. 127.0.0.1 is only the phone itself.
  void setSelfHostedUrl(String url) {
    final trimmed = url.trim();
    if (!trimmed.startsWith('http://') && !trimmed.startsWith('https://')) {
      return;
    }
    snapshot = snapshot.copy(relayMode: 'self_hosted', relayUrl: trimmed, clearError: true);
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
        error: 'Names need to be 2–60 characters. No emoji or links.',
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

  void skipUserName() {
    if (snapshot.step != 'user_name') {
      return;
    }
    final steps = snapshot.steps;
    final next = steps[steps.indexOf('user_name') + 1];
    _go(next);
  }

  void selectVoice(String id) {
    if (!OnboardingCopy.voiceLabels.containsKey(id)) {
      return;
    }
    snapshot = snapshot.copy(voiceId: id, voiceChosen: true, ttsEngine: 'device', clearError: true);
  }

  void selectCloudVoice(String engine, String voice) {
    if (engine != 'kokoro' && engine != 'piper' && engine != 'system') {
      return;
    }
    snapshot = snapshot.copy(ttsEngine: engine, cloudVoice: voice, voiceChosen: true, clearError: true);
  }

  void setSpeed(double value) {
    snapshot = snapshot.copy(speed: value.clamp(0.8, 1.2), clearError: true);
  }

  void setPitch(double value) {
    snapshot = snapshot.copy(pitch: value.clamp(0.8, 1.2), clearError: true);
  }

  void setTone(String value) {
    snapshot = snapshot.copy(tone: value, clearError: true);
  }

  void setFormality(String value) {
    snapshot = snapshot.copy(formality: value, clearError: true);
  }

  void setHumor(String value) {
    snapshot = snapshot.copy(humor: value, clearError: true);
  }

  void setResponseLength(String value) {
    snapshot = snapshot.copy(responseLength: value, clearError: true);
  }

  void setWakeStyle(String style) {
    if (style != 'hey_name' && style != 'name_only' && style != 'custom') {
      return;
    }
    snapshot = snapshot.copy(wakeStyle: style, acceptRisk: false, clearError: true, clearWakeWarning: true);
  }

  void setCustomWake(String phrase) {
    snapshot = snapshot.copy(
      wakeStyle: 'custom',
      customWake: phrase,
      acceptRisk: false,
      clearError: true,
      clearWakeWarning: true,
    );
  }

  void acceptWakeRisk() {
    final verdict = WakeCheck.assess(currentWake());
    if (verdict.blocked) {
      snapshot = snapshot.copy(error: verdict.message, wakeWarning: verdict.message);
      return;
    }
    snapshot = snapshot.copy(acceptRisk: true, wakeWarning: verdict.message, clearError: true);
  }

  String currentWake() {
    final name = snapshot.assistantName ?? '';
    if (snapshot.wakeStyle == 'name_only') {
      return name;
    }
    if (snapshot.wakeStyle == 'custom') {
      return snapshot.customWake.trim();
    }
    return name.isEmpty ? '' : 'Hey $name';
  }

  void continueVoice() {
    if (snapshot.step != 'voice') {
      return;
    }
    final phrase = currentWake();
    final verdict = WakeCheck.assess(phrase);
    if (verdict.blocked || (!verdict.ok && !snapshot.acceptRisk)) {
      snapshot = snapshot.copy(error: verdict.message, wakeWarning: verdict.message);
      return;
    }
    snapshot = snapshot.copy(wakePhrase: verdict.phrase, clearError: true, clearWakeWarning: true);
    _go('devices');
  }

  String previewLine() {
    return OnboardingCopy.previewSentence(
      spokenName: snapshot.spokenName,
      userName: snapshot.userName,
      tone: snapshot.tone,
      formality: snapshot.formality,
      humor: snapshot.humor,
      length: snapshot.responseLength,
    );
  }

  String playPreview() {
    final line = previewLine();
    snapshot = snapshot.copy(spokenLine: line, clearPronunciationPrompt: true, clearError: true);
    return line;
  }

  String sayItAgain() {
    final line = playPreview();
    return line;
  }

  void thatsWrong() {
    snapshot = snapshot.copy(
      pronunciationPrompt: 'How should I say it?',
      clearSpoken: true,
      clearError: true,
    );
  }

  void savePronunciation(String raw) {
    final name = OnboardingCopy.normalizePronunciation(raw);
    if (name == null) {
      snapshot = snapshot.copy(error: 'Pronunciations need 2–40 letters. No emoji or links.');
      return;
    }
    snapshot = snapshot.copy(pronunciation: name, clearError: true);
    playPreview();
  }

  void addDevice(String name) {
    final trimmed = name.trim();
    if (trimmed.isEmpty || trimmed.length > 80) {
      snapshot = snapshot.copy(error: 'Name this device in 80 characters or fewer.');
      return;
    }
    if (snapshot.devices.contains(trimmed)) {
      snapshot = snapshot.copy(clearError: true);
      return;
    }
    snapshot = snapshot.copy(devices: [...snapshot.devices, trimmed], clearError: true);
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

  void skipModel() {
    snapshot = snapshot.copy(modelChoice: 'skipped', clearError: true);
  }

  void chooseModelRoute(String route) {
    if (route != 'device' && route != 'relay') {
      return;
    }
    snapshot = snapshot.copy(modelRoute: route, clearError: true);
  }

  void connectModel(String baseUrl, String modelName, {String? route}) {
    snapshot = snapshot.copy(
      modelChoice: 'connected',
      modelBaseUrl: baseUrl.trim(),
      modelName: modelName.trim(),
      modelRoute: route ?? snapshot.modelRoute,
      clearError: true,
    );
  }

  void finish() {
    if (snapshot.relayMode == null || snapshot.relayUrl == null) {
      snapshot = snapshot.copy(error: 'Choose the JERRY cloud or a relay on your own machine before finishing.');
      return;
    }
    if (snapshot.modelChoice == null) {
      snapshot = snapshot.copy(error: "Choose a language model, or tap Not now, before finishing.");
      return;
    }
    if (snapshot.modelChoice == 'connected' && snapshot.modelRoute != 'device' && snapshot.modelRoute != 'relay') {
      snapshot = snapshot.copy(error: 'Choose on this device or through the relay before finishing.');
      return;
    }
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
    final chosen = snapshot.voiceChosen;
    final jerry = name.toLowerCase() == 'jerry';
    snapshot = snapshot.copy(
      proposal: name,
      assistantName: name,
      wakeStyle: 'hey_name',
      wakePhrase: 'Hey $name',
      acceptRisk: false,
      voiceId: chosen ? snapshot.voiceId : (jerry ? 'male' : 'default'),
      ttsEngine: chosen ? snapshot.ttsEngine : 'device',
      cloudVoice: chosen ? snapshot.cloudVoice : '',
    );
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
