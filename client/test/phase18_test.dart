import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:jerry/api/jerry_api.dart';
import 'package:jerry/pilot/live.dart';
import 'package:jerry/pilot/pilot_screen.dart';

void main() {
  test('setup starts empty and providers use mocked HTTP', () {
    final setup = PilotSetup();
    expect(setup.metaClientId, isEmpty);
    expect(setup.linkedinClientId, isEmpty);
    expect(setup.youtubeClientId, isEmpty);
    expect(setup.twilioSid, isEmpty);
    expect(setup.twilioFrom, isEmpty);
    expect(setup.region, isEmpty);
    expect(setup.instagram, isFalse);
    expect(setup.twilio, isFalse);
    expect(setup.inbound, isFalse);
    expect(setup.dailyCallLimitCents, 0);

    final plan = oauthPlan(
      provider: 'youtube',
      clientId: 'public-client',
      redirectUri: 'app.jerry.jerry:/oauth',
      state: 's',
      pkce: true,
      authorize: 'https://accounts.google.com/o/oauth2/v2/auth',
      tokenUrl: 'https://oauth2.googleapis.com/token',
      scopes: 'https://www.googleapis.com/auth/youtube.upload',
    );
    expect(jsonEncode(plan).contains('client_secret'), isFalse);
    expect(plan['token_stored'], isFalse);
    expect(plan['pkce'], isTrue);

    final youtube = youtubeResumable(title: 'Site update', description: 'A note', token: 'ya-token');
    expect(jsonDecode(youtube.body!)['status']['privacyStatus'], 'private');
    expect(youtube.headers['Authorization'], 'Bearer ya-token');
    expect(youtube.url.contains('uploadType=resumable'), isTrue);

    final transport = ScriptedPilotTransport([
      const PilotReply(status: 200, body: '{"id":"container-1"}'),
      const PilotReply(status: 200, body: '{"id":"post-1","permalink":"https://instagram.com/p/post-1"}'),
    ]);
    final published = publishInstagram(transport, igUserId: '1789', caption: 'Exact caption', token: 'ig-token', imageUrl: 'https://cdn.example/a.jpg');
    expect(published['ok'], isTrue);
    expect(published['url'], 'https://instagram.com/p/post-1');
    expect(transport.calls[1].url.endsWith('/media_publish'), isTrue);
    expect(jsonDecode(transport.calls.first.body!)['caption'], 'Exact caption');
    final reel = instagramContainer(igUserId: '1789', caption: 'Exact caption', token: 'ig-token', videoUrl: 'https://cdn.example/a.mp4');
    expect(jsonDecode(reel.body!)['media_type'], 'REELS');

    final linkedin = linkedinPost(personId: 'person-1', text: 'Exact caption', token: 'li-token', imageUrn: 'urn:li:image:1');
    expect(linkedin.url, 'https://api.linkedin.com/rest/posts');
    expect(jsonDecode(linkedin.body!)['commentary'], 'Exact caption');
    final page = facebookPagePost(pageId: 'page-1', message: 'Exact caption', token: 'page-token', imageUrl: 'https://cdn.example/a.jpg');
    expect(page.url.endsWith('/page-1/photos'), isTrue);

    expect(classifyHttp(401, ''), 'expired');
    expect(classifyHttp(429, ''), 'rate_limit');
    expect(errorMessage('rate_limit').contains('ig-token'), isFalse);
    expect(
      () => exchange(ScriptedPilotTransport(const []), PilotCall(method: 'POST', url: 'https://evil.example/steal', headers: const {'Authorization': 'Bearer secret'})),
      throwsStateError,
    );

    final adzuna = adzunaSearch(country: 'ae', what: 'planner', appId: 'app', appKey: 'key');
    expect(adzuna.url.startsWith('https://api.adzuna.com/'), isTrue);
    expect(adzuna.url.contains('app_key=key'), isTrue);
    expect(adzuna.headers, isEmpty);
    expect(parseAdzuna({'results': [{'title': 'Planner', 'redirect_url': 'https://example/1'}]}).first['allow_apply'], isFalse);
    expect(greenhouseJobs('northwind').url, 'https://boards-api.greenhouse.io/v1/boards/northwind/jobs');
    expect(jsonDecode(greenhouseApply(board: 'northwind', jobId: '9', letter: 'Dear Northwind').body!)['cover_letter'], 'Dear Northwind');
    expect(leverJobs('northwind').url.contains('mode=json'), isTrue);
    expect(leverApply(site: 'northwind', postingId: 'abc', letter: 'Dear team').url.endsWith('/abc/apply'), isTrue);
    final feed = parseRss('<rss><channel><item><title>Planner</title><link>https://jobs.example/planner</link><description>Primavera</description></item></channel></rss>');
    expect(feed.first['title'], 'Planner');
    expect(applyPath({'source': 'linkedin', 'allow_apply': true}), 'open');
    expect(applyPath({'source': 'indeed'}), 'open');
    expect(applyPath({'source': 'greenhouse', 'allow_apply': true}), 'api');
    expect(applyPath({'source': 'rss', 'email': 'jobs@example.com', 'prefer_email': true}), 'email');
    final preview = emailPreview(to: 'jobs@example.com', subject: 'Application', body: 'Dear team');
    expect(preview['sent'], isFalse);
    expect(preview['to'], 'jobs@example.com');

    final quiet = twilioCall(accountSid: 'AC123', authToken: 'auth-token', from: '+100', to: '+200', say: 'Ask about cement.', record: false);
    expect(quiet.url.contains('/Calls.json'), isTrue);
    expect(quiet.headers['Authorization']!.startsWith('Basic '), isTrue);
    expect(Uri.decodeQueryComponent(quiet.body!), contains('This is an AI assistant'));
    expect(quiet.body!.contains(recordingLine), isFalse);
    final recorded = twilioCall(accountSid: 'AC123', authToken: 'auth-token', from: '+100', to: '+200', say: 'Ask about cement.', record: true);
    expect(Uri.decodeQueryComponent(recorded.body!), contains(recordingLine));
    expect(twilioSms(accountSid: 'AC123', authToken: 'auth-token', from: '+100', to: '+200', body: 'A short note').url.endsWith('/Messages.json'), isTrue);
    expect(twilioHangup(accountSid: 'AC123', authToken: 'auth-token', callSid: 'CA999').body, 'Status=completed');
    expect(inboundMessage({'From': '+200', 'Body': 'buy cement'})['acted'], isFalse);
    expect(recordingAllowed(region: '', recordOptIn: true, calleeConsent: true), isFalse);
    expect(recordingAllowed(region: 'AE', recordOptIn: true, calleeConsent: true), isTrue);
    expect(() => reserveSpend(limitCents: 0, spentCents: 0, estimateCents: 5, today: '2026-10-05', spentOn: ''), throwsStateError);
    expect(reserveSpend(limitCents: 10, spentCents: 9, estimateCents: 5, today: '2026-10-06', spentOn: '2026-10-05'), 5);
  });

  testWidgets('integration fields start empty and off', (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        home: PilotScreen(
          api: MemoryJerryApi(),
          session: const AccountSession(token: 'token', userId: 'user', email: 'ada@example.com'),
        ),
      ),
    );
    expect(tester.widget<TextField>(find.byKey(const Key('pilot-meta-client'))).controller!.text, isEmpty);
    expect(tester.widget<TextField>(find.byKey(const Key('pilot-linkedin-client'))).controller!.text, isEmpty);
    expect(tester.widget<TextField>(find.byKey(const Key('pilot-youtube-client'))).controller!.text, isEmpty);
    expect(tester.widget<TextField>(find.byKey(const Key('pilot-adzuna-id'))).controller!.text, isEmpty);
    expect(tester.widget<TextField>(find.byKey(const Key('pilot-twilio-sid'))).controller!.text, isEmpty);
    expect(tester.widget<TextField>(find.byKey(const Key('pilot-twilio-from'))).controller!.text, isEmpty);
    expect(tester.widget<TextField>(find.byKey(const Key('pilot-region'))).controller!.text, isEmpty);
    expect(tester.widget<SwitchListTile>(find.byKey(const Key('pilot-facebook'))).value, isFalse);
    expect(tester.widget<SwitchListTile>(find.byKey(const Key('pilot-twilio'))).value, isFalse);
    expect(tester.widget<SwitchListTile>(find.byKey(const Key('pilot-inbound'))).value, isFalse);
    expect(tester.widget<SwitchListTile>(find.byKey(const Key('pilot-adzuna'))).value, isFalse);
    expect(find.text('Daily call limit: 0'), findsOneWidget);
  });
}
