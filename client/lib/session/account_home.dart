import 'package:flutter/material.dart';
import 'package:qr_flutter/qr_flutter.dart';

import '../api/jerry_api.dart';

class AccountHome extends StatefulWidget {
  const AccountHome({super.key, required this.api, required this.session, required this.onSignedOut});

  final JerryApi api;
  final AccountSession session;
  final VoidCallback onSignedOut;

  @override
  State<AccountHome> createState() => _AccountHomeState();
}

class _AccountHomeState extends State<AccountHome> {
  PairingTicket? _ticket;
  final _pairCode = TextEditingController();
  final _command = TextEditingController(text: 'Find budget.pdf on my laptop.');
  final _householdName = TextEditingController(text: 'Home');
  final _rename = TextEditingController();
  String? _renameId;
  List<AccountDevice> _devices = const [];
  String? _targetId;
  bool _acceptFee = false;
  String? _status;
  String? _error;

  @override
  void initState() {
    super.initState();
    _loadDevices();
  }

  @override
  void dispose() {
    _pairCode.dispose();
    _command.dispose();
    _householdName.dispose();
    _rename.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final session = widget.session;
    return Scaffold(
      appBar: AppBar(title: const Text('JERRY')),
      body: SafeArea(
        child: Align(
          alignment: Alignment.topCenter,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 560),
            child: ListView(
              key: const Key('account-home-list'),
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
              children: [
                Text('Signed in', style: text.headlineSmall),
                const SizedBox(height: 8),
                Text(session.email, style: text.bodyLarge),
                const SizedBox(height: 8),
                Text(
                  'Assistant ${session.assistantId ?? 'not issued yet'}. The same identity follows this account onto every paired device.',
                  style: text.bodyLarge,
                ),
                const SizedBox(height: 16),
                Text('Devices', style: text.titleMedium),
                const SizedBox(height: 8),
                Text(
                  'Pick the laptop this phone should command. The newest paired laptop is selected until you choose another. A base plan includes one phone and one laptop. Another device, or a replacement, asks you to accept the fee before it is paired.',
                  style: text.bodyMedium,
                ),
                const SizedBox(height: 8),
                for (final device in _devices.where((item) => !item.revoked))
                  Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(device.name, style: text.titleSmall),
                        Text('${device.role} · ${device.platform}', style: text.bodyMedium),
                        Wrap(
                          spacing: 8,
                          children: [
                            TextButton(
                              onPressed: () => setState(() {
                                _renameId = device.id;
                                _rename.text = device.name;
                              }),
                              child: const Text('Rename'),
                            ),
                            TextButton(onPressed: () => _remove(device), child: const Text('Remove')),
                          ],
                        ),
                      ],
                    ),
                  ),
                if (_renameId != null) ...[
                  TextField(
                    key: const Key('rename-device-field'),
                    controller: _rename,
                    decoration: const InputDecoration(labelText: 'New device name', border: OutlineInputBorder()),
                  ),
                  const SizedBox(height: 8),
                  OutlinedButton(onPressed: _saveName, child: const Text('Save name')),
                ],
                const SizedBox(height: 8),
                FilledButton(onPressed: _showCode, child: const Text('Add a device')),
                if (_ticket != null) ...[
                  const SizedBox(height: 12),
                  Text(_ticket!.code, key: const Key('pairing-code'), style: text.displaySmall),
                  const SizedBox(height: 8),
                  Center(
                    child: QrImageView(
                      data: _ticket!.qrPayload,
                      size: 180,
                      backgroundColor: Colors.white,
                    ),
                  ),
                  const SizedBox(height: 8),
                  SelectableText(_ticket!.qrPayload),
                ],
                const SizedBox(height: 20),
                Text('Pair this device', style: text.titleMedium),
                const SizedBox(height: 8),
                TextField(
                  key: const Key('pair-code-field'),
                  controller: _pairCode,
                  decoration: const InputDecoration(labelText: 'Pairing code', border: OutlineInputBorder()),
                ),
                const SizedBox(height: 8),
                CheckboxListTile(
                  contentPadding: EdgeInsets.zero,
                  value: _acceptFee,
                  onChanged: (value) => setState(() => _acceptFee = value ?? false),
                  title: const Text('Accept the extra-device or transfer fee'),
                  controlAffinity: ListTileControlAffinity.leading,
                ),
                OutlinedButton(onPressed: _pair, child: const Text('Pair laptop')),
                const SizedBox(height: 20),
                Text('Ask the laptop', style: text.titleMedium),
                const SizedBox(height: 8),
                Text(
                  'The phone sends a signed command through the relay. The laptop confirms anything risky, runs it, and the result comes back here, including when you are away from home.',
                  style: text.bodyMedium,
                ),
                const SizedBox(height: 8),
                DropdownButton<String>(
                  key: const Key('laptop-device-field'),
                  isExpanded: true,
                  value: _laptopValue(),
                  hint: const Text('Choose a laptop'),
                  items: [
                    for (final laptop in _devices.where((item) => item.role == 'laptop' && item.trusted && !item.revoked))
                      DropdownMenuItem(value: laptop.id, child: Text(laptop.name)),
                  ],
                  onChanged: (value) => setState(() => _targetId = value),
                ),
                const SizedBox(height: 8),
                TextField(
                  key: const Key('laptop-command-field'),
                  controller: _command,
                  decoration: const InputDecoration(labelText: 'Command', border: OutlineInputBorder()),
                ),
                const SizedBox(height: 8),
                FilledButton(onPressed: _send, child: const Text('Send to laptop')),
                if (_status != null) ...[
                  const SizedBox(height: 12),
                  Text(_status!, key: const Key('relay-status'), style: text.bodyLarge),
                ],
                if (_error != null) ...[
                  const SizedBox(height: 12),
                  Text(_error!, style: text.bodyLarge?.copyWith(color: Theme.of(context).colorScheme.error)),
                ],
                const SizedBox(height: 20),
                Text('Household', style: text.titleMedium),
                const SizedBox(height: 8),
                Text(
                  'Each person keeps a separate assistant, memory, and permissions. A shared space stays off until this household opts in.',
                  style: text.bodyMedium,
                ),
                const SizedBox(height: 8),
                TextField(
                  key: const Key('household-name'),
                  controller: _householdName,
                  decoration: const InputDecoration(labelText: 'Household name', border: OutlineInputBorder()),
                ),
                const SizedBox(height: 8),
                OutlinedButton(onPressed: _createHousehold, child: const Text('Create household')),
                const SizedBox(height: 16),
                TextButton(onPressed: widget.onSignedOut, child: const Text('Sign out')),
              ],
            ),
          ),
        ),
      ),
    );
  }

  String? _laptopValue() {
    final laptops = _devices.where((item) => item.role == 'laptop' && item.trusted && !item.revoked);
    if (_targetId != null && laptops.any((item) => item.id == _targetId)) {
      return _targetId;
    }
    return null;
  }

  Future<void> _loadDevices() async {
    try {
      final roster = await widget.api.listDevices(widget.session);
      if (!mounted) {
        return;
      }
      setState(() {
        _devices = roster.devices;
        _targetId = roster.defaultTargetId ?? _targetId;
        _error = null;
      });
    } on ApiException catch (error) {
      if (mounted) {
        setState(() => _error = error.message);
      }
    }
  }

  Future<void> _saveName() async {
    final id = _renameId;
    if (id == null) {
      return;
    }
    try {
      await widget.api.renameDevice(widget.session, id, _rename.text.trim());
      setState(() {
        _renameId = null;
        _status = 'Device renamed.';
        _error = null;
      });
      await _loadDevices();
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
  }

  Future<void> _remove(AccountDevice device) async {
    try {
      await widget.api.revokeDevice(widget.session, device.id);
      if (device.id == widget.session.deviceId) {
        widget.onSignedOut();
        return;
      }
      setState(() {
        _status = '${device.name} was removed. Its seat has lapsed.';
        _error = null;
      });
      await _loadDevices();
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
  }

  Future<void> _showCode() async {
    try {
      final ticket = await widget.api.createPairingCode(widget.session);
      setState(() {
        _ticket = ticket;
        _error = null;
      });
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
  }

  Future<void> _pair() async {
    try {
      await widget.api.pair(
        code: _pairCode.text.trim(),
        deviceName: 'Laptop',
        platform: 'macos',
        acceptFee: _acceptFee,
      );
      setState(() {
        _status = 'Laptop paired. It now shares this account.';
        _error = null;
      });
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
  }

  Future<void> _createHousehold() async {
    try {
      final household = await widget.api.createHousehold(widget.session, _householdName.text.trim());
      setState(() {
        _status = '${household.name} is ready. ${household.memberCount} profile so far. Add a child or another adult from a paired device.';
        _error = null;
      });
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
  }

  Future<void> _send() async {
    final target = _laptopValue();
    final parsed = _parse(_command.text.trim());
    if (target == null) {
      setState(() => _error = 'Pick a laptop first.');
      return;
    }
    if (parsed == null) {
      setState(() => _error = 'Say a direct command, such as “Find budget.pdf on my laptop.”');
      return;
    }
    try {
      final sent = await widget.api.sendCommand(
        session: widget.session,
        targetDeviceId: target,
        name: parsed.$1,
        args: parsed.$2,
        utterance: _command.text.trim(),
      );
      final done = await widget.api.fetchCommand(widget.session, sent.commandId);
      setState(() {
        _status = done.result ?? 'The laptop has the command (${sent.status}).';
        _error = null;
      });
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
  }

  (String, Map<String, String>)? _parse(String text) {
    final openApp = RegExp(r'^open ([a-zA-Z0-9][a-zA-Z0-9 ._-]{0,40}) on my laptop\.?$', caseSensitive: false);
    final openUrl = RegExp(r'^open (https?://\S+) on my laptop\.?$', caseSensitive: false);
    final find = RegExp(r'^find (?:the file )?([a-zA-Z0-9][a-zA-Z0-9 ._-]{0,80}) on my laptop\.?$', caseSensitive: false);
    final send = RegExp(r'^send ([a-zA-Z0-9][a-zA-Z0-9 ._-]{0,80}) to my phone\.?$', caseSensitive: false);
    final app = openApp.firstMatch(text);
    if (app != null) {
      return ('open_app', {'name': app.group(1)!.trim()});
    }
    final url = openUrl.firstMatch(text);
    if (url != null) {
      return ('open_url', {'url': url.group(1)!.trim()});
    }
    final found = find.firstMatch(text);
    if (found != null) {
      return ('find_file', {'name': found.group(1)!.trim()});
    }
    final sent = send.firstMatch(text);
    if (sent != null) {
      return ('send_file', {'name': sent.group(1)!.trim()});
    }
    return null;
  }
}
