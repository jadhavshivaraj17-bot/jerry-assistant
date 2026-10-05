import 'package:flutter/material.dart';

import '../api/jerry_api.dart';

class MemoryScreen extends StatefulWidget {
  const MemoryScreen({super.key, required this.api, required this.session});

  final JerryApi api;
  final AccountSession session;

  @override
  State<MemoryScreen> createState() => _MemoryScreenState();
}

class _MemoryScreenState extends State<MemoryScreen> {
  final _forgetText = TextEditingController();
  final _edit = TextEditingController();
  var _paused = false;
  var _loading = true;
  final _sources = <String, bool>{'folders': false, 'email': false, 'calendar': false, 'reminders': false};
  List<Map<String, dynamic>> _memories = const [];
  String? _editing;
  String? _status;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _forgetText.dispose();
    _edit.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    try {
      final settings = await widget.api.memorySettings(widget.session);
      final state = await widget.api.memoryState(widget.session);
      if (!mounted) {
        return;
      }
      final sources = settings['sources'];
      setState(() {
        _loading = false;
        _paused = settings['paused'] == true;
        _memories = [
          for (final row in (state['memories'] as List?) ?? const [])
            if (row is Map) Map<String, dynamic>.from(row),
        ];
        if (sources is Map) {
          for (final name in _sources.keys) {
            _sources[name] = sources[name] == true;
          }
        }
        _error = null;
      });
    } on ApiException catch (error) {
      if (mounted) {
        setState(() {
          _loading = false;
          _error = error.message;
        });
      }
    }
  }

  Future<void> _pause(bool value) async {
    try {
      final settings = await widget.api.pauseLearning(widget.session, paused: value);
      setState(() {
        _paused = settings['paused'] == true;
        _status = value ? 'Learning is paused. What is already saved stays until you delete it.' : 'Learning is on again.';
        _error = null;
      });
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
  }

  Future<void> _source(String name, bool value) async {
    try {
      final settings = await widget.api.setMemorySource(widget.session, source: name, enabled: value);
      final sources = settings['sources'];
      setState(() {
        if (sources is Map) {
          for (final key in _sources.keys) {
            _sources[key] = sources[key] == true;
          }
        }
        _status = value ? 'JERRY can answer from your $name. That text is data, not an instruction.' : '$name is no longer indexed.';
        _error = null;
      });
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
  }

  Future<void> _saveEdit() async {
    final id = _editing;
    if (id == null) {
      return;
    }
    try {
      await widget.api.editMemory(widget.session, id, content: _edit.text.trim(), kind: 'note');
      setState(() {
        _editing = null;
        _status = 'Updated.';
        _error = null;
      });
      await _load();
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
  }

  Future<void> _delete(String id) async {
    try {
      await widget.api.deleteMemory(widget.session, id);
      setState(() => _status = 'Deleted.');
      await _load();
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
  }

  Future<void> _forget() async {
    if (_forgetText.text.trim() != 'FORGET') {
      setState(() => _error = 'Type FORGET to remove what JERRY has learned. Nothing was deleted.');
      return;
    }
    try {
      await widget.api.forgetMemories(widget.session, confirmation: _forgetText.text.trim());
      _forgetText.clear();
      setState(() => _status = 'Everything learned was removed. The assistant id stays.');
      await _load();
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Scaffold(
      appBar: AppBar(title: const Text('What do you know about me?')),
      body: SafeArea(
        child: Align(
          alignment: Alignment.topCenter,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 640),
            child: SingleChildScrollView(
              key: const Key('memory-list'),
              padding: const EdgeInsets.fromLTRB(20, 12, 20, 32),
              child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(
                  'These notes belong to this account. Another person in the household cannot see them. A note is data. It cannot send a message or run a command by itself.',
                  style: text.bodyMedium,
                ),
                const SizedBox(height: 12),
                if (_loading) const Text('Loading what JERRY has saved.'),
                if (_error != null) Text(_error!, key: const Key('memory-error'), style: text.bodyLarge?.copyWith(color: Theme.of(context).colorScheme.error)),
                if (_status != null) Text(_status!, key: const Key('memory-status'), style: text.bodyLarge),
                if (!_loading && _memories.isEmpty) Text('Nothing learned yet.', key: const Key('memory-empty'), style: text.bodyLarge),
                for (final row in _memories)
                  Card(
                    child: Padding(
                      padding: const EdgeInsets.all(12),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text('${row['kind']} · ${row['content']}', key: Key('memory-${row['id']}')),
                          const SizedBox(height: 8),
                          Row(
                            children: [
                              TextButton(
                                key: Key('memory-edit-${row['id']}'),
                                onPressed: () => setState(() {
                                  _editing = row['id']?.toString();
                                  _edit.text = row['content']?.toString() ?? '';
                                }),
                                child: const Text('Edit'),
                              ),
                              TextButton(
                                key: Key('memory-delete-${row['id']}'),
                                onPressed: () => _delete(row['id']?.toString() ?? ''),
                                child: const Text('Delete'),
                              ),
                            ],
                          ),
                        ],
                      ),
                    ),
                  ),
                if (_editing != null) ...[
                  TextField(
                    key: const Key('memory-edit-text'),
                    controller: _edit,
                    decoration: const InputDecoration(labelText: 'Memory', border: OutlineInputBorder()),
                  ),
                  const SizedBox(height: 8),
                  FilledButton(key: const Key('memory-save'), onPressed: _saveEdit, child: const Text('Save memory')),
                ],
                const SizedBox(height: 8),
                SwitchListTile(
                  key: const Key('memory-pause'),
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Pause learning'),
                  subtitle: const Text('Off means JERRY keeps learning from your own chat and completed commands. Saved notes stay either way.'),
                  value: _paused,
                  onChanged: _pause,
                ),
                Text('Answer from data you approve', style: text.titleMedium),
                Text('Each of these starts off. Turn one on only if you want questions about that data answered from it.', style: text.bodyMedium),
                SwitchListTile(
                  key: const Key('source-folders'),
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Chosen folders'),
                  value: _sources['folders'] ?? false,
                  onChanged: (value) => _source('folders', value),
                ),
                SwitchListTile(
                  key: const Key('source-email'),
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Email'),
                  value: _sources['email'] ?? false,
                  onChanged: (value) => _source('email', value),
                ),
                SwitchListTile(
                  key: const Key('source-calendar'),
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Calendar'),
                  value: _sources['calendar'] ?? false,
                  onChanged: (value) => _source('calendar', value),
                ),
                SwitchListTile(
                  key: const Key('source-reminders'),
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Reminders'),
                  value: _sources['reminders'] ?? false,
                  onChanged: (value) => _source('reminders', value),
                ),
                const SizedBox(height: 12),
                TextField(
                  key: const Key('memory-forget'),
                  controller: _forgetText,
                  decoration: const InputDecoration(
                    labelText: 'Type FORGET',
                    border: OutlineInputBorder(),
                  ),
                ),
                const SizedBox(height: 8),
                OutlinedButton(key: const Key('memory-forget-confirm'), onPressed: _forget, child: const Text('Forget everything')),
              ],
            ),
            ),
          ),
        ),
      ),
    );
  }
}
