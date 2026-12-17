/// Local work rules. Learning stays off until it is turned on.
class KnowledgePack {
  const KnowledgePack({
    this.profile = '',
    this.workstreams = const [],
    this.sources = const [],
    this.rules = const [],
    this.preferences = const [],
  });

  final String profile;
  final List<String> workstreams;
  final List<String> sources;
  final List<String> rules;
  final List<String> preferences;

  factory KnowledgePack.fromJson(Map<String, dynamic> json) {
    return KnowledgePack(
      profile: '${json['profile'] ?? ''}',
      workstreams: _lines(json['workstreams']),
      sources: _lines(json['sources']),
      rules: _lines(json['rules']),
      preferences: _lines(json['preferences']),
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'profile': profile,
      'workstreams': workstreams,
      'sources': sources,
      'rules': rules,
      'preferences': preferences,
    };
  }
}

class WorkKnowledge {
  KnowledgePack? pack;
  var paused = false;
  var learning = false;
  final learned = <String>[];

  void importPack(KnowledgePack next) {
    pack = next;
  }

  void addRule(String rule) {
    final text = rule.trim();
    if (text.isEmpty || pack == null) {
      return;
    }
    pack = KnowledgePack(
      profile: pack!.profile,
      workstreams: pack!.workstreams,
      sources: pack!.sources,
      rules: [...pack!.rules, text],
      preferences: pack!.preferences,
    );
  }

  void removeRule(String rule) {
    if (pack == null) {
      return;
    }
    pack = KnowledgePack(
      profile: pack!.profile,
      workstreams: pack!.workstreams,
      sources: pack!.sources,
      rules: [for (final item in pack!.rules) if (item != rule) item],
      preferences: pack!.preferences,
    );
  }

  void learn(String note) {
    final text = note.trim();
    if (!learning || paused || text.isEmpty) {
      return;
    }
    learned.add(text);
  }

  void setPaused(bool value) {
    paused = value;
  }

  void wipe() {
    pack = null;
    learned.clear();
    paused = false;
    learning = false;
  }

  /// Active rules for an assistant or meeting prompt. Empty while paused.
  String contextBlock() {
    if (paused || pack == null) {
      return '';
    }
    final rules = pack!.rules.where((rule) => rule.trim().isNotEmpty).join('\n');
    final work = pack!.workstreams.where((item) => item.trim().isNotEmpty).join(', ');
    return [
      if (pack!.profile.trim().isNotEmpty) 'Work profile: ${pack!.profile.trim()}',
      if (work.isNotEmpty) 'Active work: $work',
      if (rules.isNotEmpty) 'Standing rules:\n$rules',
    ].join('\n');
  }
}

List<String> _lines(Object? raw) {
  if (raw is List) {
    return [for (final item in raw) '$item'.trim()].where((item) => item.isNotEmpty).toList();
  }
  return const [];
}
