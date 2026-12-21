import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:http/http.dart' as http;

import '../messages/oauth.dart';
import '../schedule/engines.dart';

/// Official OAuth client ids and tokens. Fields start empty. Tokens stay in the keystore.
class ConnectAccountsScreen extends StatefulWidget {
  const ConnectAccountsScreen({super.key, this.storage});

  final FlutterSecureStorage? storage;

  @override
  State<ConnectAccountsScreen> createState() => _ConnectAccountsScreenState();
}

class _ConnectAccountsScreenState extends State<ConnectAccountsScreen> {
  final _youtube = TextEditingController();
  final _instagram = TextEditingController();
  final _linkedin = TextEditingController();
  final _secret = TextEditingController();
  String _status = 'Not connected. Posts stay at not posted: account not connected.';

  FlutterSecureStorage get _store => widget.storage ?? const FlutterSecureStorage();

  @override
  void dispose() {
    _youtube.dispose();
    _instagram.dispose();
    _linkedin.dispose();
    _secret.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    await _store.write(key: 'jerry.post.youtube.client_id', value: _youtube.text.trim());
    await _store.write(key: 'jerry.post.instagram.client_id', value: _instagram.text.trim());
    await _store.write(key: 'jerry.post.linkedin.client_id', value: _linkedin.text.trim());
    if (_secret.text.trim().isNotEmpty) {
      await _store.write(key: 'jerry.post.client_secret', value: _secret.text.trim());
    }
    if (!mounted) {
      return;
    }
    setState(() => _status = 'Client ids saved in the device keystore. No token was stored yet.');
  }

  Future<void> _signIn(String provider) async {
    await _save();
    final clientId = switch (provider) {
      'youtube' => _youtube.text.trim(),
      'instagram' => _instagram.text.trim(),
      _ => _linkedin.text.trim(),
    };
    if (clientId.isEmpty) {
      setState(() => _status = 'Add the client id before sign-in. Nothing was connected.');
      return;
    }
    final pkce = createPkce();
    final desktop = !kIsWeb && defaultTargetPlatform != TargetPlatform.android;
    final redirect = desktop ? 'http://127.0.0.1:8765/oauth' : 'app.jerry.jerry://oauth';
    final url = postAuthorizeUrl(provider: provider, clientId: clientId, challenge: pkce.challenge, state: 'jerry', redirectUri: redirect);
    await WakeNative.openExternal(url);
    final code = desktop ? await _loopbackCode() : await _androidCode();
    if (code == null || code.isEmpty) {
      setState(() => _status = 'Sign-in did not return a code. Nothing was stored.');
      return;
    }
    final tokens = await exchangePostCode(
      provider: provider,
      clientId: clientId,
      code: code,
      verifier: pkce.verifier,
      redirectUri: redirect,
      clientSecret: _secret.text.trim(),
    );
    if (tokens == null) {
      setState(() => _status = 'The provider did not return a token.');
      return;
    }
    await _store.write(key: 'jerry.post.$provider.tokens', value: jsonEncode(tokens));
    if (!mounted) {
      return;
    }
    setState(() => _status = 'Connected. The token stays in the device keystore.');
  }

  Future<String?> _loopbackCode() async {
    final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 8765);
    try {
      final request = await server.first.timeout(const Duration(minutes: 3));
      final code = request.uri.queryParameters['code'];
      request.response
        ..statusCode = 200
        ..write('You can return to Jerry.');
      await request.response.close();
      return code;
    } on TimeoutException {
      return null;
    } finally {
      await server.close(force: true);
    }
  }

  Future<String?> _androidCode() async {
    const channel = MethodChannel('jerry/device');
    for (var attempt = 0; attempt < 90; attempt++) {
      final raw = await channel.invokeMethod<String>('consumeOauthRedirect');
      if (raw != null && raw.contains('code=')) {
        return Uri.parse(raw).queryParameters['code'];
      }
      await Future<void>.delayed(const Duration(seconds: 1));
    }
    return null;
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Connect accounts')),
      body: ListView(
        padding: const EdgeInsets.all(20),
        children: [
          const Text('YouTube, Instagram, and LinkedIn use their official APIs. Jerry does not post through a browser. Tokens stay encrypted in the device keystore.'),
          const SizedBox(height: 12),
          TextField(key: const Key('youtube-client-id'), controller: _youtube, decoration: const InputDecoration(labelText: 'YouTube client id')),
          TextField(key: const Key('instagram-client-id'), controller: _instagram, decoration: const InputDecoration(labelText: 'Instagram client id')),
          TextField(key: const Key('linkedin-client-id'), controller: _linkedin, decoration: const InputDecoration(labelText: 'LinkedIn client id')),
          const SizedBox(height: 12),
          TextField(key: const Key('post-client-secret'), controller: _secret, obscureText: true, decoration: const InputDecoration(labelText: 'Client secret, if the provider requires one')),
          FilledButton(key: const Key('save-post-accounts'), onPressed: _save, child: const Text('Save client ids')),
          const SizedBox(height: 8),
          OutlinedButton(key: const Key('sign-in-youtube'), onPressed: () => _signIn('youtube'), child: const Text('Sign in to YouTube')),
          OutlinedButton(key: const Key('sign-in-instagram'), onPressed: () => _signIn('instagram'), child: const Text('Sign in to Instagram')),
          OutlinedButton(key: const Key('sign-in-linkedin'), onPressed: () => _signIn('linkedin'), child: const Text('Sign in to LinkedIn')),
          const SizedBox(height: 8),
          Text(_status, key: const Key('post-account-status')),
        ],
      ),
    );
  }
}

const youtubeUploadScope = 'https://www.googleapis.com/auth/youtube.upload';
const instagramPublishScope = 'instagram_content_publish';
const linkedinShareScope = 'w_member_social';

String postAuthorizeUrl({
  required String provider,
  required String clientId,
  required String challenge,
  required String state,
  required String redirectUri,
}) {
  final scopes = {
    'youtube': youtubeUploadScope,
    'instagram': 'instagram_basic instagram_content_publish pages_show_list',
    'linkedin': 'openid profile $linkedinShareScope',
  };
  final bases = {
    'youtube': 'https://accounts.google.com/o/oauth2/v2/auth',
    'instagram': 'https://www.facebook.com/v21.0/dialog/oauth',
    'linkedin': 'https://www.linkedin.com/oauth/v2/authorization',
  };
  final query = {
    'client_id': clientId,
    'redirect_uri': redirectUri,
    'response_type': 'code',
    'scope': scopes[provider]!,
    'state': state,
    'code_challenge': challenge,
    'code_challenge_method': 'S256',
    if (provider == 'youtube') 'access_type': 'offline',
    if (provider == 'youtube') 'prompt': 'consent',
  };
  return '${bases[provider]}?${query.entries.map((entry) => '${Uri.encodeQueryComponent(entry.key)}=${Uri.encodeQueryComponent(entry.value)}').join('&')}';
}

Future<Map<String, String>?> exchangePostCode({
  required String provider,
  required String clientId,
  required String code,
  required String verifier,
  required String redirectUri,
  required String clientSecret,
}) async {
  final urls = {
    'youtube': 'https://oauth2.googleapis.com/token',
    'instagram': 'https://graph.facebook.com/v21.0/oauth/access_token',
    'linkedin': 'https://www.linkedin.com/oauth/v2/accessToken',
  };
  final response = await http.post(
    Uri.parse(urls[provider]!),
    headers: {'Content-Type': 'application/x-www-form-urlencoded'},
    body: {
      'grant_type': 'authorization_code',
      'code': code,
      'redirect_uri': redirectUri,
      'client_id': clientId,
      'code_verifier': verifier,
      if (clientSecret.isNotEmpty) 'client_secret': clientSecret,
    },
  );
  final decoded = jsonDecode(response.body);
  if (decoded is! Map || decoded['access_token'] is! String) {
    return null;
  }
  return {
    'access_token': decoded['access_token'] as String,
    'refresh_token': decoded['refresh_token']?.toString() ?? '',
  };
}

Future<Map<String, String>?> refreshPostToken({
  required String provider,
  required String clientId,
  required String refreshToken,
  required String clientSecret,
}) async {
  final urls = {
    'youtube': 'https://oauth2.googleapis.com/token',
    'instagram': 'https://graph.facebook.com/v21.0/oauth/access_token',
    'linkedin': 'https://www.linkedin.com/oauth/v2/accessToken',
  };
  final response = await http.post(
    Uri.parse(urls[provider]!),
    headers: {'Content-Type': 'application/x-www-form-urlencoded'},
    body: {
      'grant_type': 'refresh_token',
      'refresh_token': refreshToken,
      'client_id': clientId,
      if (clientSecret.isNotEmpty) 'client_secret': clientSecret,
    },
  );
  final decoded = jsonDecode(response.body);
  if (decoded is! Map || decoded['access_token'] is! String) {
    return null;
  }
  return {
    'access_token': decoded['access_token'] as String,
    'refresh_token': decoded['refresh_token']?.toString() ?? refreshToken,
  };
}
