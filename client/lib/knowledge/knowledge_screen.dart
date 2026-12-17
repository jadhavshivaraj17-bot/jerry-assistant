import 'package:flutter/material.dart';

import '../theme.dart';
import 'store.dart';

class KnowledgeScreen extends StatefulWidget {
  const KnowledgeScreen({super.key, required this.store});

  final WorkKnowledge store;

  @override
  State<KnowledgeScreen> createState() => _KnowledgeScreenState();
}

class _KnowledgeScreenState extends State<KnowledgeScreen> {
  final _rule = TextEditingController();

  @override
  void dispose() {
    _rule.dispose();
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
          ],
        ),
      ),
    );
  }
}
