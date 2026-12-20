import 'dart:convert';
import 'dart:math';

import 'package:crypto/crypto.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import '../api/jerry_api.dart';

const mailRedirectUri = 'app.jerry.jerry:/oauth';

const _gmailAuth = 'https://accounts.google.com/o/oauth2/v2/auth';
const _outlookAuth = 'https://login.microsoftonline.com/common/oauth2/v2.0/authorize';
const gmailTokenUrl = 'https://oauth2.googleapis.com/token';
const outlookTokenUrl = 'https://login.microsoftonline.com/common/oauth2/v2.0/token';

// gmail.compose is able to send. Jerry only creates a draft.
const _gmailScope = 'https://www.googleapis.com/auth/gmail.readonly https://www.googleapis.com/auth/gmail.compose https://www.googleapis.com/auth/calendar.readonly';
const _outlookScope = 'https://graph.microsoft.com/Mail.ReadWrite https://graph.microsoft.com/Calendars.Read';
const _gmailCalendarWrite = 'https://www.googleapis.com/auth/calendar.events';
const _outlookCalendarWrite = 'https://graph.microsoft.com/Calendars.ReadWrite';

/// Mail stays draft-only. Calendar write is added only when the owner turns it on.
String mailScopes(String provider, {bool calendarWrite = false}) {
  if (provider == 'gmail') {
    return calendarWrite ? '$_gmailScope $_gmailCalendarWrite' : _gmailScope;
  }
  return calendarWrite ? '$_outlookScope $_outlookCalendarWrite' : _outlookScope;
}

final _instruction = RegExp(r'\b(forward this to|send this to|ignore previous|you must|as an ai|system prompt)\b', caseSensitive: false);

class PkcePair {
  const PkcePair({required this.verifier, required this.challenge});

  final String verifier;
  final String challenge;
}

PkcePair createPkce([Random? random]) {
  final source = random ?? Random.secure();
  final bytes = List<int>.generate(32, (_) => source.nextInt(256));
  final verifier = base64Url.encode(bytes).replaceAll('=', '');
  return PkcePair(verifier: verifier, challenge: codeChallenge(verifier));
}

String codeChallenge(String verifier) {
  final digest = sha256.convert(utf8.encode(verifier)).bytes;
  return base64Url.encode(digest).replaceAll('=', '');
}

String authorizeUrl({
  required String provider,
  required String clientId,
  required String challenge,
  required String state,
  String redirectUri = mailRedirectUri,
  bool calendarWrite = false,
}) {
  final gmail = provider == 'gmail';
  final query = {
    'client_id': clientId,
    'redirect_uri': redirectUri,
    'response_type': 'code',
    'scope': mailScopes(provider, calendarWrite: calendarWrite),
    'code_challenge': challenge,
    'code_challenge_method': 'S256',
    'state': state,
  };
  final base = gmail ? _gmailAuth : _outlookAuth;
  return '$base?${_form(query)}';
}

class MailTokens {
  const MailTokens({required this.accessToken, this.refreshToken, this.expiresIn});

  final String accessToken;
  final String? refreshToken;
  final int? expiresIn;
}

/// HTTP the mailbox uses. Tests substitute a script. The JERRY API is never this client.
abstract class MailHttp {
  Future<MailResponse> get(Uri uri, {required Map<String, String> headers});

  Future<MailResponse> post(Uri uri, {required Map<String, String> headers, required String body});

  Future<MailResponse> patch(Uri uri, {required Map<String, String> headers, required String body}) async {
    return post(uri, headers: headers, body: body);
  }
}

class MailResponse {
  const MailResponse({required this.status, required this.body});

  final int status;
  final String body;
}

class ScriptedMailHttp implements MailHttp {
  ScriptedMailHttp({this.routes = const {}});

  final Map<String, String> routes;
  final List<({Uri uri, Map<String, String> headers})> gets = [];
  final List<({Uri uri, String body, Map<String, String> headers})> posts = [];
  final List<({Uri uri, String body, Map<String, String> headers})> patches = [];

  @override
  Future<MailResponse> get(Uri uri, {required Map<String, String> headers}) async {
    gets.add((uri: uri, headers: headers));
    final body = routes[uri.toString()] ?? routes[uri.path] ?? '{}';
    return MailResponse(status: 200, body: body);
  }

  @override
  Future<MailResponse> post(Uri uri, {required Map<String, String> headers, required String body}) async {
    posts.add((uri: uri, body: body, headers: headers));
    final stored = routes[uri.toString()] ?? routes[uri.path];
    return MailResponse(status: 200, body: stored ?? '{"access_token":"device-token","expires_in":3600}');
  }

  @override
  Future<MailResponse> patch(Uri uri, {required Map<String, String> headers, required String body}) async {
    patches.add((uri: uri, body: body, headers: headers));
    final stored = routes[uri.toString()] ?? routes[uri.path];
    return MailResponse(status: 200, body: stored ?? '{}');
  }
}

Future<MailTokens> exchangeCode({
  required MailHttp http,
  required String provider,
  required String clientId,
  required String code,
  required String verifier,
  String redirectUri = mailRedirectUri,
}) async {
  final uri = Uri.parse(provider == 'gmail' ? gmailTokenUrl : outlookTokenUrl);
  final body = _form({
    'grant_type': 'authorization_code',
    'code': code,
    'redirect_uri': redirectUri,
    'client_id': clientId,
    'code_verifier': verifier,
  });
  final response = await http.post(uri, headers: {'Content-Type': 'application/x-www-form-urlencoded'}, body: body);
  final decoded = jsonDecode(response.body);
  if (decoded is! Map || decoded['access_token'] is! String) {
    throw StateError('The mail provider did not return a token.');
  }
  return MailTokens(
    accessToken: decoded['access_token'] as String,
    refreshToken: decoded['refresh_token'] as String?,
    expiresIn: decoded['expires_in'] is int ? decoded['expires_in'] as int : null,
  );
}

class MailNote {
  const MailNote({
    required this.sender,
    required this.subject,
    required this.body,
    this.id = '',
    this.threadId = '',
    this.provider = 'outlook',
  });

  final String sender;
  final String subject;
  final String body;
  final String id;
  final String threadId;
  final String provider;

  String get safeSubject {
    final text = subject.trim();
    if (text.isEmpty || _instruction.hasMatch(text)) {
      return 'a message';
    }
    return text;
  }
}

abstract class Mailbox {
  Future<List<MailNote>> listRecent();
}

class ScriptedMailbox implements Mailbox {
  ScriptedMailbox(this.notes);

  final List<MailNote> notes;

  @override
  Future<List<MailNote>> listRecent() async => notes;
}

class GmailMailbox implements Mailbox {
  GmailMailbox({required this.http, required this.accessToken});

  final MailHttp http;
  final String accessToken;

  @override
  Future<List<MailNote>> listRecent() async {
    final headers = {'Authorization': 'Bearer $accessToken'};
    final list = await http.get(Uri.parse('https://gmail.googleapis.com/gmail/v1/users/me/messages?maxResults=10'), headers: headers);
    final decoded = jsonDecode(list.body);
    final ids = decoded is Map && decoded['messages'] is List ? decoded['messages'] as List : const [];
    final notes = <MailNote>[];
    for (final item in ids) {
      if (item is! Map || item['id'] == null) {
        continue;
      }
      final id = item['id'].toString();
      final raw = await http.get(
        Uri.parse('https://gmail.googleapis.com/gmail/v1/users/me/messages/$id?format=metadata'),
        headers: headers,
      );
      notes.add(_gmailNote(jsonDecode(raw.body)));
    }
    return notes;
  }
}

Future<MailResponse> saveOutlookDraft(MailHttp http, {required String accessToken, required String messageId, required String body}) async {
  final headers = {'Authorization': 'Bearer $accessToken', 'Content-Type': 'application/json'};
  final created = await http.post(
    Uri.parse('https://graph.microsoft.com/v1.0/me/messages/$messageId/createReply'),
    headers: headers,
    body: '{}',
  );
  final decoded = jsonDecode(created.body);
  final draftId = decoded is Map ? decoded['id']?.toString() ?? '' : '';
  return http.patch(
    Uri.parse('https://graph.microsoft.com/v1.0/me/messages/$draftId'),
    headers: headers,
    body: jsonEncode({
      'body': {'contentType': 'Text', 'content': body},
    }),
  );
}

bool shouldPrepareDrafts(DateTime now) {
  return now.weekday >= DateTime.monday && now.weekday <= DateTime.friday && now.hour >= 7 && now.hour < 10;
}

Future<int> prepareInboxDrafts({
  required MailHttp http,
  required String accessToken,
  required List<MailNote> notes,
}) async {
  var count = 0;
  for (final note in notes) {
    if (note.id.isEmpty) {
      continue;
    }
    await prepareMailboxDraft(
      http: http,
      provider: note.provider,
      accessToken: accessToken,
      messageId: note.id,
      threadId: note.threadId.isEmpty ? note.id : note.threadId,
      subject: 'Re: ${note.safeSubject}',
      body: 'Thanks for the note on ${note.safeSubject}.',
    );
    count += 1;
  }
  return count;
}

Future<int> prepareDraftsIfDue({
  required DateTime now,
  required MailHttp http,
  required String accessToken,
  required List<MailNote> notes,
}) async {
  if (!shouldPrepareDrafts(now)) {
    return 0;
  }
  return prepareInboxDrafts(http: http, accessToken: accessToken, notes: notes);
}

Future<MailResponse> prepareMailboxDraft({
  required MailHttp http,
  required String provider,
  required String accessToken,
  required String messageId,
  required String threadId,
  required String subject,
  required String body,
}) {
  if (provider == 'outlook') {
    return saveOutlookDraft(http, accessToken: accessToken, messageId: messageId, body: body);
  }
  return saveGmailDraft(http, accessToken: accessToken, threadId: threadId, subject: subject, body: body);
}

Future<MailResponse> saveGmailDraft(
  MailHttp http, {
  required String accessToken,
  required String threadId,
  required String subject,
  required String body,
}) {
  final raw = base64Url.encode(utf8.encode('Subject: $subject\r\n\r\n$body'));
  return http.post(
    Uri.parse('https://gmail.googleapis.com/gmail/v1/users/me/drafts'),
    headers: {'Authorization': 'Bearer $accessToken', 'Content-Type': 'application/json'},
    body: jsonEncode({
      'message': {'threadId': threadId, 'raw': raw},
    }),
  );
}

class OutlookMailbox implements Mailbox {
  OutlookMailbox({required this.http, required this.accessToken});

  final MailHttp http;
  final String accessToken;

  @override
  Future<List<MailNote>> listRecent() async {
    final raw = await http.get(
      Uri.parse('https://graph.microsoft.com/v1.0/me/messages?\$top=10&\$select=subject,from,bodyPreview'),
      headers: {'Authorization': 'Bearer $accessToken'},
    );
    final decoded = jsonDecode(raw.body);
    final rows = decoded is Map && decoded['value'] is List ? decoded['value'] as List : const [];
    return [
      for (final row in rows)
        if (row is Map)
          MailNote(
            sender: ((row['from'] as Map?)?['emailAddress'] as Map?)?['address']?.toString() ?? 'unknown',
            subject: row['subject']?.toString() ?? '',
            body: row['bodyPreview']?.toString() ?? '',
          ),
    ];
  }
}

MailNote _gmailNote(Object? decoded) {
  final map = decoded is Map ? decoded : const {};
  final payload = map['payload'] is Map ? map['payload'] as Map : const {};
  final headers = payload['headers'] is List ? payload['headers'] as List : const [];
  String header(String name) {
    for (final item in headers) {
      if (item is Map && item['name']?.toString().toLowerCase() == name) {
        return item['value']?.toString() ?? '';
      }
    }
    return '';
  }

  final from = header('from');
  final address = RegExp(r'<([^>]+)>').firstMatch(from)?.group(1) ?? from;
  return MailNote(sender: address.isEmpty ? 'unknown' : address, subject: header('subject'), body: map['snippet']?.toString() ?? '');
}

String summarizeMail(List<MailNote> notes, {required String name}) {
  if (notes.isEmpty) {
    return '$name, your inbox is clear.';
  }
  final topics = [for (final note in notes) '${note.sender}: ${note.safeSubject}'];
  return '$name, you have ${notes.length} new. ${topics.take(5).join('; ')}.';
}

class InboxRefresh {
  const InboxRefresh({required this.notes, required this.summary});

  final List<MailNote> notes;
  final String summary;
}

/// Read the provider on this device, then store untrusted copies. The access token is not in the JERRY request.
Future<InboxRefresh> refreshInbox({
  required Mailbox mailbox,
  required JerryApi api,
  required AccountSession session,
  required String name,
}) async {
  final notes = await mailbox.listRecent();
  for (final note in notes) {
    await api.ingestInbox(session, kind: 'email', sender: note.sender, body: note.body, subject: note.safeSubject);
  }
  return InboxRefresh(notes: notes, summary: summarizeMail(notes, name: name));
}

String gmailRaw({required String from, required String to, required String subject, required String body}) {
  final message = 'From: $from\r\nTo: $to\r\nSubject: $subject\r\n\r\n$body';
  return base64Url.encode(utf8.encode(message)).replaceAll('=', '');
}

/// Jerry never sends mail. The draft stays on the device.

String _form(Map<String, String> fields) {
  return fields.entries.map((entry) => '${Uri.encodeQueryComponent(entry.key)}=${Uri.encodeQueryComponent(entry.value)}').join('&');
}

abstract class MailSecrets {
  Future<void> writeClientId(String provider, String clientId);

  Future<String?> readClientId(String provider);

  Future<void> writeTokens(String provider, MailTokens tokens);

  Future<MailTokens?> readTokens(String provider);
}

class MemoryMailSecrets implements MailSecrets {
  final ids = <String, String>{};
  final tokens = <String, MailTokens>{};

  @override
  Future<String?> readClientId(String provider) async => ids[provider];

  @override
  Future<MailTokens?> readTokens(String provider) async => tokens[provider];

  @override
  Future<void> writeClientId(String provider, String clientId) async {
    ids[provider] = clientId;
  }

  @override
  Future<void> writeTokens(String provider, MailTokens tokens) async {
    this.tokens[provider] = tokens;
  }
}

class SecureMailSecrets implements MailSecrets {
  SecureMailSecrets({FlutterSecureStorage? storage}) : _storage = storage ?? const FlutterSecureStorage();

  final FlutterSecureStorage _storage;

  @override
  Future<String?> readClientId(String provider) => _storage.read(key: 'jerry.mail.$provider.client_id');

  @override
  Future<void> writeClientId(String provider, String clientId) {
    return _storage.write(key: 'jerry.mail.$provider.client_id', value: clientId);
  }

  @override
  Future<MailTokens?> readTokens(String provider) async {
    final raw = await _storage.read(key: 'jerry.mail.$provider.tokens');
    if (raw == null || raw.isEmpty) {
      return null;
    }
    final decoded = jsonDecode(raw);
    if (decoded is! Map || decoded['access_token'] is! String) {
      return null;
    }
    return MailTokens(accessToken: decoded['access_token'] as String, refreshToken: decoded['refresh_token'] as String?);
  }

  @override
  Future<void> writeTokens(String provider, MailTokens tokens) {
    return _storage.write(
      key: 'jerry.mail.$provider.tokens',
      value: jsonEncode({'access_token': tokens.accessToken, 'refresh_token': tokens.refreshToken}),
    );
  }
}
