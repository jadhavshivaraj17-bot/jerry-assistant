import 'dart:convert';

/// Device-side Pilot calls. URLs come from the known provider hosts.
/// A credential is not attached to a host supplied by the relay.
class PilotCall {
  const PilotCall({required this.method, required this.url, required this.headers, this.body});

  final String method;
  final String url;
  final Map<String, String> headers;
  final String? body;
}

class PilotReply {
  const PilotReply({required this.status, required this.body});

  final int status;
  final String body;
}

class ScriptedPilotTransport {
  ScriptedPilotTransport(this.replies);

  final List<PilotReply> replies;
  final List<PilotCall> calls = [];

  PilotReply send(PilotCall call) {
    calls.add(call);
    if (replies.isEmpty) {
      return const PilotReply(status: 599, body: '');
    }
    return replies.removeAt(0);
  }
}

const recordingLine = 'This call is being recorded.';
const disclosureLine = 'This is an AI assistant calling on behalf of the owner.';
const graphVersion = 'v21.0';

const _hosts = {
  'graph.facebook.com',
  'www.facebook.com',
  'api.linkedin.com',
  'www.linkedin.com',
  'www.googleapis.com',
  'oauth2.googleapis.com',
  'accounts.google.com',
  'api.adzuna.com',
  'boards-api.greenhouse.io',
  'api.lever.co',
  'api.twilio.com',
};

class PilotSetup {
  String metaClientId = '';
  String linkedinClientId = '';
  String youtubeClientId = '';
  String adzunaAppId = '';
  String twilioSid = '';
  String twilioFrom = '';
  String region = '';
  bool instagram = false;
  bool linkedin = false;
  bool youtube = false;
  bool facebook = false;
  bool adzuna = false;
  bool greenhouse = false;
  bool lever = false;
  bool rss = false;
  bool twilio = false;
  bool inbound = false;
  int dailyCallLimitCents = 0;
}

bool providerHostOk(String url) {
  final host = Uri.tryParse(url)?.host.toLowerCase() ?? '';
  return _hosts.contains(host) || host.endsWith('.googleapis.com');
}

String classifyHttp(int status, String body) {
  final text = body.toLowerCase();
  if (status == 429 || text.contains('rate limit') || text.contains('too many requests')) {
    return 'rate_limit';
  }
  if (status == 401 || text.contains('invalid_token') || text.contains('token expired') || (status >= 400 && text.contains('expired'))) {
    return 'expired';
  }
  if (status >= 400) {
    return 'platform';
  }
  return 'ok';
}

String errorMessage(String kind) {
  switch (kind) {
    case 'expired':
      return 'That sign-in expired. Connect the account again on this device. Nothing was published.';
    case 'rate_limit':
      return 'The platform is rate limiting this account. Wait and try again. Nothing was published.';
    case 'platform':
      return 'The platform rejected the request. Nothing was published.';
    default:
      return '';
  }
}

PilotReply exchange(ScriptedPilotTransport transport, PilotCall call) {
  if (call.headers.containsKey('Authorization') && !providerHostOk(call.url)) {
    throw StateError('The device will not send a token to a host chosen by the relay.');
  }
  final reply = transport.send(call);
  return reply;
}

Map<String, Object?> oauthPlan({required String provider, required String clientId, required String redirectUri, required String state, required bool pkce, required String authorize, required String tokenUrl, required String scopes}) {
  final query = <String, String>{
    'client_id': clientId,
    'redirect_uri': redirectUri,
    'state': state,
    'response_type': 'code',
    'scope': scopes,
  };
  if (pkce) {
    query['code_challenge_method'] = 'S256';
  }
  return {
    'provider': provider,
    'authorize_url': authorize,
    'token_url': tokenUrl,
    'pkce': pkce,
    'scopes': scopes,
    'query': query,
    'token_stored': false,
  };
}

PilotCall instagramContainer({required String igUserId, required String caption, required String token, String imageUrl = '', String videoUrl = ''}) {
  final body = <String, String>{'caption': caption};
  if (videoUrl.isNotEmpty) {
    body['media_type'] = 'REELS';
    body['video_url'] = videoUrl;
  } else {
    body['image_url'] = imageUrl;
  }
  return PilotCall(
    method: 'POST',
    url: 'https://graph.facebook.com/$graphVersion/$igUserId/media',
    headers: {'Authorization': 'Bearer $token', 'Content-Type': 'application/json'},
    body: jsonEncode(body),
  );
}

PilotCall instagramPublish({required String igUserId, required String creationId, required String token}) {
  return PilotCall(
    method: 'POST',
    url: 'https://graph.facebook.com/$graphVersion/$igUserId/media_publish',
    headers: {'Authorization': 'Bearer $token', 'Content-Type': 'application/json'},
    body: jsonEncode({'creation_id': creationId}),
  );
}

Map<String, Object?> publishInstagram(ScriptedPilotTransport transport, {required String igUserId, required String caption, required String token, String imageUrl = ''}) {
  final first = exchange(transport, instagramContainer(igUserId: igUserId, caption: caption, token: token, imageUrl: imageUrl));
  final kind = classifyHttp(first.status, first.body);
  if (kind != 'ok') {
    return {'ok': false, 'status': kind, 'error': errorMessage(kind)};
  }
  final creation = (jsonDecode(first.body) as Map)['id']?.toString() ?? '';
  final second = exchange(transport, instagramPublish(igUserId: igUserId, creationId: creation, token: token));
  final published = classifyHttp(second.status, second.body);
  if (published != 'ok') {
    return {'ok': false, 'status': published, 'error': errorMessage(published)};
  }
  final data = jsonDecode(second.body) as Map;
  return {'ok': true, 'id': data['id']?.toString() ?? '', 'url': data['permalink']?.toString() ?? '', 'status': 'published'};
}

PilotCall linkedinPost({required String personId, required String text, required String token, String imageUrn = ''}) {
  final body = <String, Object?>{
    'author': 'urn:li:person:$personId',
    'commentary': text,
    'visibility': 'PUBLIC',
    'lifecycleState': 'PUBLISHED',
  };
  if (imageUrn.isNotEmpty) {
    body['content'] = {'media': {'id': imageUrn}};
  }
  return PilotCall(
    method: 'POST',
    url: 'https://api.linkedin.com/rest/posts',
    headers: {
      'Authorization': 'Bearer $token',
      'Content-Type': 'application/json',
      'LinkedIn-Version': '202401',
      'X-Restli-Protocol-Version': '2.0.0',
    },
    body: jsonEncode(body),
  );
}

PilotCall youtubeResumable({required String title, required String description, required String token, String privacy = 'private', int contentLength = 1}) {
  final chosen = {'private', 'unlisted', 'public'}.contains(privacy) ? privacy : 'private';
  return PilotCall(
    method: 'POST',
    url: 'https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status',
    headers: {
      'Authorization': 'Bearer $token',
      'Content-Type': 'application/json; charset=UTF-8',
      'X-Upload-Content-Length': '$contentLength',
      'X-Upload-Content-Type': 'video/mp4',
    },
    body: jsonEncode({
      'snippet': {'title': title, 'description': description},
      'status': {'privacyStatus': chosen},
    }),
  );
}

PilotCall facebookPagePost({required String pageId, required String message, required String token, String imageUrl = ''}) {
  final path = imageUrl.isEmpty ? 'feed' : 'photos';
  final body = <String, String>{'message': message};
  if (imageUrl.isNotEmpty) {
    body['url'] = imageUrl;
  }
  return PilotCall(
    method: 'POST',
    url: 'https://graph.facebook.com/$graphVersion/$pageId/$path',
    headers: {'Authorization': 'Bearer $token', 'Content-Type': 'application/json'},
    body: jsonEncode(body),
  );
}

PilotCall adzunaSearch({required String country, required String what, required String appId, required String appKey}) {
  final query = {'app_id': appId, 'app_key': appKey, 'what': what};
  return PilotCall(method: 'GET', url: 'https://api.adzuna.com/v1/api/jobs/$country/search/1?${Uri(queryParameters: query).query}', headers: const {});
}

List<Map<String, Object?>> parseAdzuna(Map<String, dynamic> payload) {
  final rows = (payload['results'] as List?) ?? const [];
  return [
    for (final row in rows)
      {
        'source': 'adzuna',
        'title': (row as Map)['title'] ?? 'Role',
        'url': row['redirect_url'] ?? '',
        'allow_apply': false,
      },
  ];
}

PilotCall greenhouseJobs(String board) {
  return PilotCall(method: 'GET', url: 'https://boards-api.greenhouse.io/v1/boards/$board/jobs', headers: const {});
}

PilotCall greenhouseApply({required String board, required String jobId, required String letter}) {
  return PilotCall(
    method: 'POST',
    url: 'https://boards-api.greenhouse.io/v1/boards/$board/jobs/$jobId',
    headers: const {'Content-Type': 'application/json'},
    body: jsonEncode({'cover_letter': letter}),
  );
}

PilotCall leverJobs(String site) {
  return PilotCall(method: 'GET', url: 'https://api.lever.co/v0/postings/$site?mode=json', headers: const {});
}

PilotCall leverApply({required String site, required String postingId, required String letter}) {
  return PilotCall(
    method: 'POST',
    url: 'https://api.lever.co/v0/postings/$site/$postingId/apply',
    headers: const {'Content-Type': 'application/json'},
    body: jsonEncode({'comments': letter}),
  );
}

List<Map<String, String>> parseRss(String xml) {
  final found = <Map<String, String>>[];
  final pattern = RegExp(r'<item>([\s\S]*?)</item>');
  for (final match in pattern.allMatches(xml)) {
    final item = match.group(1) ?? '';
    String tag(String name) {
      final inner = RegExp('<$name>([\\s\\S]*?)</$name>').firstMatch(item);
      return (inner?.group(1) ?? '').trim();
    }

    found.add({'source': 'rss', 'title': tag('title'), 'url': tag('link'), 'text': tag('description')});
  }
  return found;
}

String applyPath(Map<String, Object?> job) {
  final source = (job['source'] ?? '').toString().toLowerCase();
  if (source == 'linkedin' || source == 'indeed') {
    return 'open';
  }
  if ((source == 'greenhouse' || source == 'lever') && job['allow_apply'] == true) {
    return 'api';
  }
  final email = (job['email'] ?? '').toString().trim();
  if (email.isNotEmpty && job['prefer_email'] == true) {
    return 'email';
  }
  return 'open';
}

Map<String, Object?> emailPreview({required String to, required String subject, required String body}) {
  return {'to': to, 'subject': subject, 'body': body, 'sent': false};
}

String _basic(String accountSid, String authToken) {
  return 'Basic ${base64Encode(utf8.encode('$accountSid:$authToken'))}';
}

String _xml(String text) => text.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');

PilotCall twilioCall({required String accountSid, required String authToken, required String from, required String to, required String say, required bool record}) {
  final spoken = record ? '$disclosureLine $recordingLine $say' : '$disclosureLine $say';
  final twiml = '<Response><Say>${_xml(spoken)}</Say></Response>';
  return PilotCall(
    method: 'POST',
    url: 'https://api.twilio.com/2010-04-01/Accounts/$accountSid/Calls.json',
    headers: {'Authorization': _basic(accountSid, authToken), 'Content-Type': 'application/x-www-form-urlencoded'},
    body: 'To=${Uri.encodeQueryComponent(to)}&From=${Uri.encodeQueryComponent(from)}&Twiml=${Uri.encodeQueryComponent(twiml)}',
  );
}

PilotCall twilioSms({required String accountSid, required String authToken, required String from, required String to, required String body}) {
  return PilotCall(
    method: 'POST',
    url: 'https://api.twilio.com/2010-04-01/Accounts/$accountSid/Messages.json',
    headers: {'Authorization': _basic(accountSid, authToken), 'Content-Type': 'application/x-www-form-urlencoded'},
    body: 'To=${Uri.encodeQueryComponent(to)}&From=${Uri.encodeQueryComponent(from)}&Body=${Uri.encodeQueryComponent(body)}',
  );
}

PilotCall twilioHangup({required String accountSid, required String authToken, required String callSid}) {
  return PilotCall(
    method: 'POST',
    url: 'https://api.twilio.com/2010-04-01/Accounts/$accountSid/Calls/$callSid.json',
    headers: {'Authorization': _basic(accountSid, authToken), 'Content-Type': 'application/x-www-form-urlencoded'},
    body: 'Status=completed',
  );
}

Map<String, Object?> inboundMessage(Map<String, String> form) {
  return {'from': form['From'] ?? '', 'text': form['Body'] ?? '', 'acted': false};
}

bool recordingAllowed({required String region, required bool recordOptIn, required bool calleeConsent}) {
  final cleaned = region.trim().toLowerCase();
  final regionOn = cleaned.isNotEmpty && cleaned != 'unknown' && cleaned != 'off';
  return regionOn && recordOptIn && calleeConsent;
}

int reserveSpend({required int limitCents, required int spentCents, required int estimateCents, required String today, required String spentOn}) {
  final spent = spentOn == today ? spentCents : 0;
  if (estimateCents > limitCents - spent) {
    throw StateError('That call is over the daily spending limit. Nothing was dialed.');
  }
  return spent + estimateCents;
}
