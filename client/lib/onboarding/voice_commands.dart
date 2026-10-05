import 'controller.dart';
import 'onboarding_copy.dart';

class SpokenOutcome {
  const SpokenOutcome({required this.handled, this.speak});

  final bool handled;
  final String? speak;
}

/// One spoken line on the current setup step. The full path can be finished this way.
SpokenOutcome applySpoken(DemoOnboarding setup, String raw) {
  final text = raw.trim();
  if (text.isEmpty) {
    return const SpokenOutcome(handled: false);
  }
  final lower = text.toLowerCase().replaceAll(RegExp(r'[.!?]+$'), '').trim();
  final step = setup.snapshot.step;
  switch (step) {
    case 'welcome':
      return _welcome(setup, lower);
    case 'personality':
      return _personality(setup, lower);
    case 'ai_name_proposal':
    case 'name_confirm':
      setup.submitUtterance(text);
      return const SpokenOutcome(handled: true);
    case 'user_name':
      return _userName(setup, text, lower);
    case 'voice':
      return _voice(setup, text, lower);
    case 'devices':
      return _devices(setup, lower);
    case 'permissions':
      return _permissions(setup, lower);
    case 'summary':
      return _summary(setup, lower);
    case 'ready':
      return SpokenOutcome(handled: lower == 'go to home' || lower == 'go home');
    default:
      return const SpokenOutcome(handled: false);
  }
}

SpokenOutcome _welcome(DemoOnboarding setup, String lower) {
  if (lower == 'on my own machine' || lower == 'my own machine' || lower == 'self hosted') {
    setup.chooseRelay('self_hosted');
    return const SpokenOutcome(handled: true);
  }
  if (lower == 'jerry cloud' || lower == 'the jerry cloud' || lower == 'cloud') {
    setup.chooseRelay('hosted');
    return const SpokenOutcome(handled: true);
  }
  if (lower == 'quick setup') {
    setup.quickSetup();
    return const SpokenOutcome(handled: true);
  }
  if (lower == 'set up step by step' || lower == 'step by step') {
    setup.chooseVariant('full');
    return const SpokenOutcome(handled: true);
  }
  if (lower == 'shorter setup' || lower == 'shorter') {
    setup.chooseVariant('commercial');
    return const SpokenOutcome(handled: true);
  }
  return const SpokenOutcome(handled: false);
}

SpokenOutcome _personality(DemoOnboarding setup, String lower) {
  if (_isContinue(lower)) {
    setup.continuePersonality();
    return const SpokenOutcome(handled: true);
  }
  for (final name in OnboardingCopy.personalities) {
    if (lower == name.toLowerCase()) {
      setup.togglePersonality(name);
      return const SpokenOutcome(handled: true);
    }
  }
  return const SpokenOutcome(handled: false);
}

SpokenOutcome _userName(DemoOnboarding setup, String text, String lower) {
  if (lower == 'skip' || lower == 'skip for now') {
    setup.skipUserName();
    return const SpokenOutcome(handled: true);
  }
  final callMe = RegExp(r'^call me\s+(.+)$', caseSensitive: false).firstMatch(text.trim());
  setup.setUserName(callMe?.group(1) ?? text);
  return const SpokenOutcome(handled: true);
}

SpokenOutcome _voice(DemoOnboarding setup, String text, String lower) {
  if (lower == 'say it again') {
    return SpokenOutcome(handled: true, speak: setup.sayItAgain());
  }
  if (lower == "that's wrong" || lower == 'thats wrong') {
    setup.thatsWrong();
    return const SpokenOutcome(handled: true);
  }
  if (setup.snapshot.pronunciationPrompt != null) {
    setup.savePronunciation(text);
    return const SpokenOutcome(handled: true);
  }
  if (OnboardingCopy.voiceLabels.entries.any((entry) => entry.value.toLowerCase() == lower)) {
    final id = OnboardingCopy.voiceLabels.entries.firstWhere((entry) => entry.value.toLowerCase() == lower).key;
    setup.selectVoice(id);
    return const SpokenOutcome(handled: true);
  }
  if (lower == 'hey name' || lower == 'hey my name') {
    setup.setWakeStyle('hey_name');
    return const SpokenOutcome(handled: true);
  }
  if (lower == 'name only' || lower == 'just the name') {
    setup.setWakeStyle('name_only');
    return const SpokenOutcome(handled: true);
  }
  final custom = RegExp(r'^wake phrase\s+(.+)$', caseSensitive: false).firstMatch(text.trim());
  if (custom != null) {
    setup.setCustomWake(custom.group(1)!.trim());
    return const SpokenOutcome(handled: true);
  }
  if (_isContinue(lower)) {
    setup.continueVoice();
    return const SpokenOutcome(handled: true);
  }
  return const SpokenOutcome(handled: false);
}

SpokenOutcome _devices(DemoOnboarding setup, String lower) {
  if (_isContinue(lower)) {
    setup.continueDevices();
    return const SpokenOutcome(handled: true);
  }
  if (lower == 'phone' || lower == 'laptop') {
    setup.toggleDevice(lower == 'phone' ? 'Phone' : 'Laptop');
    return const SpokenOutcome(handled: true);
  }
  return const SpokenOutcome(handled: false);
}

SpokenOutcome _permissions(DemoOnboarding setup, String lower) {
  if (_isContinue(lower)) {
    setup.continuePermissions();
    return const SpokenOutcome(handled: true);
  }
  final match = RegExp(r'^(microphone|notifications|files|messages)\s+(later|ask|confirm|allow|deny)$').firstMatch(lower);
  if (match != null) {
    setup.setPermission(match.group(1)!, match.group(2)!);
    return const SpokenOutcome(handled: true);
  }
  return const SpokenOutcome(handled: false);
}

SpokenOutcome _summary(DemoOnboarding setup, String lower) {
  if (lower == 'on this device') {
    setup.chooseModelRoute('device');
    return const SpokenOutcome(handled: true);
  }
  if (lower == 'through the relay') {
    setup.chooseModelRoute('relay');
    return const SpokenOutcome(handled: true);
  }
  if (lower == 'not now') {
    setup.skipModel();
    return const SpokenOutcome(handled: true);
  }
  if (lower == 'looks right' || lower == 'that looks right') {
    setup.finish();
    return const SpokenOutcome(handled: true);
  }
  return const SpokenOutcome(handled: false);
}

bool _isContinue(String lower) => lower == 'continue' || lower == 'next' || lower == 'go on';
