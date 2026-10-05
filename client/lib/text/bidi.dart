// Display direction for a name, and isolation so an Arabic name
// inside an English sentence does not reverse the sentence.

final RegExp _letter = RegExp(r'\p{L}', unicode: true);

String textDirectionFor(String? value) {
  final text = value ?? '';
  for (final rune in text.runes) {
    final bidi = _bidiClass(rune);
    if (bidi == 'R' || bidi == 'AL' || bidi == 'AN') {
      return 'rtl';
    }
    if (bidi == 'L') {
      return 'ltr';
    }
  }
  return 'ltr';
}

String isolateName(String value) {
  if (value.isEmpty) {
    return value;
  }
  final mark = textDirectionFor(value) == 'rtl' ? '\u2067' : '\u2066';
  return '$mark$value\u2069';
}

String _bidiClass(int rune) {
  if ((rune >= 0x660 && rune <= 0x669) || (rune >= 0x6F0 && rune <= 0x6F9)) {
    return 'AN';
  }
  if ((rune >= 0x590 && rune <= 0x8FF) || (rune >= 0xFB1D && rune <= 0xFDFF) || (rune >= 0xFE70 && rune <= 0xFEFF)) {
    return 'AL';
  }
  if (_letter.hasMatch(String.fromCharCode(rune))) {
    return 'L';
  }
  return 'ON';
}
