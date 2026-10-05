class InstalledVoice {
  const InstalledVoice(this.name, {this.locale = ''});

  final String name;
  final String locale;
}

/// Clear, Warm, and Bright map onto the closest installed voice. A missing
/// match falls back to the platform default.
const voiceHints = {
  'default': ['Samantha', 'Google US English', 'Microsoft Aria', 'Microsoft Zira'],
  'warm': ['Daniel', 'Google UK English Male', 'Microsoft Guy'],
  'bright': ['Karen', 'Google US English', 'Microsoft Zira'],
  'male': ['Microsoft David', 'Microsoft Mark', 'Microsoft Guy', 'Daniel', 'Alex', 'Google UK English Male', 'en-gb-x-rjs', 'en-us-x-iom'],
};

String? matchInstalledVoice(String voiceId, List<InstalledVoice> voices) {
  final hints = voiceHints[voiceId] ?? voiceHints['default']!;
  for (final hint in hints) {
    final folded = hint.toLowerCase();
    for (final voice in voices) {
      if (voice.name.toLowerCase().contains(folded)) {
        return voice.name;
      }
    }
  }
  return null;
}
