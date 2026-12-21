import 'package:flutter/material.dart';

import '../api/jerry_api.dart';
import '../speech/speech_preview.dart';
import 'briefing_choice.dart';
import 'engines.dart';
import 'prompts.dart';

class ScheduleScreen extends StatefulWidget {
  const ScheduleScreen({
    super.key,
    required this.api,
    required this.session,
    required this.notifier,
    required this.alarms,
    required this.calendar,
    this.speech,
    this.timezone,
  });

  final JerryApi api;
  final AccountSession session;
  final LocalNotifier notifier;
  final AlarmScheduler alarms;
  final DeviceCalendar calendar;
  final SpeechPreview? speech;
  final String? timezone;

  @override
  State<ScheduleScreen> createState() => _ScheduleScreenState();
}

class _ScheduleScreenState extends State<ScheduleScreen> {
  final _title = TextEditingController();
  final _when = TextEditingController();
  final _eventTitle = TextEditingController();
  final _eventWhen = TextEditingController();
  var _kind = 'reminder';
  var _loading = true;
  String? _error;
  String? _briefing;
  bool _briefingAsked = false;
  bool _briefingSpoken = false;
  String? _briefingTime;
  List<Map<String, dynamic>> _items = const [];
  List<DeviceEvent> _deviceEvents = const [];
  String? _editing;

  String get _zone => widget.timezone ?? deviceTimezoneOffset();

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _title.dispose();
    _when.dispose();
    _eventTitle.dispose();
    _eventWhen.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final items = await widget.api.listSchedule(widget.session);
      final briefing = await widget.api.scheduleBriefing(
        widget.session,
        timezone: _zone,
      );
      final choice = await widget.api.briefingChoice(widget.session);
      final events = widget.calendar.access == CalendarAccess.granted
          ? await widget.calendar.upcoming()
          : const <DeviceEvent>[];
      if (!mounted) {
        return;
      }
      setState(() {
        _items = items;
        _briefing = briefing;
        _briefingAsked = choice['asked'] == true;
        _briefingSpoken = choice['spoken'] == true;
        _briefingTime = choice['time']?.toString();
        _deviceEvents = events;
        _loading = false;
      });
    } on ApiException catch (error) {
      if (!mounted) {
        return;
      }
      setState(() {
        _error = error.message;
        _loading = false;
      });
    }
  }

  Future<void> _save() async {
    final title = _title.text.trim();
    final when = _when.text.trim();
    if (title.isEmpty || when.isEmpty) {
      setState(() => _error = 'Add a title and a time, like tomorrow at 8.');
      return;
    }
    try {
      final Map<String, dynamic> saved;
      if (_editing == null) {
        saved = await widget.api.createSchedule(
          widget.session,
          kind: _kind,
          title: title,
          when: when,
          timezone: _zone,
        );
      } else {
        saved = await widget.api.updateSchedule(
          widget.session,
          _editing!,
          title: title,
          when: when,
          timezone: _zone,
        );
      }
      await _notify(saved);
      _title.clear();
      _when.clear();
      _editing = null;
      await _load();
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
  }

  Future<void> _notify(Map<String, dynamic> saved) async {
    final due = scheduleInstant(saved['due_at']);
    final id = saved['id']?.toString() ?? '';
    final title = saved['title']?.toString() ?? '';
    if (id.isEmpty || title.isEmpty || due == null) {
      return;
    }
    await widget.notifier.schedule(
      ScheduleNotice(
        id: id,
        title: title,
        body: saved['when']?.toString() ?? title,
        dueAt: due,
      ),
    );
    if (saved['kind'] == 'alarm') {
      await widget.alarms.setAlarm(title: title, dueAt: due);
    }
  }

  Future<void> _delete(String id) async {
    await widget.api.deleteSchedule(widget.session, id);
    await widget.notifier.cancel(id);
    await _load();
  }

  Future<void> _saveBriefing(bool spoken, String? time) async {
    final saved = await widget.api.setBriefingChoice(widget.session, spoken: spoken, time: time);
    if (spoken && time != null) {
      await widget.notifier.schedule(
        ScheduleNotice(
          id: 'morning-briefing',
          title: 'Morning briefing',
          body: 'Tap to hear the morning brief.',
          dueAt: nextBriefingInstant(time),
        ),
      );
    } else {
      await widget.notifier.cancel('morning-briefing');
    }
    if (!mounted) {
      return;
    }
    setState(() {
      _briefingAsked = saved['asked'] == true;
      _briefingSpoken = saved['spoken'] == true;
      _briefingTime = saved['time']?.toString();
    });
  }

  Future<void> _allowCalendar() async {
    final allowed = await confirmCalendar(context);
    if (!allowed || !mounted) {
      return;
    }
    final access = await widget.calendar.requestPermission();
    if (!mounted) {
      return;
    }
    if (access != CalendarAccess.granted) {
      setState(
        () => _error =
            'The device calendar stays closed. The account list still syncs.',
      );
      return;
    }
    await _load();
  }

  Future<void> _addEvent() async {
    if (widget.calendar.access != CalendarAccess.granted) {
      setState(
        () => _error =
            'Allow the device calendar before adding an event on this device.',
      );
      return;
    }
    final title = _eventTitle.text.trim();
    final when = _eventWhen.text.trim();
    if (title.isEmpty || when.isEmpty) {
      setState(() => _error = 'Add an event title and a time.');
      return;
    }
    try {
      final saved = await widget.api.addCalendarEvent(
        widget.session,
        title: title,
        when: when,
        timezone: _zone,
      );
      final starts = scheduleInstant(saved['starts_at']);
      if (starts != null) {
        await widget.calendar.add(title: title, startsAt: starts);
      }
      _eventTitle.clear();
      _eventWhen.clear();
      await _load();
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Scaffold(
      appBar: AppBar(title: const Text('Reminders')),
      body: SafeArea(
        child: Align(
          alignment: Alignment.topCenter,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 640),
            child: SingleChildScrollView(
              padding: const EdgeInsets.fromLTRB(20, 12, 20, 32),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  if (_loading) const LinearProgressIndicator(),
                  BriefingChoice(
                    asked: _briefingAsked,
                    spoken: _briefingSpoken,
                    time: _briefingTime,
                    onSave: _saveBriefing,
                  ),
                  const SizedBox(height: 16),
                  if (_briefing != null) ...[
                    Text(
                      _briefing!,
                      key: const Key('briefing-line'),
                      style: text.titleMedium,
                    ),
                    if (widget.speech != null)
                      Align(
                        alignment: Alignment.centerLeft,
                        child: TextButton(
                          onPressed: () => widget.speech?.speak(_briefing!),
                          child: const Text('Speak briefing'),
                        ),
                      ),
                    const SizedBox(height: 12),
                  ],
                  if (_error != null)
                    Text(
                      _error!,
                      key: const Key('schedule-error'),
                      style: text.bodyLarge?.copyWith(
                        color: Theme.of(context).colorScheme.error,
                      ),
                    ),
                  Text(
                    'A reminder saved here shows on every device signed in to this account.',
                    style: text.bodyMedium,
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    key: const Key('schedule-title'),
                    controller: _title,
                    decoration: const InputDecoration(
                      labelText: 'Title',
                      border: OutlineInputBorder(),
                    ),
                  ),
                  const SizedBox(height: 8),
                  TextField(
                    key: const Key('schedule-when'),
                    controller: _when,
                    decoration: const InputDecoration(
                      labelText: 'When',
                      hintText: 'tomorrow at 8',
                      border: OutlineInputBorder(),
                    ),
                  ),
                  const SizedBox(height: 8),
                  SegmentedButton<String>(
                    segments: const [
                      ButtonSegment(value: 'reminder', label: Text('Reminder')),
                      ButtonSegment(value: 'alarm', label: Text('Alarm')),
                    ],
                    selected: {_kind},
                    onSelectionChanged: (value) =>
                        setState(() => _kind = value.first),
                  ),
                  const SizedBox(height: 8),
                  FilledButton(
                    key: const Key('schedule-save'),
                    onPressed: _save,
                    child: Text(_editing == null ? 'Save' : 'Update'),
                  ),
                  const SizedBox(height: 16),
                  if (!_loading && _items.isEmpty)
                    Text('No reminders yet.', style: text.bodyLarge)
                  else
                    for (final item in _items)
                      ListTile(
                        contentPadding: EdgeInsets.zero,
                        title: Text(item['title']?.toString() ?? ''),
                        subtitle: Text('${item['kind']} · ${item['when']}'),
                        trailing: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            IconButton(
                              tooltip: 'Edit',
                              onPressed: () {
                                setState(() {
                                  _editing = item['id']?.toString();
                                  _title.text = item['title']?.toString() ?? '';
                                  _when.text = item['when']?.toString() ?? '';
                                  _kind = item['kind']?.toString() == 'alarm'
                                      ? 'alarm'
                                      : 'reminder';
                                });
                              },
                              icon: const Icon(Icons.edit_outlined),
                            ),
                            IconButton(
                              tooltip: 'Delete',
                              onPressed: () => _delete(item['id'].toString()),
                              icon: const Icon(Icons.delete_outline),
                            ),
                          ],
                        ),
                      ),
                  const SizedBox(height: 20),
                  Text('Device calendar', style: text.titleMedium),
                  const SizedBox(height: 8),
                  Text(calendarExplanation, style: text.bodyMedium),
                  const SizedBox(height: 8),
                  OutlinedButton(
                    key: const Key('calendar-allow'),
                    onPressed: _allowCalendar,
                    child: const Text('Allow calendar'),
                  ),
                  if (widget.calendar.access == CalendarAccess.granted) ...[
                    const SizedBox(height: 8),
                    TextField(
                      key: const Key('event-title'),
                      controller: _eventTitle,
                      decoration: const InputDecoration(
                        labelText: 'Event',
                        border: OutlineInputBorder(),
                      ),
                    ),
                    const SizedBox(height: 8),
                    TextField(
                      key: const Key('event-when'),
                      controller: _eventWhen,
                      decoration: const InputDecoration(
                        labelText: 'When',
                        hintText: 'tomorrow at 9',
                        border: OutlineInputBorder(),
                      ),
                    ),
                    const SizedBox(height: 8),
                    FilledButton(
                      key: const Key('event-save'),
                      onPressed: _addEvent,
                      child: const Text('Add event'),
                    ),
                    for (final event in _deviceEvents)
                      ListTile(
                        contentPadding: EdgeInsets.zero,
                        title: Text(event.title),
                      ),
                  ],
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
