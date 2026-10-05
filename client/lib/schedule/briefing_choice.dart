import 'package:flutter/material.dart';

/// Spoken morning briefing. Nothing is selected until the person chooses.
class BriefingChoice extends StatefulWidget {
  const BriefingChoice({super.key, required this.asked, required this.spoken, this.time, required this.onSave});

  final bool asked;
  final bool spoken;
  final String? time;
  final Future<void> Function(bool spoken, String? time) onSave;

  @override
  State<BriefingChoice> createState() => _BriefingChoiceState();
}

class _BriefingChoiceState extends State<BriefingChoice> {
  final _time = TextEditingController();
  bool? _spoken;
  String? _error;

  @override
  void initState() {
    super.initState();
    if (widget.asked) {
      _spoken = widget.spoken;
      _time.text = widget.time ?? '';
    }
  }

  @override
  void dispose() {
    _time.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    final spoken = _spoken;
    if (spoken == null) {
      setState(() => _error = 'Choose whether to speak the morning briefing. Nothing is selected yet.');
      return;
    }
    final time = _time.text.trim();
    if (spoken && !RegExp(r'^([01]\d|2[0-3]):[0-5]\d$').hasMatch(time)) {
      setState(() => _error = 'Choose a time like 07:30.');
      return;
    }
    setState(() => _error = null);
    await widget.onSave(spoken, spoken ? time : null);
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text('Morning briefing', style: text.titleMedium),
        const SizedBox(height: 8),
        Text(
          'JERRY can say the briefing out loud at a time you choose. It stays quiet until you pick one. Nothing is selected for you.',
          style: text.bodyMedium,
        ),
        const SizedBox(height: 8),
        OutlinedButton(
          key: const Key('briefing-off'),
          onPressed: () => setState(() => _spoken = false),
          child: Text(_spoken == false ? 'Don\'t speak it · chosen' : 'Don\'t speak it'),
        ),
        const SizedBox(height: 8),
        OutlinedButton(
          key: const Key('briefing-on'),
          onPressed: () => setState(() => _spoken = true),
          child: Text(_spoken == true ? 'Speak it at a time · chosen' : 'Speak it at a time'),
        ),
        if (_spoken == true) ...[
          const SizedBox(height: 8),
          TextField(
            key: const Key('briefing-time'),
            controller: _time,
            decoration: const InputDecoration(labelText: 'Time', hintText: '07:30', border: OutlineInputBorder()),
          ),
        ],
        if (_error != null) ...[
          const SizedBox(height: 8),
          Text(_error!, key: const Key('briefing-error'), style: text.bodyMedium?.copyWith(color: Theme.of(context).colorScheme.error)),
        ],
        const SizedBox(height: 8),
        FilledButton(key: const Key('briefing-save'), onPressed: _save, child: const Text('Save briefing choice')),
      ],
    );
  }
}

/// The next local occurrence of a 24-hour clock time.
DateTime nextBriefingInstant(String hhmm, [DateTime? clock]) {
  final now = clock ?? DateTime.now();
  final parts = hhmm.split(':');
  final hour = int.parse(parts[0]);
  final minute = int.parse(parts[1]);
  var due = DateTime(now.year, now.month, now.day, hour, minute);
  if (!due.isAfter(now)) {
    due = due.add(const Duration(days: 1));
  }
  return due;
}
