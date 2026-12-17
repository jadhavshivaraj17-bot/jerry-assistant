import 'package:flutter/material.dart';

import '../theme.dart';
import 'assistant.dart';

class MeetingsScreen extends StatefulWidget {
  const MeetingsScreen({super.key, required this.assistant, this.rules = const []});

  final MeetingAssistant assistant;
  final List<String> rules;

  @override
  State<MeetingsScreen> createState() => _MeetingsScreenState();
}

class _MeetingsScreenState extends State<MeetingsScreen> {
  final _link = TextEditingController();
  final _project = TextEditingController(text: 'weekly review');
  final _question = TextEditingController();
  var _live = false;
  String _status = 'Listen and suggest. Nothing is said in the meeting until you confirm.';
  MeetingReply? _reply;

  @override
  void dispose() {
    _link.dispose();
    _project.dispose();
    _question.dispose();
    super.dispose();
  }

  void _join() {
    final parsed = widget.assistant.parseLink(_link.text);
    setState(() {
      _status = parsed == null
          ? 'Paste a Zoom or Teams link.'
          : 'Ready to open ${parsed.platform}. Jerry listens and does not speak yet.';
    });
  }

  void _draft() {
    final reply = widget.assistant.draft(
      project: _project.text.trim(),
      question: _question.text,
      rules: widget.rules,
      liveReplies: _live,
    );
    setState(() => _reply = reply);
  }

  @override
  Widget build(BuildContext context) {
    final reply = _reply;
    return Theme(
      data: jerryHudTheme,
      child: Scaffold(
        appBar: AppBar(title: const Text('MEETINGS')),
        body: ListView(
          padding: const EdgeInsets.all(20),
          children: [
            Text(_status, key: const Key('meeting-status')),
            const SizedBox(height: 12),
            TextField(
              key: const Key('meeting-link'),
              controller: _link,
              decoration: const InputDecoration(labelText: 'Zoom or Teams link'),
            ),
            const SizedBox(height: 8),
            FilledButton(key: const Key('meeting-join'), onPressed: _join, child: const Text('Join')),
            const SizedBox(height: 16),
            TextField(
              key: const Key('meeting-project'),
              controller: _project,
              decoration: const InputDecoration(labelText: 'Project'),
            ),
            TextField(
              key: const Key('meeting-question'),
              controller: _question,
              decoration: const InputDecoration(labelText: 'What should Jerry answer?'),
            ),
            SwitchListTile(
              key: const Key('meeting-live'),
              contentPadding: EdgeInsets.zero,
              title: const Text('Live replies for this meeting'),
              subtitle: const Text('Off. Jerry drafts a reply and waits. Turn this on only for this meeting.'),
              value: _live,
              onChanged: (value) => setState(() => _live = value),
            ),
            FilledButton(key: const Key('meeting-draft'), onPressed: _draft, child: const Text('Draft a reply')),
            if (reply != null) ...[
              const SizedBox(height: 12),
              Text(reply.text, key: const Key('meeting-reply')),
              if (reply.needsConfirmation)
                FilledButton(
                  key: const Key('meeting-confirm'),
                  onPressed: () => setState(() {
                    _status = 'Confirmed for this meeting.';
                  }),
                  child: const Text('Confirm before speaking'),
                ),
            ],
          ],
        ),
      ),
    );
  }
}
