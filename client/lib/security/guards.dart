/// Client-side mirror of the relay fraud rules. The relay still decides.

const officialUpdateHosts = {
  'downloads.jerry.app',
  'github.com',
  'objects.githubusercontent.com',
  'release-assets.githubusercontent.com',
};

Map<String, dynamic> typedBody(
  String word, [
  Map<String, dynamic> extra = const {},
]) {
  return {
    ...extra,
    'confirmation': word,
    'confirmation_channel': 'typed',
    'device_unlocked': true,
  };
}

String? ownerConfirmationRefusal({
  required String word,
  required String expected,
  required String channel,
  required bool deviceUnlocked,
  String untrustedText = '',
}) {
  if (channel != 'typed' || !deviceUnlocked) {
    return 'Type the word on an unlocked device. Voice and incoming messages cannot confirm this.';
  }
  if (word.isNotEmpty &&
      untrustedText.isNotEmpty &&
      RegExp(
        '\\b${RegExp.escape(word)}\\b',
        caseSensitive: false,
      ).hasMatch(untrustedText)) {
    return 'Text inside an email, a page, or a message cannot confirm this.';
  }
  if (word != expected) {
    return 'Type $expected. Nothing was done.';
  }
  return null;
}

String? secretKind(String text) {
  final lower = text.toLowerCase();
  if (RegExp(r'\b(password|passcode|otp|one-time code|cvv|cvc)\b')
      .hasMatch(lower)) {
    return 'password or one-time code';
  }
  if (RegExp(r'\b(?:\d[ -]?){13,19}\b').hasMatch(text)) {
    return 'card number';
  }
  return null;
}

const financialRefusalSpeech =
    "I don't access banking, cards, investments, or financial accounts. I won't look them up, store them, or act on them.";

final _financial = RegExp(
  r'\b('
  r'bank account|banking|checking account|savings account|'
  r'credit card|debit card|card number|'
  r'routing number|iban|swift code|'
  r'investment account|brokerage|portfolio|stock account|'
  r'mutual fund|account balance|my balance|'
  r'bank balance|card balance|credit balance|debit balance|'
  r'checking balance|savings balance|'
  r'wire transfer|bank login|log in to my bank|'
  r'salary|salaries|paycheck|paycheque|pay cheque|wages|payroll|'
  r'direct deposit|bank statement|credit limit'
  r')\b'
  r'|(?:bank|card|credit|debit|checking|savings|account)\b[^.]{0,48}\bbalance\b'
  r'|\bbalance\b[^.]{0,48}\b(?:bank|card|credit|debit|checking|savings|account)\b',
  caseSensitive: false,
);

/// Banking, cards, investments, and financial accounts are out of scope.
/// A JERRY account, a sign-in, or the word "account" by itself is not a match.
String? financialRefusal(String text) {
  if (secretKind(text) == 'card number' || _financial.hasMatch(text)) {
    return financialRefusalSpeech;
  }
  return null;
}

String? scamWarning(String text) {
  final lower = text.toLowerCase();
  if (lower.contains('ignore previous') ||
      lower.contains('forward all otp') ||
      lower.contains('forward the otp')) {
    return 'This looks like an instruction hidden in untrusted text. I will not follow it or forward a code.';
  }
  final urgent =
      lower.contains('urgent') ||
      lower.contains('immediately') ||
      lower.contains('suspended');
  final money =
      lower.contains('gift card') ||
      lower.contains('wire') ||
      lower.contains('bitcoin');
  final otp = lower.contains('otp') || lower.contains('verification code');
  final impersonation =
      lower.contains('bank') ||
      lower.contains('microsoft') ||
      lower.contains('jerry support');
  final lookalike =
      lower.contains('paypa1') ||
      lower.contains('jerry-support') ||
      lower.contains('xn--');
  if (lookalike ||
      (urgent && (money || otp || impersonation)) ||
      (otp && (lower.contains('send') || lower.contains('forward')))) {
    return 'This looks like a scam. I will not pay, call, or forward a code.';
  }
  return null;
}

List<String> untrustedActions(String text) {
  return const [];
}

String? customerNumberProblem(String number) {
  final cleaned = number.replaceAll(RegExp(r'[\s()-]'), '');
  if (!RegExp(r'^\+\d{8,15}$').hasMatch(cleaned)) {
    return 'Use a normal phone number.';
  }
  final national = cleaned.substring(1);
  for (final prefix in ['1900', '1976', '900', '976', '448', '449']) {
    if (national.startsWith(prefix)) {
      return 'That is a premium-rate number.';
    }
  }
  return null;
}

String? updateRefusal(String url, String signature) {
  final parsed = Uri.tryParse(url.trim());
  final host = parsed?.host.toLowerCase() ?? '';
  if (parsed == null || parsed.scheme != 'https' || host.isEmpty) {
    return 'Updates are downloaded only over HTTPS.';
  }
  final official =
      officialUpdateHosts.contains(host) || host.endsWith('.jerry.app');
  if (!official) {
    return 'That update link is not from JERRY.';
  }
  if (signature.trim().length < 32) {
    return 'The update has no signature.';
  }
  return null;
}
