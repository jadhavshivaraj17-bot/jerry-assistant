import '../security/guards.dart';

class MemoryEntry {
  MemoryEntry({required this.id, required this.kind, required this.text});

  final String id;
  String kind;
  String text;
}

/// Local facts. Learning is off until the owner opts in, and it can be paused or wiped.
class RecallBook {
  var learning = false;
  var paused = false;
  final entries = <MemoryEntry>[];
  var _next = 1;

  String? remember(String text, {String kind = 'fact'}) {
    final clean = text.trim();
    if (clean.isEmpty) {
      return 'empty';
    }
    if (financialRefusal(clean) != null || secretKind(clean) != null) {
      return 'financial';
    }
    if (!learning || paused) {
      return 'off';
    }
    entries.add(MemoryEntry(id: '${_next++}', kind: kind, text: clean));
    return null;
  }

  void edit(String id, String text) {
    final clean = text.trim();
    if (financialRefusal(clean) != null || secretKind(clean) != null) {
      return;
    }
    for (final entry in entries) {
      if (entry.id == id && clean.isNotEmpty) {
        entry.text = clean;
      }
    }
  }

  void delete(String id) {
    entries.removeWhere((entry) => entry.id == id);
  }

  void wipe() {
    entries.clear();
    learning = false;
    paused = false;
  }

  List<MemoryEntry> search(String query, {int limit = 5}) {
    final ranked = entries.map((entry) => (entry, _score(query, entry.text))).where((row) => row.$2 > 0).toList()
      ..sort((a, b) => b.$2.compareTo(a.$2));
    return ranked.take(limit).map((row) => row.$1).toList();
  }

  String contextFor(String query) {
    if (paused) {
      return '';
    }
    final hits = search(query);
    if (hits.isEmpty) {
      return '';
    }
    return hits.map((entry) => '${entry.kind}: ${entry.text}').join('\n');
  }
}

int _score(String query, String text) {
  final words = query.toLowerCase().split(RegExp(r'[^a-z0-9]+')).where((word) => word.length > 2).toList();
  if (words.isEmpty) {
    return 0;
  }
  final hay = text.toLowerCase();
  var hits = 0;
  for (final word in words) {
    if (hay.contains(word)) {
      hits += 1;
    }
  }
  if (hits == 0) {
    return 0;
  }
  final left = _embed(query);
  final right = _embed(text);
  var dot = 0.0;
  for (var i = 0; i < left.length; i++) {
    dot += left[i] * right[i];
  }
  return hits * 10 + (dot * 10).round();
}

List<double> _embed(String text) {
  final vector = List<double>.filled(32, 0);
  for (final token in RegExp(r'[a-z0-9]+').allMatches(text.toLowerCase())) {
    var bucket = 0;
    for (final code in token.group(0)!.codeUnits) {
      bucket = (bucket * 33 + code) % 32;
    }
    vector[bucket] += 1;
  }
  var norm = 0.0;
  for (final value in vector) {
    norm += value * value;
  }
  norm = norm == 0 ? 1 : norm;
  final scale = 1 / _sqrt(norm);
  return [for (final value in vector) value * scale];
}

double _sqrt(double value) {
  var guess = value;
  if (guess <= 0) {
    return 0;
  }
  for (var i = 0; i < 8; i++) {
    guess = (guess + value / guess) / 2;
  }
  return guess;
}
