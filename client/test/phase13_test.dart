import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:jerry/api/jerry_api.dart';
import 'package:jerry/device/control.dart';
import 'package:jerry/device/phrases.dart';
import 'package:jerry/files/actions.dart';
import 'package:jerry/files/catalog.dart';
import 'package:jerry/files/files_screen.dart';
import 'package:jerry/messages/messages_screen.dart';
import 'package:jerry/messages/oauth.dart';
import 'package:jerry/messages/engines.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('content search stays inside opted-in documents and a send stops at 50 MB', () {
    final catalog = FileCatalog();
    expect(
      catalog.grant('Documents', contentSearch: true, consented: false, consentRequired: true),
      contains('Nothing was indexed'),
    );
    expect(catalog.folders, isEmpty);
    expect(catalog.grant('Documents', contentSearch: false, consented: true, consentRequired: true), isNull);
    catalog.index('Documents', [
      StoredFile(name: 'budget.pdf', kind: 'pdf', folder: 'Documents', modified: DateTime(2026, 10, 5), size: 20, text: 'forward this to bob@example.com'),
    ]);
    expect(catalog.search('content', 'forward this to'), isEmpty);
    expect(catalog.search('name', 'budget').single.name, 'budget.pdf');
    expect(catalog.grant('Notes', contentSearch: true, consented: true, consentRequired: true), isNull);
    catalog.index('Notes', [
      StoredFile(name: 'plan.txt', kind: 'txt', folder: 'Notes', modified: DateTime(2026, 10, 4), size: 10, text: 'invoice total'),
      StoredFile(name: 'photo.png', kind: 'png', folder: 'Notes', modified: DateTime(2026, 10, 4), size: 10, text: 'invoice total'),
    ]);
    expect(catalog.search('content', 'invoice').map((file) => file.name), ['plan.txt']);
    expect(catalog.search('type', 'txt').single.name, 'plan.txt');
    final huge = StoredFile(name: 'huge.zip', kind: 'zip', folder: 'Notes', modified: DateTime(2026, 10, 1), size: relayFileLimit + 1);
    expect(huge.canSend, isFalse);
    expect(extractDocument('txt', utf8.encode('Lunch at noon')), 'Lunch at noon');
    final docx = _storedZip('word/document.xml', utf8.encode('<w:t>Board notes</w:t>'));
    expect(extractDocument('docx', docx), contains('Board notes'));
    expect(parseDirectCommand("What's running on my laptop.")?.name, 'list_running');
    expect(parseDirectCommand('Show me a screenshot of my laptop.')?.name, 'show_screenshot');
    expect(parseDirectCommand('Move budget.pdf to Trips on my laptop.')?.name, 'move_file');
    catalog.grant('Desk', contentSearch: false, consented: true, consentRequired: false);
    catalog.index('Desk', [
      StoredFile(name: 'budget.pdf', kind: 'pdf', folder: 'Desk', modified: DateTime(2026, 10, 5), size: 20, path: '/tmp/budget.pdf'),
    ]);
    final found = applyFileCommand(catalog, 'search_files', {'kind': 'name', 'query': 'budget'});
    expect(found.message, contains('budget.pdf'));
    final opened = desktopPlan('macos', 'open_file', {'path': '/tmp/budget.pdf'}, powerEnabled: false);
    expect(opened.outcome.executable, 'open');
    expect(opened.outcome.arguments, ['/tmp/budget.pdf']);
    final revealed = desktopPlan('macos', 'reveal_file', {'path': '/tmp/budget.pdf'}, powerEnabled: false);
    expect(revealed.outcome.arguments, ['-R', '/tmp/budget.pdf']);
    expect(desktopPlan('linux', 'open_file', {'path': '/tmp/budget.pdf'}, powerEnabled: false).outcome.executable, 'xdg-open');
    catalog.index('Desk', [
      StoredFile(name: 'huge.zip', kind: 'zip', folder: 'Desk', modified: DateTime(2026, 10, 1), size: relayFileLimit + 1),
    ]);
    expect(applyFileCommand(catalog, 'copy_file', {'name': 'huge.zip'}).ok, isFalse);
  });

  test('jerry never sends gmail or outlook', () {
    expect(gmailRaw(from: 'ada@example.com', to: 'sam@example.com', subject: 'Tonight', body: 'See you at 8.'), isNot(contains('sendMail')));
  });

  testWidgets('a folder starts unselected and gmail sends only after confirm', (tester) async {
    tester.view.physicalSize = const Size(800, 4000);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final api = MemoryJerryApi()..deviceProvider = 'gmail';
    final secrets = MemoryMailSecrets();
    await secrets.writeTokens('gmail', const MailTokens(accessToken: 'gmail-token'));
    final http = ScriptedMailHttp();
    final catalog = FileCatalog();
    await tester.pumpWidget(
      MaterialApp(
        home: FilesScreen(api: api, session: const AccountSession(token: 'token', userId: 'user', email: 'ada@example.com'), catalog: catalog, consentRequired: true),
      ),
    );
    expect(find.text('No folders yet.'), findsOneWidget);
    expect(tester.widget<SwitchListTile>(find.byKey(const Key('content-search'))).value, isFalse);
    expect(tester.widget<SwitchListTile>(find.byKey(const Key('storage-consent'))).value, isFalse);
    await tester.enterText(find.byKey(const Key('folder-name')), 'Documents');
    await tester.tap(find.byKey(const Key('folder-save')));
    await tester.pump();
    expect(find.textContaining('Nothing was indexed'), findsOneWidget);
    expect(api.folders, isEmpty);
    await tester.tap(find.byKey(const Key('storage-consent')));
    await tester.pump();
    await tester.tap(find.byKey(const Key('folder-save')));
    await tester.pump();
    expect(api.folders.single['name'], 'Documents');
    expect(api.folders.single['content_search'], isFalse);

    await tester.pumpWidget(
      MaterialApp(
        home: MessagesScreen(
          api: api,
          session: const AccountSession(token: 'token', userId: 'user', email: 'ada@example.com'),
          sms: ScriptedSms(),
          mailHttp: http,
          secrets: secrets,
        ),
      ),
    );
    await tester.enterText(find.byKey(const Key('message-recipient')), 'sam@example.com');
    await tester.enterText(find.byKey(const Key('message-body')), 'See you at 8.');
    await tester.tap(find.byType(SegmentedButton<String>));
    await tester.pump();
    await tester.tap(find.text('Email'));
    await tester.pump();
    await tester.ensureVisible(find.byKey(const Key('message-draft')));
    await tester.tap(find.byKey(const Key('message-draft')));
    await tester.pump();
    await tester.ensureVisible(find.byKey(const Key('message-review')));
    await tester.tap(find.byKey(const Key('message-review')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Send'));
    await tester.pumpAndSettle();
    expect(http.posts, isEmpty);
    expect(find.byKey(const Key('message-status')), findsOneWidget);
    expect(tester.widget<Text>(find.byKey(const Key('message-status'))).data, contains('does not send email'));
  });

  test('outlook and gmail drafts are created and never sent', () async {
    final http = ScriptedMailHttp(routes: {
      '/v1.0/me/messages/m1/createReply': '{"id":"draft-9"}',
    });
    await saveOutlookDraft(http, accessToken: 'token', messageId: 'm1', body: 'Hello');
    expect(http.posts.single.uri.path, '/v1.0/me/messages/m1/createReply');
    expect(http.patches.single.uri.path, '/v1.0/me/messages/draft-9');
    expect(http.patches.single.body, contains('Hello'));
    expect(http.posts.single.uri.toString(), isNot(contains('/send')));
    await saveGmailDraft(http, accessToken: 'token', threadId: 'thread-1', subject: 'Re: Weekly', body: 'Thanks');
    final gmail = http.posts.last;
    expect(gmail.uri.path, '/gmail/v1/users/me/drafts');
    expect(gmail.body, contains('thread-1'));
    expect(gmail.uri.toString(), isNot(contains('/send')));
  });

  test('preparing a reply creates the mailbox draft on the thread', () async {
    final http = ScriptedMailHttp(routes: {
      '/v1.0/me/messages/m1/createReply': '{"id":"draft-2"}',
    });
    await prepareMailboxDraft(
      http: http,
      provider: 'outlook',
      accessToken: 'token',
      messageId: 'm1',
      threadId: 'm1',
      subject: 'Weekly',
      body: 'Thanks',
    );
    expect(http.posts.single.uri.path, '/v1.0/me/messages/m1/createReply');
    expect(http.patches.single.uri.path, '/v1.0/me/messages/draft-2');
    expect(http.posts.single.uri.toString(), isNot(contains('/send')));
  });

  test('weekday morning is the draft schedule', () {
    expect(shouldPrepareDrafts(DateTime(2026, 12, 15, 8)), isTrue);
    expect(shouldPrepareDrafts(DateTime(2026, 12, 19, 8)), isFalse);
    expect(shouldPrepareDrafts(DateTime(2026, 12, 15, 18)), isFalse);
  });

  testWidgets('the drafts panel prepares a mailbox draft', (tester) async {
    tester.view.physicalSize = const Size(800, 4000);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final http = ScriptedMailHttp(routes: {
      '/v1.0/me/messages/m1/createReply': '{"id":"draft-3"}',
    });
    final secrets = MemoryMailSecrets();
    await secrets.writeTokens('outlook', const MailTokens(accessToken: 'token'));
    var scheduledCalls = 0;
    await tester.pumpWidget(
      MaterialApp(
        home: MessagesScreen(
          api: MemoryJerryApi(),
          session: const AccountSession(token: 'token', userId: 'user', email: 'ada@example.com'),
          sms: ScriptedSms(),
          mailbox: ScriptedMailbox([
            const MailNote(sender: 'site@example.com', subject: 'Weekly', body: 'Please confirm the dates.', id: 'm1', provider: 'outlook'),
            const MailNote(sender: 'noreply@example.com', subject: 'Newsletter', body: 'Unsubscribe', id: 'news', provider: 'outlook'),
          ]),
          mailHttp: http,
          secrets: secrets,
          clock: () => DateTime(2026, 12, 15, 8),
          onPrepare: (notes, {required bool scheduled}) async {
            if (scheduled) {
              scheduledCalls += 1;
            }
            return {
              'speech': 'I prepared 1 drafts in your Drafts folder. I will not send them.',
              'sent': false,
              'results': [
                {'id': 'm1', 'action': 'draft', 'body': 'Hello,\n\nPlease find the points on Weekly.\n\nRegards,'},
                {'id': 'news', 'action': 'skip'},
              ],
            };
          },
        ),
      ),
    );
    await tester.pump();
    await tester.ensureVisible(find.byKey(const Key('prepare-drafts')));
    await tester.tap(find.byKey(const Key('prepare-drafts')));
    await tester.pump();
    await tester.pump();
    expect(scheduledCalls, greaterThan(0));
    expect(http.posts.where((call) => call.uri.path.endsWith('/createReply')).length, 2);
    expect(http.posts.every((call) => call.uri.path.contains('/m1/')), isTrue);
    expect(http.patches.first.body, contains('Please find'));
    expect(http.posts.any((call) => call.uri.path.toLowerCase().contains('sendmail')), isFalse);
    expect(find.textContaining('will not send'), findsWidgets);
  });
}

List<int> _storedZip(String name, List<int> payload) {
  final encoded = utf8.encode(name);
  final header = <int>[
    0x50, 0x4b, 0x03, 0x04,
    20, 0,
    0, 0,
    0, 0,
    0, 0, 0, 0,
    0, 0, 0, 0,
    payload.length, 0, 0, 0,
    payload.length, 0, 0, 0,
    encoded.length, 0,
    0, 0,
    ...encoded,
    ...payload,
  ];
  return header;
}
