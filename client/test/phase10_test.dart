import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:jerry/api/jerry_api.dart';
import 'package:jerry/schedule/always_listening.dart';
import 'package:jerry/schedule/engines.dart';
import 'package:jerry/schedule/prompts.dart';
import 'package:jerry/schedule/schedule_screen.dart';
import 'package:jerry/session/token_store.dart';

void main() {
  test('always listening stays off until the person confirms it', () async {
    final store = MemorySpeechSettings();
    final wake = ScriptedBackgroundWake();
    final controller = AlwaysListeningController(store: store, wake: wake);
    expect(await controller.read(), isFalse);
    expect(await controller.set(true, confirmed: false, wakeEnabled: true), isFalse);
    expect(wake.starts, 0);
    expect(await controller.set(true, confirmed: true, wakeEnabled: false), isFalse);
    expect(wake.starts, 0);
    final quiet = ScriptedBackgroundWake(supported: false);
    final blocked = AlwaysListeningController(store: store, wake: quiet);
    expect(await blocked.set(true, confirmed: true, wakeEnabled: true), isFalse);
    expect(quiet.starts, 0);
    expect(await controller.set(true, confirmed: true, wakeEnabled: true), isTrue);
    expect(wake.running, isTrue);
    expect(await store.readAlwaysListening(), isTrue);
    expect(await controller.set(false, confirmed: true, wakeEnabled: true), isFalse);
    expect(wake.running, isFalse);
    expect(await store.readAlwaysListening(), isFalse);
  });

  test('saved tools schedule a notification, an alarm, and a permitted calendar event', () async {
    final notifier = ScriptedNotifier();
    final alarms = ScriptedAlarm();
    final calendar = ScriptedCalendar();
    await applyScheduleTools(
      [
        {
          'name': 'create_reminder',
          'status': 'saved',
          'id': 'rem-1',
          'title': 'School',
          'kind': 'reminder',
          'due_at': '2026-10-06T02:30:00',
        },
        {
          'name': 'set_alarm',
          'status': 'saved',
          'id': 'alm-1',
          'title': 'Wake',
          'kind': 'alarm',
          'due_at': '2026-10-06T07:30:00',
        },
      ],
      notifier: notifier,
      alarms: alarms,
      calendar: calendar,
    );
    expect(notifier.scheduled.map((item) => item.title), ['School', 'Wake']);
    expect(alarms.alarms.map((item) => item.title), ['Wake']);
    expect(calendar.events, isEmpty);

    await applyScheduleTools(
      [
        {
          'name': 'add_calendar_event',
          'status': 'needs_device',
          'title': 'Standup',
          'starts_at': '2026-10-06T03:30:00',
        },
      ],
      calendar: calendar,
    );
    expect(calendar.events, isEmpty);
    await calendar.requestPermission();
    await applyScheduleTools(
      [
        {
          'name': 'add_calendar_event',
          'status': 'needs_device',
          'title': 'Standup',
          'starts_at': '2026-10-06T03:30:00',
        },
      ],
      calendar: calendar,
    );
    expect(calendar.events.single.title, 'Standup');
  });

  testWidgets('the reminder screen saves, notifies, and asks before the calendar', (tester) async {
    final api = MemoryJerryApi();
    final notifier = ScriptedNotifier();
    final alarms = ScriptedAlarm();
    final calendar = ScriptedCalendar();
    await tester.pumpWidget(
      MaterialApp(
        home: ScheduleScreen(
          api: api,
          session: const AccountSession(token: 'token', userId: 'user', email: 'alex@example.com'),
          notifier: notifier,
          alarms: alarms,
          calendar: calendar,
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('briefing-line')), findsOneWidget);
    expect(find.text('Good morning, Alex. You have three important things today.'), findsOneWidget);
    expect(find.text('No reminders yet.'), findsOneWidget);

    await tester.ensureVisible(find.byKey(const Key('schedule-title')));
    await tester.enterText(find.byKey(const Key('schedule-title')), 'Call the school');
    await tester.ensureVisible(find.byKey(const Key('schedule-when')));
    await tester.enterText(find.byKey(const Key('schedule-when')), 'tomorrow at 8');
    await tester.ensureVisible(find.byKey(const Key('schedule-save')));
    await tester.tap(find.byKey(const Key('schedule-save')));
    await tester.pumpAndSettle();
    expect(find.text('Call the school'), findsOneWidget);
    expect(notifier.scheduled.single.title, 'Call the school');
    expect(alarms.alarms, isEmpty);
    expect(api.scheduleItems.single['title'], 'Call the school');

    await tester.ensureVisible(find.text('Alarm'));
    await tester.tap(find.text('Alarm'));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const Key('schedule-title')));
    await tester.enterText(find.byKey(const Key('schedule-title')), 'Wake');
    await tester.enterText(find.byKey(const Key('schedule-when')), 'at 7:30am');
    await tester.ensureVisible(find.byKey(const Key('schedule-save')));
    await tester.tap(find.byKey(const Key('schedule-save')));
    await tester.pumpAndSettle();
    expect(alarms.alarms.single.title, 'Wake');

    await tester.tap(find.byTooltip('Delete').first);
    await tester.pumpAndSettle();
    expect(notifier.cancelled, isNotEmpty);

    await tester.ensureVisible(find.byKey(const Key('calendar-allow')));
    await tester.tap(find.byKey(const Key('calendar-allow')));
    await tester.pumpAndSettle();
    expect(find.text('Use this device calendar?'), findsOneWidget);
    await tester.tap(find.text('Not now'));
    await tester.pumpAndSettle();
    expect(calendar.asks, 0);

    await tester.ensureVisible(find.byKey(const Key('calendar-allow')));
    await tester.tap(find.byKey(const Key('calendar-allow')));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(FilledButton, 'Allow calendar'));
    await tester.pumpAndSettle();
    expect(calendar.asks, 1);
    expect(calendar.access, CalendarAccess.granted);
    await tester.ensureVisible(find.byKey(const Key('event-title')));
    await tester.enterText(find.byKey(const Key('event-title')), 'Standup');
    await tester.ensureVisible(find.byKey(const Key('event-when')));
    await tester.enterText(find.byKey(const Key('event-when')), 'tomorrow at 9');
    await tester.ensureVisible(find.byKey(const Key('event-save')));
    await tester.tap(find.byKey(const Key('event-save')));
    await tester.pumpAndSettle();
    expect(api.calendarEvents.single['title'], 'Standup');
    expect(calendar.events.single.title, 'Standup');
  });

  testWidgets('the background switch explains the battery cost and can be declined', (tester) async {
    var enabled = false;
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: AlwaysListeningSwitch(
            enabled: enabled,
            wakeEnabled: true,
            supported: true,
            onChanged: (value) => enabled = value,
          ),
        ),
      ),
    );
    await tester.tap(find.byKey(const Key('always-listening')));
    await tester.pumpAndSettle();
    expect(find.textContaining('more battery'), findsWidgets);
    expect(find.text('Listen in the background?'), findsOneWidget);
    await tester.tap(find.text('Not now'));
    await tester.pumpAndSettle();
    expect(enabled, isFalse);
  });
}
