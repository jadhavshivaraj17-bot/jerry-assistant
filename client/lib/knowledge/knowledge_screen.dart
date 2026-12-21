import 'package:flutter/material.dart';

import '../memory/recall.dart';
import '../theme.dart';
import 'store.dart';

class KnowledgeScreen extends StatefulWidget {
  const KnowledgeScreen({super.key, required this.store, this.recall});

  final WorkKnowledge store;
  final RecallBook? recall;

  @override
  State<KnowledgeScreen> createState() => _KnowledgeScreenState();
}

class _KnowledgeScreenState extends State<KnowledgeScreen> {
  final _rule = TextEditingController();
  final _memory = TextEditingController();

  @override
  void dispose() {
    _rule.dispose();
    _memory.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final pack = widget.store.pack;
    final rules = pack?.rules ?? const <String>[];
    return Theme(
      data: jerryHudTheme,
      child: Scaffold(
        appBar: AppBar(title: const Text('WHAT JERRY KNOWS')),
        body: ListView(
          padding: const EdgeInsets.all(20),
          children: [
            Text(
              widget.store.paused ? 'Learning is paused.' : 'Learning follows the switch below.',
              key: const Key('knowledge-status'),
            ),
            if (pack != null) Text(pack.profile, key: const Key('knowledge-profile')),
            const SizedBox(height: 8),
            for (final rule in rules)
              ListTile(
                contentPadding: EdgeInsets.zero,
                title: Text(rule),
                trailing: IconButton(
                  key: Key('delete-rule-$rule'),
                  onPressed: () => setState(() => widget.store.removeRule(rule)),
                  icon: const Icon(Icons.close),
                ),
              ),
            TextField(
              key: const Key('knowledge-rule'),
              controller: _rule,
              decoration: const InputDecoration(labelText: 'Add a rule'),
            ),
            const SizedBox(height: 8),
            FilledButton(
              key: const Key('knowledge-add'),
              onPressed: () => setState(() {
                widget.store.addRule(_rule.text);
                _rule.clear();
              }),
              child: const Text('Add'),
            ),
            SwitchListTile(
              key: const Key('knowledge-pause'),
              contentPadding: EdgeInsets.zero,
              title: const Text('Pause learning'),
              value: widget.store.paused,
              onChanged: (value) => setState(() => widget.store.setPaused(value)),
            ),
            OutlinedButton(
              key: const Key('knowledge-wipe'),
              onPressed: () => setState(widget.store.wipe),
              child: const Text('Wipe all'),
            ),
            if (widget.recall != null) ...[
              const SizedBox(height: 16),
              const Text('Memories'),
              for (final entry in widget.recall!.entries)
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(entry.text, key: Key('memory-${entry.id}')),
                  trailing: IconButton(
                    key: Key('delete-memory-${entry.id}'),
                    onPressed: () => setState(() => widget.recall!.delete(entry.id)),
                    icon: const Icon(Icons.close),
                  ),
                ),
              TextField(
                key: const Key('memory-text'),
                controller: _memory,
                decoration: const InputDecoration(labelText: 'Add a memory'),
              ),
              FilledButton(
                key: const Key('memory-add'),
                onPressed: () => setState(() {
                  widget.recall!.learning = true;
                  widget.recall!.remember(_memory.text);
                  _memory.clear();
                }),
                child: const Text('Remember'),
              ),
            ],
          ],
        ),
      ),
    );
  }
}
