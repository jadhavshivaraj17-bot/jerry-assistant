import 'dart:async';

import 'package:flutter/material.dart';

import '../api/jerry_api.dart';
import '../device/control.dart';
import '../files/catalog.dart';
import '../messages/review.dart';
import '../schedule/engines.dart';
import '../speech/mic_prompt.dart';
import '../speech/speech_engine.dart';
import '../speech/speech_preview.dart';
import '../studio/vault.dart';
import 'chat_coordinator.dart';
import 'device_llm.dart';
import 'token_store.dart';

class ChatScreen extends StatefulWidget {
  const ChatScreen({
    super.key,
    required this.api,
    required this.session,
    this.modelStore,
    this.vault,
    this.targetDeviceId,
    this.deviceLlm,
    this.speech,
    this.speechToText,
    this.speed = 1,
    this.pitch = 1,
    this.wakePhrase,
    this.initialText,
    this.notifier,
    this.alarms,
    this.calendar,
    this.phone,
    this.files,
  });

  final JerryApi api;
  final AccountSession session;
  final ModelStore? modelStore;
  final ProviderVaultStore? vault;
  final String? targetDeviceId;
  final DeviceLlm? deviceLlm;
  final SpeechPreview? speech;
  final SpeechToTextEngine? speechToText;
  final double speed;
  final double pitch;
  final String? wakePhrase;
  final String? initialText;
  final LocalNotifier? notifier;
  final AlarmScheduler? alarms;
  final DeviceCalendar? calendar;
  final PhoneControls? phone;
  final FileCatalog? files;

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
  var _explainedMic = false;
  String? _error;
  List<Map<String, dynamic>> _reviews = const [];

  @override
  void initState() {
    super.initState();
    final initial = widget.initialText;
    if (initial != null && initial.trim().isNotEmpty) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) {
          _text.text = initial;
          _send();
        }
      });
    }
  }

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
                        widget.wakePhrase == null || widget.wakePhrase!.isEmpty
                            ? 'Tap Talk and speak one phrase, or type. Replies use the voice you chose. The wake phrase stays off until you turn it on. Background listening is a separate choice and starts off.'
                            : 'Tap Talk and speak one phrase, or type. The wake phrase is ${widget.wakePhrase}. It stays off until you turn it on. With background listening on, saying the name answers by voice even when the window is closed.',
                        style: text.bodyMedium,
                      ),
                      const SizedBox(height: 12),
                      if (_reviews.isNotEmpty)
                        for (final draft in _reviews)
                          Padding(
                            padding: const EdgeInsets.only(bottom: 12),
                            child: OutlinedButton(
                              key: Key('review-${draft['id']}'),
                              onPressed: () => _confirmDraft(draft),
                              child: Text('Review to ${draft['recipient']}: ${draft['body']}'),
                            ),
                          ),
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
                      if (widget.speechToText != null) ...[
                        OutlinedButton(
                          key: const Key('chat-talk'),
                          onPressed: _sending ? null : _talk,
                          child: const Text('Talk'),
                        ),
                        const SizedBox(width: 8),
                      ],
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

  Future<void> _talk() async {
    final engine = widget.speechToText;
    if (engine == null || _sending) {
      return;
    }
    if (!engine.available) {
      setState(() => _error = 'This device has no speech recognition. You can type.');
      return;
    }
    if (!_explainedMic) {
      final allowed = await confirmMicrophone(context);
      if (!allowed || !mounted) {
        return;
      }
      _explainedMic = true;
    }
    final permission = await engine.requestPermission();
    if (!mounted) {
      return;
    }
    if (permission != MicPermission.granted) {
      setState(() => _error = 'The microphone stays off. You can type, and you can allow the microphone in system settings.');
      return;
    }
    final heard = await engine.listenOnce();
    if (!mounted || heard == null || heard.trim().isEmpty) {
      if (mounted) {
        setState(() => _error = "I didn't hear anything.");
      }
      return;
    }
    _text.text = heard;
    await _send();
  }

  Future<void> _confirmDraft(Map<String, dynamic> draft) async {
    final recipient = draft['recipient']?.toString() ?? '';
    final body = draft['body']?.toString() ?? '';
    final allowed = await confirmOutgoing(context, recipient: recipient, body: body);
    if (!allowed || !mounted) {
      return;
    }
    try {
      await widget.api.confirmDraft(widget.session, draft['id'].toString(), confirmed: true, recipient: recipient, body: body);
      setState(() {
        _reviews = [for (final item in _reviews) if (item['id'] != draft['id']) item];
        _lines.add(_ChatLine(role: 'assistant', text: 'Sent to $recipient.'));
      });
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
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
      final vault = await widget.vault?.read();
      final coordinator = ChatCoordinator(
        api: widget.api,
        deviceLlm: widget.deviceLlm,
        notifier: widget.notifier,
        alarms: widget.alarms,
        calendar: widget.calendar,
        phone: widget.phone,
        files: widget.files,
        timezone: deviceTimezoneOffset(),
      );
      final reply = await coordinator.send(
        widget.session,
        text: text,
        model: stored,
        targetDeviceId: widget.targetDeviceId,
        localProviders: vault?.providers ?? const [],
        search: vault?.search ?? const [],
        videoOrder: vault?.videoOrder ?? const [],
      );
      if (!mounted) {
        return;
      }
      setState(() {
        _lines.add(_ChatLine(role: 'assistant', text: reply));
        _reviews = List<Map<String, dynamic>>.from(coordinator.pendingDrafts);
      });
      final voice = widget.speech;
      if (voice != null && reply.isNotEmpty) {
        unawaited(
          voice
              .speak(reply, speed: widget.speed, pitch: widget.pitch)
              .timeout(const Duration(seconds: 20))
              .catchError((_) {}),
        );
      }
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
