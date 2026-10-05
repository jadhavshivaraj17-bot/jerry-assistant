/// Picks a configured provider. Nothing is selected until the person adds a key.

const taskPreference = {
  'chat': ['openai', 'gemini', 'anthropic', 'kimi', 'compatible'],
  'reasoning': ['anthropic', 'openai', 'gemini', 'kimi', 'compatible'],
  'documents': ['anthropic', 'gemini', 'openai', 'kimi', 'compatible'],
  'vision': ['gemini', 'openai', 'anthropic', 'compatible'],
  'image': ['openai', 'gemini', 'compatible'],
  'video': ['openai', 'compatible'],
};

const videoPreference = ['runway', 'veo', 'sora'];

/// Used when the model field is empty. The field itself stays empty until the owner types or picks one.
const modelDefaults = {
  'openai': 'gpt-4o-mini',
  'gemini': 'gemini-3.8-flash',
  'anthropic': 'claude-haiku-4-5',
  'kimi': 'kimi-k3',
};

/// Tried in order when Gemini says a model is gone or the one that was asked is at high demand.
const geminiFallbackModels = ['gemini-3.8-flash', 'gemini-3.5-flash', 'gemini-flash-latest', 'gemini-3.1-flash-lite'];

List<String> geminiAttemptOrder(String chosen) {
  final order = <String>[];
  final trimmed = chosen.trim();
  if (trimmed.isNotEmpty) {
    order.add(trimmed);
  }
  for (final name in geminiFallbackModels) {
    if (!order.contains(name)) {
      order.add(name);
    }
  }
  if (order.isEmpty) {
    order.add(modelDefaults['gemini']!);
  }
  return order;
}

bool geminiModelRetry(int status, String body) {
  final text = body.toLowerCase();
  if (status == 404 && text.contains('no longer available')) {
    return true;
  }
  if (status == 503 && text.contains('high demand')) {
    return true;
  }
  return false;
}

const providerTasks = {
  'openai': ['chat', 'reasoning', 'documents', 'vision', 'image', 'video'],
  'gemini': ['chat', 'reasoning', 'documents', 'vision', 'image'],
  'anthropic': ['chat', 'reasoning', 'documents', 'vision'],
  'kimi': ['chat', 'reasoning', 'documents'],
  'compatible': ['chat', 'reasoning', 'documents', 'vision', 'image', 'video'],
};

const providerLabels = {
  'openai': 'OpenAI',
  'gemini': 'Google Gemini',
  'anthropic': 'Anthropic Claude',
  'kimi': 'Moonshot Kimi',
  'compatible': 'OpenAI-compatible',
  'runway': 'Runway',
  'veo': 'Google Veo',
  'sora': 'OpenAI Sora',
  'higgsfield': 'Higgsfield-style',
};

class ProviderConfig {
  const ProviderConfig({
    required this.id,
    this.baseUrl = '',
    this.model = '',
    this.apiKey = '',
    this.enabled = false,
  });

  final String id;
  final String baseUrl;
  final String model;
  final String apiKey;
  final bool enabled;

  bool get hasKey => enabled && apiKey.isNotEmpty && model.trim().isNotEmpty && baseUrl.trim().isNotEmpty;

  Map<String, dynamic> get public {
    return {
      'id': id,
      'model': model.trim(),
      'base_url': baseUrl.trim(),
      'has_key': hasKey,
      'tasks': providerTasks[id] ?? const <String>[],
    };
  }
}

ProviderConfig? chooseProvider(String task, List<ProviderConfig> configured, {Set<String> failed = const {}}) {
  final ready = <String, ProviderConfig>{};
  for (final item in configured) {
    if (!item.hasKey || failed.contains(item.id)) {
      continue;
    }
    final tasks = providerTasks[item.id] ?? const <String>[];
    if (!tasks.contains(task)) {
      continue;
    }
    ready[item.id] = item;
  }
  for (final id in taskPreference[task] ?? const <String>[]) {
    final found = ready[id];
    if (found != null) {
      return found;
    }
  }
  return ready.values.isEmpty ? null : ready.values.first;
}

ProviderConfig? chooseVideoPlugin(List<ProviderConfig> configured, {Set<String> failed = const {}}) {
  final ready = <String, ProviderConfig>{};
  for (final item in configured) {
    if (!item.hasKey || failed.contains(item.id) || !videoPreference.contains(item.id)) {
      continue;
    }
    ready[item.id] = item;
  }
  for (final id in videoPreference) {
    final found = ready[id];
    if (found != null) {
      return found;
    }
  }
  return null;
}

/// The key stays in a header or query string. It is not written into the JSON body.
Map<String, dynamic> providerRequest({
  required String wire,
  required String baseUrl,
  required String model,
  required String content,
}) {
  final root = baseUrl.endsWith('/') ? baseUrl.substring(0, baseUrl.length - 1) : baseUrl;
  if (wire == 'anthropic') {
    return {
      'url': '$root/v1/messages',
      'auth': 'x-api-key',
      'body': {
        'model': model,
        'max_tokens': 1024,
        'messages': [
          {'role': 'user', 'content': content},
        ],
      },
    };
  }
  if (wire == 'gemini') {
    return {
      'url': '$root/v1beta/models/$model:generateContent',
      'auth': 'query-key',
      'body': {
        'contents': [
          {
            'parts': [
              {'text': content},
            ],
          },
        ],
      },
    };
  }
  return {
    'url': '$root/v1/chat/completions',
    'auth': 'bearer',
    'body': {
      'model': model,
      'messages': [
        {'role': 'user', 'content': content},
      ],
    },
  };
}

bool studioUtterance(String text) {
  return RegExp(
    r'^(search the web for|deep research|draft a |draft an |generate an image of|make a short video of|yes, run the research|yes, make the video|trim |reason about |summarize the long document)',
    caseSensitive: false,
  ).hasMatch(text.trim());
}

List<String> ffmpegPlan({
  required String action,
  required String source,
  required String dest,
  String start = '0:00',
  String end = '0:05',
  String caption = '',
}) {
  if (dest == source) {
    throw StateError('The edited video is a new file. The original stays as it is.');
  }
  if (action == 'trim') {
    return ['ffmpeg', '-i', source, '-ss', start, '-to', end, dest];
  }
  if (action == 'merge') {
    return ['ffmpeg', '-i', source, dest];
  }
  if (action == 'caption') {
    return ['ffmpeg', '-i', source, '-vf', 'drawtext=text=$caption', dest];
  }
  throw StateError('Trim, merge, or add captions.');
}
