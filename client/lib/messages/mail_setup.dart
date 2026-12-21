import 'package:flutter/material.dart';

import 'oauth.dart';

/// Setup asks for the public client ids. Nothing is filled in, and tokens are not collected here.
class MailClientForm extends StatefulWidget {
  const MailClientForm({super.key, required this.secrets});

  final MailSecrets secrets;

  @override
  State<MailClientForm> createState() => _MailClientFormState();
}

class _MailClientFormState extends State<MailClientForm> {
  final _gmail = TextEditingController();
  final _outlook = TextEditingController();
  String? _status;
  var _calendarWrite = false;

  @override
  void dispose() {
    _gmail.dispose();
    _outlook.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    final gmail = _gmail.text.trim();
    final outlook = _outlook.text.trim();
    if (gmail.isEmpty && outlook.isEmpty) {
      setState(() => _status = 'Add a client id, or skip email until you have one. Nothing was stored.');
      return;
    }
    if (gmail.isNotEmpty) {
      await widget.secrets.writeClientId('gmail', gmail);
    }
    if (outlook.isNotEmpty) {
      await widget.secrets.writeClientId('outlook', outlook);
    }
    await widget.secrets.writeClientId('calendar-write', _calendarWrite ? 'on' : 'off');
    setState(() => _status = _calendarWrite
        ? 'Client ids saved. The next calendar sign-in can ask for write access. Mail stays draft-only.'
        : 'Client ids saved on this device. The sign-in token stays in the keystore and is not sent to JERRY.');
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text('Mail sign-in', style: text.titleMedium),
        const SizedBox(height: 8),
        Text(
          'Gmail and Outlook sign in on this device with PKCE. Enter the public client id from your install. The field starts empty. The token never goes to the relay.',
          style: text.bodyMedium,
        ),
        const SizedBox(height: 8),
        TextField(
          key: const Key('gmail-client-id'),
          controller: _gmail,
          decoration: const InputDecoration(labelText: 'Gmail client id', border: OutlineInputBorder()),
        ),
        const SizedBox(height: 8),
        TextField(
          key: const Key('outlook-client-id'),
          controller: _outlook,
          decoration: const InputDecoration(labelText: 'Outlook client id', border: OutlineInputBorder()),
        ),
        const SizedBox(height: 8),
        SwitchListTile(
          key: const Key('calendar-write-switch'),
          contentPadding: EdgeInsets.zero,
          title: const Text('Allow calendar changes'),
          subtitle: const Text('Off until you turn it on. Mail stays draft-only. Invite mail still needs a separate confirmation.'),
          value: _calendarWrite,
          onChanged: (value) => setState(() => _calendarWrite = value),
        ),
        FilledButton(key: const Key('mail-client-save'), onPressed: _save, child: const Text('Save client ids')),
        if (_status != null) ...[const SizedBox(height: 8), Text(_status!, key: const Key('mail-client-status'))],
      ],
    );
  }
}
