import 'package:flutter/material.dart';

import '../api/jerry_api.dart';
import '../product.dart';
import '../speech/relay_voice.dart';
import 'live.dart';
import 'router.dart';
import 'vault.dart';

class StudioScreen extends StatefulWidget {
  const StudioScreen({super.key, required this.api, required this.session, this.providers = const [], this.transport, this.vault});

  final JerryApi api;
  final AccountSession session;
  final List<ProviderConfig> providers;
  final LiveTransport? transport;
  final ProviderVaultStore? vault;

  @override
  State<StudioScreen> createState() => _StudioScreenState();
}

class _StudioScreenState extends State<StudioScreen> {
  final _query = TextEditingController();
  final _image = TextEditingController();
  final _job = TextEditingController();
  final _keys = <String, TextEditingController>{};
  final _models = <String, TextEditingController>{};
  final _urls = <String, TextEditingController>{};
  final _enabled = <String, bool>{};
  final _searchKeys = <String, TextEditingController>{};
  final _searchCx = TextEditingController();
  final _searchOn = <String, bool>{'brave': false, 'tavily': false, 'google': false};
  var _order = ['runway', 'veo', 'sora'];
  var _online = true;
  String? _status;
  String? _error;
  List<int>? _lastVideo;
  var _geminiModels = const <String>[];
  var _openRouterModels = const <String>[];
  var _openRouterFree = false;

  static const _chat = ['gemini', 'openrouter', 'openai', 'anthropic', 'kimi', 'compatible'];
  static const _video = ['runway', 'veo', 'sora'];

  @override
  void initState() {
    super.initState();
    for (final id in {..._chat, ..._video, 'higgsfield'}) {
      _keys[id] = TextEditingController();
      _models[id] = TextEditingController();
      _urls[id] = TextEditingController();
      _enabled[id] = false;
    }
    for (final id in _searchOn.keys) {
      _searchKeys[id] = TextEditingController();
    }
    for (final row in widget.providers) {
      _keys[row.id]?.text = row.apiKey;
      _models[row.id]?.text = row.model;
      _urls[row.id]?.text = row.baseUrl;
      _enabled[row.id] = row.enabled;
    }
    _loadVault();
  }

  Future<void> _loadVault() async {
    final stored = await widget.vault?.read();
    if (!mounted || stored == null) {
      return;
    }
    setState(() {
      _order = stored.videoOrder;
      for (final row in stored.providers) {
        _keys[row.id]?.text = row.apiKey;
        _models[row.id]?.text = row.model;
        _urls[row.id]?.text = row.baseUrl;
        if (_enabled.containsKey(row.id)) {
          _enabled[row.id] = row.enabled;
        }
      }
      for (final row in stored.search) {
        _searchKeys[row.id]?.text = row.apiKey;
        if (row.id == 'google') {
          _searchCx.text = row.cx;
        }
        if (_searchOn.containsKey(row.id)) {
          _searchOn[row.id] = row.enabled;
        }
      }
    });
  }

  @override
  void dispose() {
    _query.dispose();
    _image.dispose();
    _job.dispose();
    _searchCx.dispose();
    for (final controller in _searchKeys.values) {
      controller.dispose();
    }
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
      for (final id in [..._chat, ..._video, 'higgsfield'])
        ProviderConfig(
          id: id,
          baseUrl: _urls[id]?.text ?? '',
          model: _models[id]?.text ?? '',
          apiKey: _keys[id]?.text ?? '',
          enabled: _enabled[id] == true,
        ),
    ];
  }

  List<SearchConfig> get _searchConfigs {
    return [
      for (final id in _searchOn.keys)
        SearchConfig(id: id, apiKey: _searchKeys[id]?.text ?? '', cx: id == 'google' ? _searchCx.text : '', enabled: _searchOn[id] == true),
    ];
  }

  Future<void> _loadGeminiModels() async {
    final key = _keys['gemini']?.text.trim() ?? '';
    if (key.isEmpty) {
      setState(() => _error = 'Add the Gemini key first. Nothing was loaded.');
      return;
    }
    final typed = _urls['gemini']?.text.trim() ?? '';
    final transport = widget.transport ?? PackageHttpTransport();
    try {
      final reply = await transport.send(geminiModelsCall(baseUrl: typed.isEmpty ? 'https://generativelanguage.googleapis.com' : typed, apiKey: key));
      if (reply.status < 200 || reply.status >= 300) {
        if (mounted) {
          setState(() => _error = 'Gemini did not list models.');
        }
        return;
      }
      final names = parseGeminiModels(reply.body);
      if (!mounted) {
        return;
      }
      setState(() {
        _geminiModels = names;
        _error = null;
        _status = names.isEmpty ? 'That key has no generateContent models.' : 'Pick a Gemini model.';
      });
    } catch (_) {
      if (mounted) {
        setState(() => _error = 'Gemini did not list models.');
      }
    }
  }

  Future<void> _setOpenRouterFree(bool value) async {
    if (!value) {
      setState(() {
        _openRouterFree = false;
        _openRouterModels = const [];
      });
      return;
    }
    final key = _keys['openrouter']?.text.trim() ?? '';
    if (key.isEmpty) {
      setState(() {
        _openRouterFree = false;
        _error = 'Add the OpenRouter key first. Nothing was loaded.';
      });
      return;
    }
    final typed = _urls['openrouter']?.text.trim() ?? '';
    final transport = widget.transport ?? PackageHttpTransport();
    try {
      final reply = await transport.send(openRouterModelsCall(baseUrl: typed, apiKey: key));
      if (reply.status < 200 || reply.status >= 300) {
        if (mounted) {
          setState(() {
            _openRouterFree = false;
            _error = 'OpenRouter did not list models.';
          });
        }
        return;
      }
      final names = parseOpenRouterModels(reply.body);
      if (!mounted) {
        return;
      }
      setState(() {
        _openRouterFree = true;
        _openRouterModels = names;
        rememberOpenRouterModels(names);
        _error = null;
        _status = names.isEmpty ? 'That key has no free models.' : 'Pick a free OpenRouter model.';
      });
    } catch (_) {
      if (mounted) {
        setState(() {
          _openRouterFree = false;
          _error = 'OpenRouter did not list models.';
        });
      }
    }
  }

  Future<void> _saveVault() async {
    await widget.vault?.write(ProviderVault(providers: _configured, search: _searchConfigs, videoOrder: _order));
    final api = widget.api;
    final base = api is HttpJerryApi ? api.baseUrl : selfHostedRelayUrl;
    final relay = RelayVoice(baseUrl: base);
    String gemini = '';
    String groq = '';
    String openrouter = '';
    for (final row in _configured) {
      if (row.id == 'gemini') gemini = row.apiKey;
      if (row.id == 'groq') groq = row.apiKey;
      if (row.id == 'openrouter') openrouter = row.apiKey;
    }
    final sent = await relay.pushKeys(gemini: gemini, groq: groq, openrouter: openrouter);
    if (mounted) {
      setState(() => _status = sent ? 'Saved on this device and sent to the relay.' : 'Saved on this device. The relay did not accept the keys.');
    }
  }

  Future<void> _ask(String text) async {
    try {
      final result = await widget.api.studioAsk(
        widget.session,
        text: text,
        online: _online,
        providers: [for (final row in _configured) row.public],
        videoOrder: _order,
      );
      var reply = result['reply']?.toString() ?? '';
      final tools = result['tools'];
      if (tools is List && tools.isNotEmpty && tools.first is Map && (tools.first as Map)['status'] == 'needs_device') {
        final tool = Map<String, dynamic>.from(tools.first as Map);
        if (tool['name'] == 'generate_video') {
          final video = await generateVideo(
            prompt: tool['prompt']?.toString() ?? _query.text,
            providers: _configured,
            transport: widget.transport ?? PackageHttpTransport(),
            order: _order,
          );
          if (video == null) {
            reply = 'Add a video provider in Settings. Nothing is selected until you do. No video was made.';
          } else {
            _lastVideo = video.bytes;
            reply = 'The new video is ${video.name}. The original was not changed. Answered by ${providerLabels[video.providerId] ?? video.providerId}.';
            if (_job.text.trim().isNotEmpty) {
              reply = await finishLaptopDelivery(
                upload: (name, bytes) => widget.api.uploadRelayFile(widget.session, name: name, bytes: bytes),
                finish: (jobId, result) => widget.api.finishStudioJob(widget.session, jobId, result: result),
                jobId: _job.text.trim(),
                fileName: video.name,
                bytes: video.bytes,
                summary: reply,
              );
            }
          }
        } else {
          reply = await runDevicePlan(
            tool: tool,
            providers: _configured,
            search: _searchConfigs,
            transport: widget.transport ?? PackageHttpTransport(),
            videoOrder: _order,
            imageBase64: _image.text.trim().isEmpty ? null : _image.text.trim(),
          );
        }
      }
      setState(() {
        _status = reply;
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
                    'Add your own key for each provider you want. Nothing is selected until you turn one on. A suggested order is Gemini, then OpenRouter, then a paid provider. The key stays on this device.',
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
                  const SizedBox(height: 16),
                  Text('Search', style: text.titleMedium),
                  Text('Brave, Tavily, and Google Programmable Search stay off until you add a key. DuckDuckGo is the free fallback. Keys stay on this device.', style: text.bodyMedium),
                  for (final id in _searchOn.keys)
                    SwitchListTile(
                      key: Key('search-$id'),
                      contentPadding: EdgeInsets.zero,
                      title: Text(id == 'google' ? 'Google Programmable Search' : id[0].toUpperCase() + id.substring(1)),
                      value: _searchOn[id] == true,
                      onChanged: (value) => setState(() => _searchOn[id] = value),
                    ),
                  TextField(
                    key: const Key('search-key-brave'),
                    controller: _searchKeys['brave'],
                    obscureText: true,
                    decoration: const InputDecoration(labelText: 'Brave API key', border: OutlineInputBorder()),
                  ),
                  const SizedBox(height: 8),
                  TextField(
                    key: const Key('search-key-tavily'),
                    controller: _searchKeys['tavily'],
                    obscureText: true,
                    decoration: const InputDecoration(labelText: 'Tavily API key', border: OutlineInputBorder()),
                  ),
                  const SizedBox(height: 8),
                  TextField(
                    key: const Key('search-key-google'),
                    controller: _searchKeys['google'],
                    obscureText: true,
                    decoration: const InputDecoration(labelText: 'Google API key', border: OutlineInputBorder()),
                  ),
                  const SizedBox(height: 8),
                  TextField(
                    key: const Key('search-cx-google'),
                    controller: _searchCx,
                    decoration: const InputDecoration(labelText: 'Google search engine id', border: OutlineInputBorder()),
                  ),
                  const SizedBox(height: 16),
                  Text('Video order', style: text.titleMedium),
                  Text('Nothing runs until you turn a plugin on. Move a plugin up to try it first. The price is shown before a video starts.', style: text.bodyMedium),
                  Text(_order.join(', '), key: const Key('video-order')),
                  for (final id in _order)
                    Align(
                      alignment: Alignment.centerLeft,
                      child: OutlinedButton(
                        key: Key('video-up-$id'),
                        onPressed: () {
                          final index = _order.indexOf(id);
                          if (index <= 0) {
                            return;
                          }
                          setState(() {
                            final next = [..._order];
                            final previous = next[index - 1];
                            next[index - 1] = id;
                            next[index] = previous;
                            _order = next;
                          });
                        },
                        child: Text('Move ${providerLabels[id] ?? id} up'),
                      ),
                    ),
                  const SizedBox(height: 8),
                  Text('Image and background removal use the image model you turn on. A light-colour cutout is not used.', style: text.bodyMedium),
                  TextField(
                    key: const Key('studio-image-b64'),
                    controller: _image,
                    decoration: const InputDecoration(labelText: 'Image, base64, for vision or background removal', border: OutlineInputBorder()),
                  ),
                  const SizedBox(height: 8),
                  SwitchListTile(
                    key: const Key('provider-higgsfield'),
                    contentPadding: EdgeInsets.zero,
                    title: const Text('Higgsfield-style image provider'),
                    value: _enabled['higgsfield'] == true,
                    onChanged: (value) => setState(() => _enabled['higgsfield'] = value),
                  ),
                  TextField(
                    key: const Key('provider-url-higgsfield'),
                    controller: _urls['higgsfield'],
                    decoration: const InputDecoration(labelText: 'Higgsfield-style base URL', hintText: 'https://', border: OutlineInputBorder()),
                  ),
                  const SizedBox(height: 8),
                  TextField(
                    key: const Key('provider-model-higgsfield'),
                    controller: _models['higgsfield'],
                    decoration: const InputDecoration(labelText: 'Higgsfield-style model', border: OutlineInputBorder()),
                  ),
                  const SizedBox(height: 8),
                  TextField(
                    key: const Key('provider-key-higgsfield'),
                    controller: _keys['higgsfield'],
                    obscureText: true,
                    decoration: const InputDecoration(labelText: 'Higgsfield-style API key', border: OutlineInputBorder()),
                  ),
                  const SizedBox(height: 8),
                  TextField(
                    key: const Key('studio-job'),
                    controller: _job,
                    decoration: const InputDecoration(labelText: 'Laptop job id, if this video should go to the phone', border: OutlineInputBorder()),
                  ),
                  const SizedBox(height: 8),
                  OutlinedButton(key: const Key('studio-save-vault'), onPressed: _saveVault, child: const Text('Save keys on this device')),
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
          decoration: InputDecoration(labelText: 'Base URL', hintText: providerBaseDefaults[id] ?? 'https://', border: const OutlineInputBorder()),
        ),
        const SizedBox(height: 8),
        TextField(
          key: Key('provider-model-$id'),
          controller: _models[id],
          decoration: InputDecoration(labelText: 'Model', hintText: modelDefaults[id] ?? '', border: const OutlineInputBorder()),
        ),
        if (id == 'gemini') ...[
          const SizedBox(height: 8),
          Align(
            alignment: Alignment.centerLeft,
            child: OutlinedButton(key: const Key('provider-models-gemini'), onPressed: _loadGeminiModels, child: const Text('Load models')),
          ),
          for (final name in _geminiModels)
            Align(
              alignment: Alignment.centerLeft,
              child: TextButton(
                key: Key('gemini-choice-$name'),
                onPressed: () => setState(() => _models['gemini']?.text = name),
                child: Text(name),
              ),
            ),
        ],
        if (id == 'openrouter') ...[
          SwitchListTile(
            key: const Key('openrouter-free'),
            contentPadding: EdgeInsets.zero,
            title: const Text('Free models only'),
            subtitle: const Text('Off. Loads models whose id ends in :free.'),
            value: _openRouterFree,
            onChanged: (value) => _setOpenRouterFree(value),
          ),
          for (final name in _openRouterModels)
            Align(
              alignment: Alignment.centerLeft,
              child: TextButton(
                key: Key('openrouter-choice-$name'),
                onPressed: () => setState(() => _models['openrouter']?.text = name),
                child: Text(name),
              ),
            ),
        ],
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
