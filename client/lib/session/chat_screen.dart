import 'package:flutter/material.dart';

import '../api/jerry_api.dart';
import 'token_store.dart';

class ChatScreen extends StatefulWidget {
  const ChatScreen({super.key, required this.api, required this.session, this.modelStore, this.targetDeviceId});

  final JerryApi api;
  final AccountSession session;
  final ModelStore? modelStore;
  final String? targetDeviceId;

  @override
  State<ChatScreen> createState() => _ChatScreenState();
}

class _ChatLine {
  const _ChatLine({required this.role, required this.text});

  final String role;
  final String text;
}

class _ChatScreenState extends State<ChatScreen> {
  final _text = TextEditingController();
  final _lines = <_ChatLine>[];
  var _sending = false;
  String? _error;

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Scaffold(
      appBar: AppBar(title: const Text('Chat')),
      body: SafeArea(
        child: Align(
          alignment: Alignment.topCenter,
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 640),
            child: Column(
              children: [
                Expanded(
                  child: ListView(
                    key: const Key('chat-transcript'),
                    padding: const EdgeInsets.fromLTRB(20, 12, 20, 12),
                    children: [
                      Text(
                        'Text for now. The reply follows the name, personality, and voice you chose. Without a model, chat says so instead of guessing.',
                        style: text.bodyMedium,
                      ),
                      const SizedBox(height: 12),
                      if (_lines.isEmpty)
                        Text('No messages yet.', style: text.bodyLarge)
                      else
                        for (final line in _lines)
                          Padding(
                            padding: const EdgeInsets.only(bottom: 12),
                            child: Align(
                              alignment: line.role == 'user' ? Alignment.centerRight : Alignment.centerLeft,
                              child: ConstrainedBox(
                                constraints: const BoxConstraints(maxWidth: 460),
                                child: DecoratedBox(
                                  decoration: BoxDecoration(
                                    color: line.role == 'user'
                                        ? Theme.of(context).colorScheme.primaryContainer
                                        : Theme.of(context).colorScheme.surfaceContainerHighest,
                                    borderRadius: BorderRadius.circular(12),
                                  ),
                                  child: Padding(
                                    padding: const EdgeInsets.all(12),
                                    child: Text(line.text, style: text.bodyLarge),
                                  ),
                                ),
                              ),
                            ),
                          ),
                      if (_error != null)
                        Text(_error!, style: text.bodyLarge?.copyWith(color: Theme.of(context).colorScheme.error)),
                    ],
                  ),
                ),
                Padding(
                  padding: const EdgeInsets.fromLTRB(20, 0, 20, 16),
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.end,
                    children: [
                      Expanded(
                        child: TextField(
                          key: const Key('chat-field'),
                          controller: _text,
                          minLines: 1,
                          maxLines: 4,
                          textInputAction: TextInputAction.send,
                          onSubmitted: (_) => _send(),
                          decoration: const InputDecoration(
                            labelText: 'Message',
                            border: OutlineInputBorder(),
                          ),
                        ),
                      ),
                      const SizedBox(width: 8),
                      FilledButton(
                        onPressed: _sending ? null : _send,
                        child: Text(_sending ? 'Sending' : 'Send'),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Future<void> _send() async {
    final text = _text.text.trim();
    if (text.isEmpty || _sending) {
      return;
    }
    setState(() {
      _sending = true;
      _error = null;
      _lines.add(_ChatLine(role: 'user', text: text));
      _text.clear();
    });
    try {
      final stored = await widget.modelStore?.read();
      final reply = await widget.api.sendChat(
        widget.session,
        text: text,
        model: stored?.requestBody,
        targetDeviceId: widget.targetDeviceId,
      );
      if (!mounted) {
        return;
      }
      setState(() => _lines.add(_ChatLine(role: 'assistant', text: reply.reply)));
    } on ApiException catch (error) {
      if (mounted) {
        setState(() => _error = error.message);
      }
    } finally {
      if (mounted) {
        setState(() => _sending = false);
      }
    }
  }
}
