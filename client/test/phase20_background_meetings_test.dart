import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:jerry/background/background_screen.dart';
import 'package:jerry/background/mode.dart';
import 'package:jerry/knowledge/knowledge_screen.dart';
import 'package:jerry/knowledge/store.dart';
import 'package:jerry/meetings/assistant.dart';
import 'package:jerry/meetings/meetings_screen.dart';

void main() {
  test('background mode stays off until it is started', () {
    final mode = BackgroundMode();
    expect(mode.status, BackgroundMode.stoppedNotice);
    expect(mode.startOnBoot, isFalse);
    expect(mode.listening, isFalse);
    mode.setStartOnBoot(true);
    mode.start();
    expect(mode.status, BackgroundMode.notice);
    mode.pause();
    expect(mode.status, BackgroundMode.pausedNotice);
    mode.resume();
    mode.stop();
    expect(mode.active, isFalse);
    expect(mode.startOnBoot, isTrue);
  });

  test('the tray menu can pause listening and open screen control', () {
    final idle = trayMenu(paused: false, screenOn: false).map((item) => item.label);
    expect(idle, ['Open Jerry', 'Pause Listening', 'Screen Control', 'Quit']);
    final busy = trayMenu(paused: true, screenOn: true).map((item) => item.label);
    expect(busy, contains('Resume Listening'));
    expect(busy, contains('Screen Control is on'));
    expect(BackgroundMode.hotkey, 'Ctrl+Alt+J');
  });

  test('a zoom link is listen-only and an unknown link is refused', () {
    final assistant = MeetingAssistant();
    final zoom = assistant.parseLink('https://zoom.us/j/123456789');
    expect(zoom?.platform, 'zoom');
    expect(zoom?.webUrl, 'https://zoom.us/wc/join/123456789');
    expect(assistant.parseLink('https://teams.microsoft.com/l/meetup-join/abc')?.platform, 'teams');
    expect(assistant.parseLink('https://example.com/meet'), isNull);
  });

  test('an unsure or financial meeting reply uses the fallback and waits', () {
    final assistant = MeetingAssistant();
    final unsure = assistant.draft(project: 'weekly review', question: 'What is the launch date?', rules: const []);
    expect(unsure.text, meetingFallback);
    expect(unsure.needsConfirmation, isTrue);
    final money = assistant.draft(project: 'weekly review', question: 'What is my bank balance?', rules: const ['Be brief.']);
    expect(money.refused, isTrue);
    expect(money.text, meetingFallback);
    assistant.remember(
      const MeetingNote(project: 'weekly review', platform: 'zoom', lines: ['The launch date is next month.'], notes: 'Launch next month.'),
    );
    final grounded = assistant.draft(project: 'weekly review', question: 'When is the launch?', rules: const ['Be brief.']);
    expect(grounded.text, contains('Launch next month'));
    expect(grounded.needsConfirmation, isTrue);
    final live = assistant.draft(
      project: 'weekly review',
      question: 'When is the launch?',
      rules: const ['Be brief.'],
      liveReplies: true,
    );
    expect(live.needsConfirmation, isFalse);
  });

  test('a knowledge pack can be imported, paused, and wiped', () {
    final store = WorkKnowledge();
    expect(store.contextBlock(), isEmpty);
    store.importPack(
      const KnowledgePack(profile: 'Writes release notes', workstreams: ['weekly review'], rules: ['Be brief.']),
    );
    expect(store.contextBlock(), contains('Be brief.'));
    store.learning = true;
    store.learn('Prefer short answers.');
    expect(store.learned, ['Prefer short answers.']);
    store.setPaused(true);
    expect(store.contextBlock(), isEmpty);
    store.learn('This should not stick.');
    expect(store.learned, ['Prefer short answers.']);
    store.wipe();
    expect(store.pack, isNull);
    expect(store.learned, isEmpty);
  });

  testWidgets('background settings stay off until the switches are used', (tester) async {
    final mode = BackgroundMode();
    await tester.pumpWidget(MaterialApp(home: BackgroundScreen(mode: mode)));
    expect(find.text(BackgroundMode.stoppedNotice), findsOneWidget);
    await tester.tap(find.byKey(const Key('start-on-boot')));
    await tester.pump();
    expect(mode.startOnBoot, isTrue);
    await tester.tap(find.byKey(const Key('background-toggle')));
    await tester.pump();
    expect(find.text(BackgroundMode.notice), findsOneWidget);
    await tester.tap(find.byKey(const Key('battery-exemption')));
    await tester.pump();
    expect(mode.batteryPromptShown, isTrue);
  });

  testWidgets('a meeting draft waits for confirmation', (tester) async {
    await tester.pumpWidget(MaterialApp(home: MeetingsScreen(assistant: MeetingAssistant())));
    await tester.enterText(find.byKey(const Key('meeting-question')), 'What is the launch date?');
    await tester.tap(find.byKey(const Key('meeting-draft')));
    await tester.pump();
    expect(find.text(meetingFallback), findsOneWidget);
    expect(find.byKey(const Key('meeting-confirm')), findsOneWidget);
    expect(find.text('Live replies for this meeting'), findsOneWidget);
  });

  testWidgets('what Jerry knows can add a rule and wipe it', (tester) async {
    final store = WorkKnowledge()..importPack(const KnowledgePack(profile: 'Writes release notes'));
    await tester.pumpWidget(MaterialApp(home: KnowledgeScreen(store: store)));
    expect(find.text('Writes release notes'), findsOneWidget);
    await tester.enterText(find.byKey(const Key('knowledge-rule')), 'Be brief.');
    await tester.tap(find.byKey(const Key('knowledge-add')));
    await tester.pump();
    expect(find.text('Be brief.'), findsOneWidget);
    await tester.tap(find.byKey(const Key('knowledge-wipe')));
    await tester.pump();
    expect(find.text('Writes release notes'), findsNothing);
    expect(store.pack, isNull);
  });
}
