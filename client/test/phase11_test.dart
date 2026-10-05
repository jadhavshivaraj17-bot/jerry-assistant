import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:jerry/api/jerry_api.dart';
import 'package:jerry/messages/engines.dart';
import 'package:jerry/messages/messages_screen.dart';
import 'package:jerry/messages/review.dart';
import 'package:jerry/schedule/briefing_choice.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('device calendar is Android and macOS', () {
    expect(deviceCalendarSupported(web: false, platform: TargetPlatform.android), isTrue);
    expect(deviceCalendarSupported(web: false, platform: TargetPlatform.macOS), isTrue);
    expect(deviceCalendarSupported(web: false, platform: TargetPlatform.iOS), isFalse);
    expect(deviceCalendarSupported(web: true, platform: TargetPlatform.android), isFalse);
  });

  test('sms without permission opens a compose link', () {
    final blocked = dispatchSms(canSend: false, recipient: '+15551212', body: 'On my way.');
    expect(blocked.mode, 'compose');
    expect(blocked.uri, 'sms:+15551212?body=On%20my%20way.');
    expect(dispatchSms(canSend: true, recipient: '+15551212', body: 'On my way.').mode, 'sent');
    final mail = mailtoComposeUri(recipient: 'ada@example.com', subject: 'Tomorrow', body: 'See you at 8.');
    expect(mail, startsWith('mailto:ada@example.com?'));
    expect(mail, contains('See+you+at+8.'));
  });

  test('the next briefing is the chosen clock time', () {
    final due = nextBriefingInstant('07:30', DateTime(2026, 10, 5, 8));
    expect(due, DateTime(2026, 10, 6, 7, 30));
  });

  testWidgets('the spoken briefing stays off until a time is chosen', (tester) async {
    String? savedTime;
    bool? savedSpoken;
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: BriefingChoice(
            asked: false,
            spoken: false,
            onSave: (spoken, time) async {
              savedSpoken = spoken;
              savedTime = time;
            },
          ),
        ),
      ),
    );
    expect(find.text("Don't speak it · chosen"), findsNothing);
    expect(find.text('Speak it at a time · chosen'), findsNothing);
    await tester.tap(find.byKey(const Key('briefing-save')));
    await tester.pump();
    expect(find.text('Choose whether to speak the morning briefing. Nothing is selected yet.'), findsOneWidget);
    await tester.tap(find.byKey(const Key('briefing-on')));
    await tester.pump();
    await tester.enterText(find.byKey(const Key('briefing-time')), '07:30');
    await tester.tap(find.byKey(const Key('briefing-save')));
    await tester.pump();
    expect(savedSpoken, isTrue);
    expect(savedTime, '07:30');
  });

  testWidgets('a message shows the exact recipient and text before it sends', (tester) async {
    final api = MemoryJerryApi();
    final sms = ScriptedSms(canSend: false);
    await tester.pumpWidget(
      MaterialApp(
        home: MessagesScreen(
          api: api,
          session: const AccountSession(token: 'token', userId: 'user', email: 'ada@example.com'),
          sms: sms,
          notifications: ScriptedNotificationAccess(),
        ),
      ),
    );
    await tester.ensureVisible(find.byKey(const Key('message-recipient')));
    await tester.enterText(find.byKey(const Key('message-recipient')), '+15551212');
    await tester.ensureVisible(find.byKey(const Key('message-body')));
    await tester.enterText(find.byKey(const Key('message-body')), 'On my way.');
    await tester.ensureVisible(find.byKey(const Key('message-draft')));
    await tester.tap(find.byKey(const Key('message-draft')));
    await tester.pump();
    expect(api.sentMessages, isEmpty);
    await tester.ensureVisible(find.byKey(const Key('message-review')));
    await tester.tap(find.byKey(const Key('message-review')));
    await tester.pumpAndSettle();
    expect(find.text('To +15551212'), findsOneWidget);
    expect(find.text('On my way.'), findsWidgets);
    await tester.tap(find.text('Not now'));
    await tester.pumpAndSettle();
    expect(api.sentMessages, isEmpty);
    expect(sms.sent, isEmpty);
    await tester.tap(find.byKey(const Key('message-review')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Send'));
    await tester.pumpAndSettle();
    expect(api.sentMessages, hasLength(1));
    expect(api.sentMessages.single['recipient'], '+15551212');
    expect(api.sentMessages.single['body'], 'On my way.');
    expect(sms.sent.single.mode, 'compose');
  });

  testWidgets('notification access stays off until it is confirmed', (tester) async {
    var enabled = false;
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: NotificationAccessSwitch(
            enabled: enabled,
            onChanged: (value) => enabled = value,
          ),
        ),
      ),
    );
    await tester.tap(find.byKey(const Key('notification-access')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Not now'));
    await tester.pumpAndSettle();
    expect(enabled, isFalse);
    await tester.tap(find.byKey(const Key('notification-access')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Turn on'));
    await tester.pumpAndSettle();
    expect(enabled, isTrue);
  });
}
