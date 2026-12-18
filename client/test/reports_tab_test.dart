import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:jerry/jobs/reports_screen.dart';
import 'package:jerry/session/account_home.dart';
import 'package:jerry/api/jerry_api.dart';
import 'package:jerry/speech/speech_preview.dart';

void main() {
  testWidgets('weekly reports is a top-level tab with a job card and upload', (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        home: WeeklyReportsScreen(
          onHome: () {},
          onUpload: (_) async => ['tracker.xlsx'],
          onBuild: (_) async {},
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
    await tester.pump();
    expect(find.textContaining('Built weekly progress'), findsOneWidget);
    expect(find.text('weekly-progress-v1.docx'), findsOneWidget);
    expect(find.byKey(const Key('import-job-pack')), findsOneWidget);
  });

  testWidgets('the home screen opens the weekly reports tab', (tester) async {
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
    await tester.tap(find.byKey(const Key('open-weekly-reports')));
    await tester.pump();
    expect(find.text('WEEKLY REPORTS'), findsOneWidget);
    expect(find.textContaining('jobs-pack.json'), findsOneWidget);
  });
}
