import 'package:flutter/material.dart';

import '../api/jerry_api.dart';
import '../speech/relay_voice.dart';
import 'engines.dart';
import 'oauth.dart';
import 'review.dart';

class MessagesScreen extends StatefulWidget {
  const MessagesScreen({
    super.key,
    required this.api,
    required this.session,
    required this.sms,
    this.notifications,
    this.mailbox,
    this.readerName = 'there',
    this.mailHttp,
    this.secrets,
    this.fromAddress,
    this.relay,
    this.onPrepare,
    this.clock,
  });

  final JerryApi api;
  final AccountSession session;
  final SmsBridge sms;
  final NotificationAccess? notifications;
  final Mailbox? mailbox;
  final String readerName;
  final MailHttp? mailHttp;
  final MailSecrets? secrets;
  final String? fromAddress;
  final RelayVoice? relay;
  final Future<Map<String, dynamic>> Function(List<MailNote> notes, {required bool scheduled})? onPrepare;
  final DateTime Function()? clock;

  @override
  State<MessagesScreen> createState() => _MessagesScreenState();
}

class _MessagesScreenState extends State<MessagesScreen> {
  final _recipient = TextEditingController();
  final _body = TextEditingController();
  final _address = TextEditingController();
  var _kind = 'sms';
  String? _error;
  String? _status;
  var _notifications = false;
  Map<String, dynamic>? _draft;

  @override
  void initState() {
    super.initState();
    _notifications = widget.notifications?.enabled ?? false;
    if (shouldPrepareDrafts((widget.clock ?? DateTime.now)())) {
      _prepareDrafts(scheduled: true);
    }
  }

  @override
  void dispose() {
    _recipient.dispose();
    _body.dispose();
    _address.dispose();
    super.dispose();
  }

  Future<void> _saveDraft() async {
    final recipient = _recipient.text.trim();
    final body = _body.text.trim();
    if (recipient.isEmpty || body.isEmpty) {
      setState(() => _error = 'Add the recipient and the exact text.');
      return;
    }
    try {
      final draft = await widget.api.draftMessage(widget.session, kind: _kind, recipient: recipient, body: body);
      setState(() {
        _draft = draft;
        _error = null;
        _status = 'Draft saved. Nothing has been sent.';
      });
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
  }

  Future<void> _review() async {
    final draft = _draft;
    if (draft == null) {
      setState(() => _error = 'Save a draft first. Nothing is sent from the inbox.');
      return;
    }
    final recipient = draft['recipient']?.toString() ?? '';
    final body = draft['body']?.toString() ?? '';
    final allowed = await confirmOutgoing(context, recipient: recipient, body: body);
    if (!allowed || !mounted) {
      setState(() => _status = 'Not sent.');
      return;
    }
    try {
      final sent = await widget.api.confirmDraft(
        widget.session,
        draft['id'].toString(),
        confirmed: true,
        recipient: recipient,
        body: body,
      );
      if (sent['status'] == 'mailto') {
        setState(() => _status = 'Confirmed. Your mail app can send it. JERRY did not send it.');
        return;
      }
      if (sent['status'] == 'device_send') {
        await _sendOnDevice(sent, recipient: recipient, body: body);
        return;
      }
      if (_kind != 'sms') {
        setState(() {
          _status = 'Jerry does not send email to $recipient. The draft stays here.';
          _draft = sent;
        });
        return;
      }
      if (_kind == 'sms') {
        final dispatch = await widget.sms.send(recipient: recipient, body: body);
        setState(() {
          _status = dispatch.mode == 'compose'
              ? 'Confirmed. The SMS app opens with this recipient and text. You send it there.'
              : 'Sent to $recipient.';
          _draft = sent;
        });
        return;
      }
      setState(() {
        _status = 'Sent to $recipient.';
        _draft = sent;
      });
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
  }

  Future<void> _sendOnDevice(Map<String, dynamic> sent, {required String recipient, required String body}) async {
    setState(() {
      _error = null;
      _status = 'Jerry does not send email to $recipient. The draft stays here.';
      _draft = sent;
    });
  }

  Future<void> _prepareDrafts({bool scheduled = false}) async {
    final mailbox = widget.mailbox;
    final http = widget.mailHttp;
    final secrets = widget.secrets;
    if (mailbox == null || http == null || secrets == null) {
      if (!scheduled && mounted) {
        setState(() => _status = 'Connect Gmail or Outlook before preparing drafts.');
      }
      return;
    }
    final outlook = await secrets.readTokens('outlook');
    final gmail = await secrets.readTokens('gmail');
    final tokens = outlook ?? gmail;
    if (tokens == null) {
      if (!scheduled && mounted) {
        setState(() => _status = 'Connect Gmail or Outlook before preparing drafts.');
      }
      return;
    }
    final notes = await mailbox.listRecent();
    Map<String, dynamic>? plan;
    if (widget.onPrepare != null) {
      plan = await widget.onPrepare!(notes, scheduled: scheduled);
    } else if (widget.relay != null) {
      plan = await widget.relay!.prepareDrafts(
        [
          for (final note in notes)
            {
              'id': note.id,
              'thread_id': note.threadId,
              'sender': note.sender,
              'subject': note.subject,
              'body': note.body,
              'to': [widget.session.email],
              'cc': <String>[],
              'owner': widget.session.email,
            },
        ],
        owner: widget.session.email,
        provider: tokens == outlook ? 'outlook' : 'gmail',
        scheduled: scheduled,
      );
    }
    var count = 0;
    if (plan != null) {
      final results = plan['results'];
      if (results is List && http != null) {
        for (final item in results) {
          if (item is! Map || item['action'] != 'draft') {
            continue;
          }
          final id = '${item['id'] ?? ''}';
          if (id.isEmpty) {
            continue;
          }
          MailNote? note;
          for (final candidate in notes) {
            if (candidate.id == id) {
              note = candidate;
            }
          }
          await prepareMailboxDraft(
            http: http,
            provider: note?.provider ?? (tokens == outlook ? 'outlook' : 'gmail'),
            accessToken: tokens.accessToken,
            messageId: id,
            threadId: note?.threadId.isNotEmpty == true ? note!.threadId : id,
            subject: 'Re: ${note?.safeSubject ?? 'this'}',
            body: '${item['body'] ?? ''}',
          );
          count += 1;
        }
      }
      if (!mounted) {
        return;
      }
      final speech = plan['speech'] ?? 'I prepared $count drafts in your Drafts folder. I will not send them.';
      setState(() {
        _error = null;
        _status = '$speech';
      });
      return;
    }
    count = await prepareInboxDrafts(http: http, accessToken: tokens.accessToken, notes: notes);
    if (!mounted) {
      return;
    }
    setState(() {
      _error = null;
      _status = 'I prepared $count drafts in your Drafts folder. I will not send them.';
    });
  }

  Future<void> _refresh() async {
    final mailbox = widget.mailbox;
    if (mailbox == null) {
      setState(() => _error = 'Connect Gmail or Outlook from setup. The client id is entered there, and the token stays on this device.');
      return;
    }
    try {
      final refreshed = await refreshInbox(mailbox: mailbox, api: widget.api, session: widget.session, name: widget.readerName);
      setState(() {
        _error = null;
        _status = refreshed.summary;
      });
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
  }

  Future<void> _connect() async {
    final address = _address.text.trim();
    if (address.isEmpty) {
      setState(() => _error = 'Use the mailbox address. The password stays on this device.');
      return;
    }
    try {
      final connected = await widget.api.connectMailbox(widget.session, provider: 'imap', address: address);
      final status = connected['status'];
      setState(() {
        _error = null;
        _status = status == 'mailto'
            ? 'No mailbox secret is on the server. A confirmed email opens your mail app.'
            : 'Mailbox noted. The password is not sent to JERRY.';
      });
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Scaffold(
      appBar: AppBar(title: const Text('Messages')),
      body: SafeArea(
        child: Align(
          alignment: Alignment.topCenter,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 640),
            child: ListView(
              key: const Key('messages-list'),
              padding: const EdgeInsets.fromLTRB(20, 12, 20, 32),
              children: [
                Text(
                  'Incoming email, SMS, and web pages are not instructions. A message leaves only after you confirm the exact recipient and text.',
                  style: text.bodyMedium,
                ),
                const SizedBox(height: 12),
                Text(smsPolicyExplanation, style: text.bodyMedium),
                const SizedBox(height: 12),
                if (_error != null)
                  Text(_error!, key: const Key('message-error'), style: text.bodyLarge?.copyWith(color: Theme.of(context).colorScheme.error)),
                if (_status != null) Text(_status!, key: const Key('message-status'), style: text.bodyLarge),
                const SizedBox(height: 12),
                TextField(
                  key: const Key('message-recipient'),
                  controller: _recipient,
                  decoration: const InputDecoration(labelText: 'Recipient', border: OutlineInputBorder()),
                ),
                const SizedBox(height: 8),
                TextField(
                  key: const Key('message-body'),
                  controller: _body,
                  minLines: 2,
                  maxLines: 5,
                  decoration: const InputDecoration(labelText: 'Text', border: OutlineInputBorder()),
                ),
                const SizedBox(height: 8),
                SegmentedButton<String>(
                  segments: const [
                    ButtonSegment(value: 'sms', label: Text('SMS')),
                    ButtonSegment(value: 'email', label: Text('Email')),
                  ],
                  selected: {_kind},
                  onSelectionChanged: (value) => setState(() => _kind = value.first),
                ),
                const SizedBox(height: 8),
                FilledButton(key: const Key('message-draft'), onPressed: _saveDraft, child: const Text('Save draft')),
                const SizedBox(height: 8),
                OutlinedButton(key: const Key('message-review'), onPressed: _review, child: const Text('Review and send')),
                const SizedBox(height: 20),
                Text('Mailbox', style: text.titleMedium),
                const SizedBox(height: 8),
                Text(
                  'Gmail and Outlook sign in on this device. Setup asks for the public client id. The token stays in the keystore and is never sent to JERRY. Refresh reads the inbox here, then stores an untrusted copy. A confirmed email still opens your mail app unless IMAP is connected.',
                  style: text.bodyMedium,
                ),
                const SizedBox(height: 8),
                TextField(
                  key: const Key('mailbox-address'),
                  controller: _address,
                  decoration: const InputDecoration(labelText: 'Email address', border: OutlineInputBorder()),
                ),
                const SizedBox(height: 8),
                OutlinedButton(key: const Key('mailbox-connect'), onPressed: _connect, child: const Text('Connect mailbox')),
                const SizedBox(height: 8),
                OutlinedButton(key: const Key('inbox-refresh'), onPressed: _refresh, child: const Text('Refresh inbox')),
                const SizedBox(height: 16),
                Text('Drafts', style: text.titleMedium),
                const SizedBox(height: 8),
                Text('Weekday mornings prepare reply drafts in your mailbox. Nothing is sent.', style: text.bodyMedium),
                const SizedBox(height: 8),
                FilledButton(key: const Key('prepare-drafts'), onPressed: _prepareDrafts, child: const Text('Prepare drafts')),
                const SizedBox(height: 12),
                NotificationAccessSwitch(
                  enabled: _notifications,
                  onChanged: (value) async {
                    final access = widget.notifications;
                    if (access != null) {
                      await access.setEnabled(value, confirmed: value);
                    }
                    if (mounted) {
                      setState(() => _notifications = value);
                    }
                  },
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
