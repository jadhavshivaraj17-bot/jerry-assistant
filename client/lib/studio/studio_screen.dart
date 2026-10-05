import 'package:flutter/material.dart';

import '../api/jerry_api.dart';
import 'router.dart';

class StudioScreen extends StatefulWidget {
  const StudioScreen({super.key, required this.api, required this.session, this.providers = const []});

  final JerryApi api;
  final AccountSession session;
  final List<ProviderConfig> providers;

  @override
  State<StudioScreen> createState() => _StudioScreenState();
}

class _StudioScreenState extends State<StudioScreen> {
  final _query = TextEditingController();
  final _keys = <String, TextEditingController>{};
  final _models = <String, TextEditingController>{};
  final _urls = <String, TextEditingController>{};
  final _enabled = <String, bool>{};
  var _online = true;
  String? _status;
  String? _error;

  static const _chat = ['openai', 'gemini', 'anthropic', 'kimi', 'compatible'];
  static const _video = ['runway', 'veo', 'sora'];

  @override
  void initState() {
    super.initState();
    for (final id in [..._chat, ..._video]) {
      _keys[id] = TextEditingController();
      _models[id] = TextEditingController();
      _urls[id] = TextEditingController();
      _enabled[id] = false;
    }
    for (final row in widget.providers) {
      _keys[row.id]?.text = row.apiKey;
      _models[row.id]?.text = row.model;
      _urls[row.id]?.text = row.baseUrl;
      _enabled[row.id] = row.enabled;
    }
  }

  @override
  void dispose() {
    _query.dispose();
    for (final controller in _keys.values) {
      controller.dispose();
    }
    for (final controller in _models.values) {
      controller.dispose();
    }
    for (final controller in _urls.values) {
      controller.dispose();
    }
    super.dispose();
  }

  List<ProviderConfig> get _configured {
    return [
      for (final id in [..._chat, ..._video])
        ProviderConfig(
          id: id,
          baseUrl: _urls[id]?.text ?? '',
          model: _models[id]?.text ?? '',
          apiKey: _keys[id]?.text ?? '',
          enabled: _enabled[id] == true,
        ),
    ];
  }

  Future<void> _ask(String text) async {
    try {
      final result = await widget.api.studioAsk(
        widget.session,
        text: text,
        online: _online,
        providers: [for (final row in _configured) row.public],
      );
      setState(() {
        _status = result['reply']?.toString() ?? '';
        _error = null;
      });
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Scaffold(
      appBar: AppBar(title: const Text('Studio')),
      body: SafeArea(
        child: Align(
          alignment: Alignment.topCenter,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 640),
            child: SingleChildScrollView(
              key: const Key('studio-list'),
              padding: const EdgeInsets.fromLTRB(20, 12, 20, 32),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(
                    'Add your own key for each provider you want. Nothing is selected until you turn one on and fill in every field. The key stays on this device.',
                    style: text.bodyMedium,
                  ),
                  for (final id in _chat) _provider(id),
                  const SizedBox(height: 12),
                  Text('Video providers', style: text.titleMedium),
                  Text('A short video asks before it runs. The original file is never replaced.', style: text.bodyMedium),
                  for (final id in _video) _provider(id, prefix: 'video'),
                  const SizedBox(height: 8),
                  SwitchListTile(
                    key: const Key('studio-offline'),
                    contentPadding: EdgeInsets.zero,
                    title: const Text('Offline'),
                    subtitle: const Text('Local drafts, document copies, and video trims still work. Online asks wait.'),
                    value: !_online,
                    onChanged: (value) => setState(() => _online = !value),
                  ),
                  TextField(
                    key: const Key('studio-query'),
                    controller: _query,
                    decoration: const InputDecoration(labelText: 'What should JERRY do?', border: OutlineInputBorder()),
                  ),
                  const SizedBox(height: 8),
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      FilledButton(key: const Key('studio-search'), onPressed: () => _ask('Search the web for ${_query.text.trim()}.'), child: const Text('Search')),
                      FilledButton(key: const Key('studio-research'), onPressed: () => _ask('Deep research on ${_query.text.trim()}.'), child: const Text('Deep research')),
                      FilledButton(key: const Key('studio-write'), onPressed: () => _ask('Draft a letter about ${_query.text.trim()}.'), child: const Text('Draft a letter')),
                      FilledButton(key: const Key('studio-image'), onPressed: () => _ask('Generate an image of ${_query.text.trim()}.'), child: const Text('Image')),
                      FilledButton(key: const Key('studio-video'), onPressed: () => _ask('Make a short video of ${_query.text.trim()}.'), child: const Text('Video')),
                    ],
                  ),
                  const SizedBox(height: 8),
                  OutlinedButton(key: const Key('studio-confirm'), onPressed: () => _ask('Yes, make the video.'), child: const Text('Yes, make the video')),
                  OutlinedButton(key: const Key('studio-confirm-research'), onPressed: () => _ask('Yes, run the research.'), child: const Text('Yes, run the research')),
                  if (_error != null) Text(_error!, key: const Key('studio-error'), style: text.bodyLarge?.copyWith(color: Theme.of(context).colorScheme.error)),
                  if (_status != null) Text(_status!, key: const Key('studio-status'), style: text.bodyLarge),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }

  Widget _provider(String id, {String prefix = 'provider'}) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        SwitchListTile(
          key: Key('$prefix-$id'),
          contentPadding: EdgeInsets.zero,
          title: Text(providerLabels[id] ?? id),
          value: _enabled[id] == true,
          onChanged: (value) => setState(() => _enabled[id] = value),
        ),
        TextField(
          key: Key('provider-url-$id'),
          controller: _urls[id],
          decoration: const InputDecoration(labelText: 'Base URL', hintText: 'https://', border: OutlineInputBorder()),
        ),
        const SizedBox(height: 8),
        TextField(
          key: Key('provider-model-$id'),
          controller: _models[id],
          decoration: const InputDecoration(labelText: 'Model', border: OutlineInputBorder()),
        ),
        const SizedBox(height: 8),
        TextField(
          key: Key('provider-key-$id'),
          controller: _keys[id],
          obscureText: true,
          decoration: const InputDecoration(labelText: 'API key', border: OutlineInputBorder()),
        ),
      ],
    );
  }
}
