class OnboardingCopy {
  static const welcome =
      "Welcome to JERRY. The assistant's name is one you choose together — it is not preset.";
  static const personality = 'Which style should I use? You can pick more than one.';
  static const userName = 'What would you like me to call you?';
  static const voice =
      'Choose how I sound and how you wake me. Play a preview, and tell me if I say the name wrong.';
  static const devices = 'Which of your devices should use this assistant?';
  static const permissions = 'Choose what I may do. You can change these later.';
  static const summary = "Here's the setup we'll keep.";

  static const personalities = [
    'Professional',
    'Friendly',
    'Executive',
    'Energetic',
    'Calm',
    'Futuristic',
    'Humorous',
    'Minimal',
    'Highly proactive',
  ];

  static const voiceLabels = {
    'default': 'Clear',
    'warm': 'Warm',
    'bright': 'Bright',
    'male': 'Male',
  };

  static bool namedJerry(String? name) => (name ?? '').trim().toLowerCase() == 'jerry';

  /// The voice step still asks. Jerry is the only name that starts on the male voice, and he/him is used for him.
  static String voicePrompt(String? name) {
    if (namedJerry(name)) {
      return 'Choose how I sound and how you wake me. Jerry uses he/him. A male voice is selected, and you can pick another. Play a preview, and tell me if I say the name wrong.';
    }
    return voice;
  }

  static const defaultPermissions = {
    'microphone': 'later',
    'notifications': 'ask',
    'files': 'ask',
    'messages': 'confirm',
  };

  static const blocked = {
    'alexa',
    'siri',
    'cortana',
    'bixby',
    'google',
    'chatgpt',
    'claude',
    'gemini',
    'copilot',
  };

  static final itIs = RegExp(r'^(.+?)\s+it is\.?$', caseSensitive: false);
  static final yes = RegExp(r'^(yes|yeah|yep|sure|ok|okay|that works|sounds good)\.?$', caseSensitive: false);
  static final another = RegExp(
    r'^(choose another|another name|another|try again|something else)\.?$',
    caseSensitive: false,
  );

  static String proposal(String name) => 'How about $name?';
  static String confirm(String name) => 'Would you like me to be $name?';
  static String nameAccepted(String name) => '$name it is.';
  static String introduced(String user, String name) =>
      "Nice to meet you, $user. I'm $name. Let's get things done.";
  static String ready(String name) => "You're set. From now on, I'm $name.";

  static List<String> stepsFor(String variant) {
    const full = [
      'welcome',
      'personality',
      'ai_name_proposal',
      'name_confirm',
      'user_name',
      'voice',
      'devices',
      'permissions',
      'summary',
      'ready',
    ];
    const commercial = [
      'welcome',
      'personality',
      'ai_name_proposal',
      'name_confirm',
      'user_name',
      'permissions',
      'summary',
      'ready',
    ];
    if (variant == 'commercial') {
      return commercial;
    }
    if (variant == 'quick') {
      return const ['user_name', 'summary', 'ready'];
    }
    if (variant == 'personal') {
      return const ['personal', 'ready'];
    }
    return full;
  }

  static int stepCount(String variant) => stepsFor(variant).where((step) => step != 'ready').length;

  static String promptFor(String step, {String? name}) {
    switch (step) {
      case 'welcome':
        return welcome;
      case 'personal':
        return 'Sign in to pair this phone with the relay on your laptop.';
      case 'personality':
        return personality;
      case 'ai_name_proposal':
        return proposal(name ?? 'a name');
      case 'name_confirm':
        return confirm(name ?? 'that');
      case 'user_name':
        return userName;
      case 'voice':
        return voicePrompt(name);
      case 'devices':
        return devices;
      case 'permissions':
        return permissions;
      case 'summary':
        return summary;
      case 'ready':
        return ready(name ?? 'your assistant');
      default:
        return '';
    }
  }

  static bool isBlocked(String name) {
    final compact = name.toLowerCase().replaceAll(RegExp(r'[^a-z]'), '');
    return blocked.contains(compact);
  }

  static String? normalizeAssistant(String raw) => _normalize(raw, 20);

  static String? normalizePerson(String raw) => _normalize(raw, 60);

  static String? normalizePronunciation(String raw) => _normalize(raw, 40);

  static String? _normalize(String raw, int maxLength) {
    var name = raw.trim().replaceAll(RegExp(r'\s+'), ' ');
    if (name.length >= 2 && "\"'“”‘".contains(name[0]) && "\"'“”’".contains(name[name.length - 1])) {
      name = name.substring(1, name.length - 1).trim();
    }
    if (RegExp(r'https?://|www\.', caseSensitive: false).hasMatch(name)) {
      return null;
    }
    if (name.length < 2 || name.length > maxLength) {
      return null;
    }
    if (!RegExp(r"^[\p{L}\p{M} \-'’]+$", unicode: true).hasMatch(name)) {
      return null;
    }
    return name;
  }

  static String previewSentence({
    required String spokenName,
    String? userName,
    String tone = 'warm',
    String formality = 'medium',
    String humor = 'medium',
    String length = 'medium',
  }) {
    final user = (userName == null || userName.isEmpty) ? null : userName;
    String text;
    if (length == 'short') {
      text = user == null ? "I'm $spokenName." : 'Hi $user. I\'m $spokenName.';
    } else if (length == 'long') {
      text = user == null
          ? "Hello. I'm $spokenName. Tell me what you need, and I'll keep it straightforward."
          : "Hello $user. I'm $spokenName. Tell me what you need, and I'll keep it straightforward.";
    } else {
      text = user == null
          ? "I'm $spokenName. What should we take care of?"
          : 'Hi $user. I\'m $spokenName. What should we take care of?';
    }
    if (formality == 'high') {
      text = text.replaceAll('Hi ', 'Hello ');
    }
    if (humor == 'high' && length != 'short') {
      if (text.endsWith('.')) {
        text = text.substring(0, text.length - 1);
      }
      text = "$text. I don't take myself too seriously.";
    }
    if (tone == 'direct' && text.startsWith('Hi ')) {
      text = 'Hey ${text.substring(3)}';
    }
    return text;
  }
}
