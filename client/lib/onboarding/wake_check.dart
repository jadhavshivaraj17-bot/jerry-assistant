class WakeVerdict {
  const WakeVerdict({
    required this.ok,
    required this.blocked,
    required this.risk,
    required this.message,
    required this.phrase,
  });

  final bool ok;
  final bool blocked;
  final String risk;
  final String message;
  final String phrase;
}

/// The same quality bar as config/wake.json. Hey Name is the default.
class WakeCheck {
  static const shortLetters = 3;
  static const similarity = 0.8;
  static const blockSimilarity = 0.86;

  static const common = {
    'a', 'the', 'hey', 'hi', 'hello', 'ok', 'okay', 'yes', 'no', 'stop', 'help',
    'what', 'play', 'call', 'please', 'thanks', 'thank', 'you', 'now', 'go', 'up',
    'down', 'on', 'off', 'cancel', 'wait', 'sorry', 'computer', 'phone',
  };

  static const other = [
    'Alexa',
    'Hey Siri',
    'Siri',
    'OK Google',
    'Okay Google',
    'Hey Google',
    'Google',
    'Cortana',
    'Hey Cortana',
    'Bixby',
    'Hey Bixby',
    'Copilot',
    'Hey Copilot',
    'ChatGPT',
    'Hey ChatGPT',
  ];

  static WakeVerdict assess(String raw) {
    final phrase = _normalize(raw);
    if (phrase == null) {
      return const WakeVerdict(
        ok: false,
        blocked: true,
        risk: 'high',
        message: 'Wake phrases can use letters, spaces, apostrophes, and hyphens.',
        phrase: '',
      );
    }
    final token = phrase.toLowerCase().startsWith('hey ') ? phrase.substring(4).trim() : phrase;
    final otherCompact = other.map(_compact).toSet();
    if (otherCompact.contains(_compact(phrase)) || otherCompact.contains(_compact(token)) || _nearBlocked(phrase, token)) {
      return WakeVerdict(
        ok: false,
        blocked: true,
        risk: 'high',
        message: '$phrase belongs to another assistant. I won\'t use it.',
        phrase: phrase,
      );
    }
    if (common.contains(token.toLowerCase()) || common.contains(phrase.toLowerCase())) {
      return WakeVerdict(
        ok: false,
        blocked: true,
        risk: 'high',
        message: '$phrase sounds like an everyday word, so I\'d wake up too often.',
        phrase: phrase,
      );
    }

    var risk = 'low';
    var message = '';
    if (_letters(token) < shortLetters) {
      risk = 'high';
      message = '$token is very short, so it may wake me by accident. A longer Hey phrase is safer, and you can still keep this one.';
    }
    final similar = _closest(token, common, similarity);
    if (similar != null && similar.toLowerCase() != token.toLowerCase()) {
      risk = 'high';
      message = '$token sounds a lot like $similar.';
    }
    final near = _nearOtherName(token);
    if (near != null && risk == 'low') {
      risk = 'medium';
      message = '$token sounds close to $near.';
    }
    var words = phrase.split(' ');
    if (words.isNotEmpty && words.first.toLowerCase() == 'hey') {
      words = words.sublist(1);
    }
    if (words.any((word) => common.contains(word.toLowerCase())) && risk == 'low') {
      risk = 'medium';
      message = 'Part of that phrase is an everyday word, so it may wake me by accident.';
    }
    return WakeVerdict(
      ok: risk != 'high',
      blocked: false,
      risk: risk,
      message: message,
      phrase: phrase,
    );
  }

  static String? _normalize(String raw) {
    final phrase = raw.trim().replaceAll(RegExp(r'\s+'), ' ');
    if (phrase.length < 2 || phrase.length > 40) {
      return null;
    }
    if (RegExp(r'https?://|www\.', caseSensitive: false).hasMatch(phrase)) {
      return null;
    }
    if (!RegExp(r"^[\p{L}\p{M} \-'’]+$", unicode: true).hasMatch(phrase)) {
      return null;
    }
    return phrase;
  }

  static bool _nearBlocked(String phrase, String token) {
    for (final item in other) {
      if (_ratio(_compact(phrase), _compact(item)) >= blockSimilarity) {
        return true;
      }
      if (_ratio(_compact(token), _compact(item)) >= blockSimilarity) {
        return true;
      }
    }
    return false;
  }

  static String? _nearOtherName(String token) {
    final compact = _compact(token);
    if (compact.length != 3) {
      return null;
    }
    for (final item in other) {
      if (item.contains(' ')) {
        continue;
      }
      final folded = _compact(item);
      if (folded.startsWith(compact) && folded.length == compact.length + 1) {
        return item;
      }
    }
    return null;
  }

  static String? _closest(String token, Set<String> candidates, double threshold) {
    final compact = _compact(token);
    String? best;
    var bestScore = threshold;
    for (final candidate in candidates) {
      final score = _ratio(compact, _compact(candidate));
      if (score >= bestScore) {
        best = candidate;
        bestScore = score;
      }
    }
    return best;
  }

  static String _compact(String value) {
    return value.toLowerCase().replaceAll(RegExp(r'[^\p{L}\p{M}]', unicode: true), '');
  }

  static int _letters(String value) => _compact(value).length;

  static double _ratio(String left, String right) {
    if (left == right) {
      return 1;
    }
    if (left.isEmpty || right.isEmpty) {
      return 0;
    }
    final rows = left.length + 1;
    final dist = List<int>.generate(right.length + 1, (index) => index);
    for (var i = 1; i < rows; i++) {
      var previous = dist[0];
      dist[0] = i;
      for (var j = 1; j < dist.length; j++) {
        final add = previous + (left.codeUnitAt(i - 1) == right.codeUnitAt(j - 1) ? 0 : 1);
        final delete = dist[j] + 1;
        final insert = dist[j - 1] + 1;
        previous = dist[j];
        dist[j] = [add, delete, insert].reduce((a, b) => a < b ? a : b);
      }
    }
    return 1 - (dist.last / (left.length > right.length ? left.length : right.length));
  }
}
