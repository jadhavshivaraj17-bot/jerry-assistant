/// Words that must not run while the phone is locked. The wake name itself is not one of them.
const sensitiveWakeWords = [
  'post',
  'apply',
  'call',
  'buy',
  'purchase',
  'pay',
  'delete',
  'reset',
  'forget',
  'send',
  'email',
  'record',
  'transfer',
  'order',
  'auto',
];

bool commandNeedsUnlock(String command) {
  final text = command.toLowerCase();
  for (final word in sensitiveWakeWords) {
    if (RegExp('\\b$word\\b').hasMatch(text)) {
      return true;
    }
  }
  return false;
}

class WakePlan {
  const WakePlan({
    required this.speech,
    required this.run,
    required this.needsUnlock,
    required this.listenAgain,
  });

  final String speech;
  final bool run;
  final bool needsUnlock;
  final bool listenAgain;
}

const defaultWakeGreeting = 'Hi sir, how are you? What can I do for you?';

/// On-screen greeting. The default line picks up the time of day. A custom line is kept as written.
String homeGreeting(DateTime now, {String greeting = defaultWakeGreeting}) {
  if (greeting != defaultWakeGreeting) {
    return greeting;
  }
  final time = now.hour < 12
      ? 'Good morning.'
      : now.hour < 17
      ? 'Good afternoon.'
      : 'Good evening.';
  return '$time $greeting';
}

const missingAiKeySpeech =
    'No AI key is configured. Open Settings, then Studio, and add a Gemini key. OpenRouter free models are the fallback.';

/// Bare wake name: speak the greeting and listen. A normal request runs and is spoken.
/// A sensitive request on a locked phone is spoken as a refusal and is not run.
WakePlan planWakeAnswer(
  String command, {
  required bool locked,
  String greeting = defaultWakeGreeting,
}) {
  if (command.trim().isEmpty) {
    return WakePlan(
      speech: greeting,
      run: false,
      needsUnlock: false,
      listenAgain: true,
    );
  }
  if (locked && commandNeedsUnlock(command)) {
    return const WakePlan(
      speech: "Unlock to confirm that. I won't do it until you do.",
      run: false,
      needsUnlock: true,
      listenAgain: false,
    );
  }
  return WakePlan(
    speech: '',
    run: true,
    needsUnlock: false,
    listenAgain: false,
  );
}

abstract class DeviceLock {
  Future<bool> isLocked();

  Future<void> requestUnlock();
}

class UnlockedDevice implements DeviceLock {
  @override
  Future<bool> isLocked() async => false;

  @override
  Future<void> requestUnlock() async {}
}

class ScriptedLock implements DeviceLock {
  ScriptedLock({this.locked = false});

  bool locked;
  var unlocks = 0;

  @override
  Future<bool> isLocked() async => locked;

  @override
  Future<void> requestUnlock() async {
    unlocks += 1;
  }
}
