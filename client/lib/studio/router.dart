import 'dart:convert';

/// Picks a configured provider. Nothing is selected until the person adds a key.

const taskPreference = {
  'chat': ['gemini', 'openrouter', 'openai', 'anthropic', 'kimi', 'compatible'],
  'reasoning': ['gemini', 'openrouter', 'anthropic', 'openai', 'kimi', 'compatible'],
  'documents': ['gemini', 'openrouter', 'anthropic', 'openai', 'kimi', 'compatible'],
  'vision': ['gemini', 'openrouter', 'openai', 'anthropic', 'compatible'],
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
  'openrouter': '',
};

const providerBaseDefaults = {
  'openai': 'https://api.openai.com/v1',
  'gemini': 'https://generativelanguage.googleapis.com',
  'openrouter': 'https://openrouter.ai/api/v1',
  'anthropic': 'https://api.anthropic.com',
  'kimi': 'https://api.moonshot.ai/v1',
};

/// Filled from GET /api/v1/models. Empty until that list arrives. No stale ids.
List<String> discoveredOpenRouterModels = [];

void rememberOpenRouterModels(List<String> names) {
  discoveredOpenRouterModels = [
    for (final name in names)
      if (name.trim().isNotEmpty && !discoveredOpenRouterModels.contains(name)) name,
  ];
}

List<String> openRouterAttemptOrder(String chosen) {
  final order = <String>[];
  final trimmed = chosen.trim();
  if (trimmed.isNotEmpty) {
    order.add(trimmed);
  }
  for (final name in discoveredOpenRouterModels) {
    if (!order.contains(name)) {
      order.add(name);
    }
  }
  final fallback = modelDefaults['openrouter'] ?? '';
  if (order.isEmpty && fallback.isNotEmpty) {
    order.add(fallback);
  }
  return order;
}

bool openRouterContentEmpty(String body) {
  final trimmed = body.trim();
  if (trimmed.isEmpty) {
    return true;
  }
  if (!trimmed.startsWith('{')) {
    return !RegExp(r'"content"\s*:\s*"[^"\s][^"]*"').hasMatch(trimmed);
  }
  final decoded = jsonDecode(trimmed);
  if (decoded is! Map) {
    return true;
  }
  final choices = decoded['choices'];
  if (choices is! List || choices.isEmpty || choices.first is! Map) {
    return true;
  }
  final message = (choices.first as Map)['message'];
  if (message is! Map) {
    return true;
  }
  final content = message['content'];
  if (content == null) {
    return true;
  }
  if (content is String) {
    return content.trim().isEmpty;
  }
  if (content is List) {
    final text = content.map((part) => part is Map ? (part['text']?.toString() ?? '') : '').join();
    return text.trim().isEmpty;
  }
  return false;
}

bool openRouterRetry(int status, String body) {
  if (status == 404 || status == 429 || status == 403) {
    return true;
  }
  if (status >= 200 && status < 300 && openRouterContentEmpty(body)) {
    return true;
  }
  return false;
}

/// Tried in order when Gemini says a model is gone or the one that was asked is at high demand.
const geminiFallbackModels = ['gemini-3.8-flash', 'gemini-3.1-flash-lite', 'gemini-3.5-flash', 'gemini-flash-latest'];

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
  if (status == 408 || status == 503 || status == 504 || text.contains('timeout') || text.contains('timed out')) {
    return true;
  }
  return false;
}

const providerTasks = {
  'openai': ['chat', 'reasoning', 'documents', 'vision', 'image', 'video'],
  'gemini': ['chat', 'reasoning', 'documents', 'vision', 'image'],
  'openrouter': ['chat', 'reasoning', 'documents', 'vision'],
  'anthropic': ['chat', 'reasoning', 'documents', 'vision'],
  'kimi': ['chat', 'reasoning', 'documents'],
  'compatible': ['chat', 'reasoning', 'documents', 'vision', 'image', 'video'],
};

const providerLabels = {
  'openai': 'OpenAI',
  'gemini': 'Google Gemini',
  'openrouter': 'OpenRouter',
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

  bool get hasKey {
    if (!enabled || apiKey.isEmpty) {
      return false;
    }
    final modelReady = model.trim().isNotEmpty || (modelDefaults[id] ?? '').isNotEmpty || id == 'openrouter';
    final urlReady = baseUrl.trim().isNotEmpty || (providerBaseDefaults[id] ?? '').isNotEmpty;
    return modelReady && urlReady;
  }

  Map<String, dynamic> get public {
    return {
      'id': id,
      'model': model.trim().isNotEmpty ? model.trim() : (modelDefaults[id] ?? ''),
      'base_url': baseUrl.trim().isNotEmpty ? baseUrl.trim() : (providerBaseDefaults[id] ?? ''),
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
