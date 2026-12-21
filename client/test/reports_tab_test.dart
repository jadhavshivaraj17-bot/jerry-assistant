import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:jerry/jobs/flags.dart';
import 'package:jerry/jobs/reports_screen.dart';
import 'package:jerry/session/account_home.dart';
import 'package:jerry/api/jerry_api.dart';
import 'package:jerry/speech/speech_preview.dart';
import 'package:jerry/settings/connect_accounts.dart';

import 'package:jerry/settings/voice_id_screen.dart';
import 'package:jerry/messages/mail_setup.dart';
import 'package:jerry/messages/oauth.dart';

void main() {
  testWidgets('weekly reports is a top-level tab with a job card and upload', (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        home: WeeklyReportsScreen(
          onHome: () {},
          onUpload: (_) async => ['tracker.xlsx'],
          onBuild: (job, files, {bool preview = false, bool confirmed = false}) async {
            if (preview) {
              return {
                'needs_confirmation': true,
                'diff': [
                  {'slide': 1, 'old': '35%', 'new': '55%', 'from_tracker': true},
                  {'slide': 2, 'old': 'Safety 10%', 'new': 'Safety 90%', 'from_tracker': false},
                ],
              };
            }
            return {'ok': confirmed};
          },
          onOpen: (_) {},
          jobs: const [
            ReportJob(
              name: 'weekly progress',
              nextDue: '2026-12-18',
              lastSummary: 'Structure actual 35.',
              history: ['weekly-progress-v1.docx'],
            ),
          ],
        ),
      ),
    );
    expect(find.text('WEEKLY REPORTS'), findsOneWidget);
    expect(find.text('weekly progress'), findsOneWidget);
    expect(find.text('Next due 2026-12-18'), findsOneWidget);
    expect(find.textContaining('does not email'), findsOneWidget);
    await tester.tap(find.byKey(const Key('job-upload-weekly progress')));
    await tester.pump();
    expect(find.textContaining('tracker.xlsx'), findsOneWidget);
    await tester.tap(find.byKey(const Key('job-build-weekly progress')));
    await tester.pumpAndSettle();
    expect(find.textContaining('35%'), findsOneWidget);
    expect(find.textContaining('not from the tracker'), findsOneWidget);
    await tester.tap(find.byKey(const Key('deck-confirm')));
    await tester.pumpAndSettle();
    expect(find.textContaining('Built weekly progress'), findsOneWidget);
    expect(find.text('weekly-progress-v1.docx'), findsOneWidget);
    expect(find.byKey(const Key('import-job-pack')), findsOneWidget);
  });

  testWidgets('the home screen hides weekly reports behind coming soon', (tester) async {
    weeklyReportsEnabled = false;
    addTearDown(() => weeklyReportsEnabled = false);
    await tester.pumpWidget(
      MaterialApp(
        home: AccountHome(
          api: MemoryJerryApi(),
          session: const AccountSession(token: 'token', userId: 'user', email: 'demo@example.com', assistantId: 'JRY-1234-ABCD'),
          onSignedOut: () {},
          speech: MemorySpeech(),
        ),
      ),
    );
    await tester.pump();
    expect(find.byKey(const Key('weekly-reports-coming-soon')), findsOneWidget);
    expect(find.byKey(const Key('home-queues')), findsOneWidget);
    expect(find.textContaining('Needs your OK'), findsOneWidget);
    expect(find.textContaining('not posted: account not connected'), findsOneWidget);
    expect(find.text('Coming soon'), findsOneWidget);
    expect(find.byKey(const Key('open-weekly-reports')), findsNothing);
    await tester.tap(find.byKey(const Key('weekly-reports-coming-soon')));
    await tester.pump();
    expect(find.text('WEEKLY REPORTS'), findsNothing);
  });

  testWidgets('the weekly reports tab loads jobs and calls import, build, and open', (tester) async {
    weeklyReportsEnabled = true;
    addTearDown(() => weeklyReportsEnabled = false);
    final built = <String>[];
    final opened = <String>[];
    String? imported;
    await tester.pumpWidget(
      MaterialApp(
        home: AccountHome(
          api: MemoryJerryApi(),
          session: const AccountSession(token: 'token', userId: 'user', email: 'demo@example.com', assistantId: 'JRY-1234-ABCD'),
          onSignedOut: () {},
          speech: MemorySpeech(),
          reportJobs: ReportJobs(
            list: () async => const [
              ReportJob(name: 'weekly deck', nextDue: '2026-12-18', lastSummary: 'Report 12.', history: ['weekly-deck-v12.pptx']),
            ],
            importPack: (path) async {
              imported = path;
              return 'Imported $path';
            },
            build: (name, files, {bool preview = false, bool confirmed = false}) async {
              built.addAll(files);
              return {'speech': 'Built $name', 'diff': <Map<String, dynamic>>[]};
            },
            open: (path) async => opened.add(path),
            pickPack: () async => 'jobs-pack.json',
            pickFiles: () async => const ['tracker.xlsx'],
          ),
        ),
      ),
    );
    await tester.pump();
    await tester.tap(find.byKey(const Key('open-weekly-reports')));
    await tester.pump();
    await tester.pump();
    expect(find.text('weekly deck'), findsOneWidget);
    expect(find.text('weekly-deck-v12.pptx'), findsOneWidget);
    await tester.tap(find.byKey(const Key('job-upload-weekly deck')));
    await tester.pump();
    await tester.tap(find.byKey(const Key('job-build-weekly deck')));
    await tester.pump();
    expect(built, ['tracker.xlsx']);
    await tester.tap(find.byKey(const Key('job-open-weekly-deck-v12.pptx')));
    await tester.pump();
    expect(opened, ['weekly-deck-v12.pptx']);
    await tester.tap(find.byKey(const Key('import-job-pack')));
    await tester.pump();
    await tester.pump();
    expect(imported, 'jobs-pack.json');
    expect(find.textContaining('Imported jobs-pack.json'), findsOneWidget);
  });

  testWidgets('connect accounts and voice id screens start empty', (tester) async {
    await tester.pumpWidget(const MaterialApp(home: ConnectAccountsScreen()));
    expect(find.byKey(const Key('youtube-client-id')), findsOneWidget);
    expect(find.byKey(const Key('sign-in-youtube')), findsOneWidget);
    expect(postAuthorizeUrl(provider: 'youtube', clientId: 'client', challenge: 'challenge', state: 'state', redirectUri: 'http://127.0.0.1:8765/oauth'), contains('youtube.upload'));
    expect(tester.widget<TextField>(find.byKey(const Key('youtube-client-id'))).controller!.text, isEmpty);
    await tester.pumpWidget(const MaterialApp(home: VoiceIdScreen()));
    expect(find.byKey(const Key('voice-id-record')), findsOneWidget);
    expect(find.textContaining('three short samples'), findsOneWidget);
  });

  testWidgets('calendar write stays off on the mail screen', (tester) async {
    await tester.pumpWidget(MaterialApp(home: Scaffold(body: MailClientForm(secrets: MemoryMailSecrets()))));
    final toggle = tester.widget<SwitchListTile>(find.byKey(const Key('calendar-write-switch')));
    expect(toggle.value, isFalse);
  });
}
