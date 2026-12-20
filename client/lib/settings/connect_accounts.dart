import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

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
  String _status = 'Not connected. Posts stay at not posted: account not connected.';

  FlutterSecureStorage get _store => widget.storage ?? const FlutterSecureStorage();

  @override
  void dispose() {
    _youtube.dispose();
    _instagram.dispose();
    _linkedin.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    await _store.write(key: 'jerry.post.youtube.client_id', value: _youtube.text.trim());
    await _store.write(key: 'jerry.post.instagram.client_id', value: _instagram.text.trim());
    await _store.write(key: 'jerry.post.linkedin.client_id', value: _linkedin.text.trim());
    if (!mounted) {
      return;
    }
    setState(() => _status = 'Client ids saved in the device keystore. No token was stored yet.');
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
          FilledButton(key: const Key('save-post-accounts'), onPressed: _save, child: const Text('Save client ids')),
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
