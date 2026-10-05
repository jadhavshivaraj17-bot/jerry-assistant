import 'package:flutter/material.dart';

import 'token_store.dart';

class ModelPanel extends StatefulWidget {
  const ModelPanel({super.key, required this.current, required this.onChoice});

  final ModelChoice? current;
  final ValueChanged<ModelChoice> onChoice;

  @override
  State<ModelPanel> createState() => _ModelPanelState();
}

class _ModelPanelState extends State<ModelPanel> {
  final _baseUrl = TextEditingController();
  final _model = TextEditingController();
  final _apiKey = TextEditingController();
  var _adding = false;
  String? _error;

  @override
  void dispose() {
    _baseUrl.dispose();
    _model.dispose();
    _apiKey.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final current = widget.current;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text('Language model', style: text.titleMedium),
        const SizedBox(height: 8),
        Text(
          'Choose an OpenAI-compatible base URL, model, and API key. Nothing is selected until you do. No key is included with the app. The key stays in the device keystore.',
          style: text.bodyMedium,
        ),
        if (current != null) ...[
          const SizedBox(height: 8),
          Text(
            current.choice == 'connected'
                ? 'Using ${current.model} at ${current.baseUrl}.'
                : 'No language model. Chat will say so.',
            key: const Key('model-choice-status'),
            style: text.bodyMedium,
          ),
        ],
        const SizedBox(height: 8),
        OutlinedButton(
          key: const Key('model-add'),
          onPressed: () => setState(() => _adding = true),
          child: const Text("I'll add a model"),
        ),
        const SizedBox(height: 8),
        OutlinedButton(
          key: const Key('model-skip'),
          onPressed: () {
            setState(() {
              _adding = false;
              _error = null;
            });
            widget.onChoice(const ModelChoice(choice: 'skipped'));
          },
          child: const Text('Not now'),
        ),
        if (_adding) ...[
          const SizedBox(height: 12),
          TextField(
            key: const Key('model-base-url'),
            controller: _baseUrl,
            decoration: const InputDecoration(
              labelText: 'Base URL',
              hintText: 'https://',
              border: OutlineInputBorder(),
            ),
          ),
          const SizedBox(height: 8),
          TextField(
            key: const Key('model-name'),
            controller: _model,
            decoration: const InputDecoration(labelText: 'Model', border: OutlineInputBorder()),
          ),
          const SizedBox(height: 8),
          TextField(
            key: const Key('model-api-key'),
            controller: _apiKey,
            obscureText: true,
            decoration: const InputDecoration(labelText: 'API key', border: OutlineInputBorder()),
          ),
          if (_error != null) ...[
            const SizedBox(height: 8),
            Text(_error!, style: text.bodyMedium?.copyWith(color: Theme.of(context).colorScheme.error)),
          ],
          const SizedBox(height: 8),
          FilledButton(onPressed: _save, child: const Text('Save model')),
        ],
      ],
    );
  }

  void _save() {
    final baseUrl = _baseUrl.text.trim();
    final model = _model.text.trim();
    final apiKey = _apiKey.text;
    if (baseUrl.isEmpty || model.isEmpty || apiKey.isEmpty) {
      setState(() => _error = 'Enter a base URL, a model, and an API key. None of them is filled in for you.');
      return;
    }
    if (!baseUrl.startsWith('http://') && !baseUrl.startsWith('https://')) {
      setState(() => _error = 'The base URL needs to start with http:// or https://.');
      return;
    }
    setState(() => _error = null);
    widget.onChoice(ModelChoice(choice: 'connected', baseUrl: baseUrl, model: model, apiKey: apiKey));
  }
}
