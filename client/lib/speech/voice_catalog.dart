import 'package:flutter/material.dart';

import '../theme.dart';
import 'cascade.dart';
import 'relay_voice.dart';

/// One free voice. [id] is the engine's own name, checked against its voice list.
class FreeVoice {
  const FreeVoice({
    required this.engine,
    required this.id,
    required this.label,
    required this.note,
    this.online = false,
    this.heavy = false,
  });

  final String engine;
  final String id;
  final String label;
  final String note;
  final bool online;
  final bool heavy;
}

/// Kokoro ids are the files in hexgrad/Kokoro-82M `voices/` and VOICES.md.
/// Jerry is the default and uses `am_michael`.
const jerryVoice = FreeVoice(
  engine: 'kokoro',
  id: 'am_michael',
  label: 'Jerry',
  note: 'Kokoro am_michael. Default male voice. Apache-2.0, on the laptop.',
);

const freeVoices = <FreeVoice>[
  jerryVoice,
  FreeVoice(engine: 'kokoro', id: 'am_adam', label: 'Adam', note: 'Kokoro am_adam. American male. On the laptop.'),
  FreeVoice(engine: 'kokoro', id: 'bm_george', label: 'George', note: 'Kokoro bm_george. British male. On the laptop.'),
  FreeVoice(engine: 'kokoro', id: 'bm_lewis', label: 'Lewis', note: 'Kokoro bm_lewis. British male. On the laptop.'),
  FreeVoice(
    engine: 'edge',
    id: 'en-GB-RyanNeural',
    label: 'Ryan',
    note: 'Edge neural, unofficial and online. Free, needs a network.',
    online: true,
  ),
  FreeVoice(
    engine: 'edge',
    id: 'en-US-GuyNeural',
    label: 'Guy',
    note: 'Edge neural, unofficial and online. Free, needs a network.',
    online: true,
  ),
  FreeVoice(
    engine: 'edge',
    id: 'en-US-AndrewNeural',
    label: 'Andrew',
    note: 'Edge neural, unofficial and online. Free, needs a network.',
    online: true,
  ),
  FreeVoice(
    engine: 'edge',
    id: 'en-IN-PrabhatNeural',
    label: 'Prabhat',
    note: 'Edge neural, unofficial and online. Free, needs a network.',
    online: true,
  ),
  FreeVoice(
    engine: 'edge',
    id: 'en-AU-WilliamNeural',
    label: 'William',
    note: 'Edge neural, unofficial and online. Free, needs a network.',
    online: true,
  ),
  FreeVoice(
    engine: 'chatterbox',
    id: 'default',
    label: 'Expressive',
    note: 'Chatterbox, optional and laptop-only. Heavy, a GPU is preferred.',
    heavy: true,
  ),
  FreeVoice(engine: 'system', id: 'male', label: 'Device male', note: 'Last resort. The Android or Windows voice. Kokoro uses sherpa-onnx.'),
];

const piperExternalNote =
    'Piper is GPL-3.0 and is not linked into Jerry. It runs only if you install the piper program yourself.';

const paidVoiceEngines = {'elevenlabs', 'eleven', 'openai', 'openai_tts', 'gemini', 'gemini_tts', 'playht', 'cartesia'};

class SavedVoice {
  const SavedVoice({required this.engine, required this.id, required this.label});

  final String engine;
  final String id;
  final String label;

  static const jerry = SavedVoice(engine: 'kokoro', id: 'am_michael', label: 'Jerry');
}

SavedVoice? voiceById(String engine, String id) {
  for (final voice in freeVoices) {
    if (voice.engine == engine && voice.id == id) {
      return SavedVoice(engine: voice.engine, id: voice.id, label: voice.label);
    }
  }
  return null;
}

/// Walks Kokoro, Edge, Chatterbox, Piper, then the device voice.
SavedVoice resolveSavedVoice(
  String engine,
  String voice, {
  Set<String> ready = const {'kokoro', 'system'},
}) {
  final asked = engine.trim().toLowerCase();
  if (paidVoiceEngines.contains(asked)) {
    return const SavedVoice(engine: 'system', id: 'male', label: 'Device male');
  }
  final order = <String>[asked, ...freeTtsOrder.where((item) => item != asked)];
  for (final candidate in order) {
    if (!ready.contains(candidate)) {
      continue;
    }
    if (candidate == asked) {
      final match = voiceById(candidate, voice);
      if (match != null) {
        return match;
      }
    }
    final fallback = freeVoices.where((item) => item.engine == candidate).first;
    return SavedVoice(engine: fallback.engine, id: fallback.id, label: fallback.label);
  }
  return const SavedVoice(engine: 'system', id: 'male', label: 'Device male');
}

const freeTtsOrder = ['kokoro', 'edge', 'chatterbox', 'system'];

class VoicePreviewPlan {
  const VoicePreviewPlan({
    required this.engine,
    required this.voice,
    required this.label,
    required this.sentences,
    required this.note,
    this.refused = false,
  });

  final String engine;
  final String voice;
  final String label;
  final List<String> sentences;
  final String note;
  final bool refused;

  bool get paid => false;
}

List<String> splitSentences(String text) {
  final parts = text.split(RegExp(r'(?<=[.!?])\s+')).map((part) => part.trim()).where((part) => part.isNotEmpty);
  return parts.isEmpty ? const [] : parts.toList();
}

VoicePreviewPlan planVoicePreview(String engine, String voice, String text, {Set<String> ready = const {'kokoro', 'system'}}) {
  if (engine == 'piper') {
    return const VoicePreviewPlan(
      engine: 'piper',
      voice: '',
      label: 'Piper',
      sentences: [],
      note: piperExternalNote,
      refused: true,
    );
  }
  final saved = resolveSavedVoice(engine, voice, ready: ready);
  final note = freeVoices.firstWhere((item) => item.engine == saved.engine && item.id == saved.id).note;
  return VoicePreviewPlan(
    engine: saved.engine,
    voice: saved.id,
    label: saved.label,
    sentences: splitSentences(text.trim().isEmpty ? 'Hi sir, how are you? What can I do for you?' : text),
    note: note,
  );
}

class ClonePlan {
  const ClonePlan({required this.allowed, required this.speech});

  final bool allowed;
  final String speech;
}

ClonePlan planVoiceClone({required bool consent, required String source}) {
  final kind = source.trim().toLowerCase();
  if (!consent) {
    return const ClonePlan(allowed: false, speech: 'Cloning stays off until you confirm this is your voice or one you may use.');
  }
  if (kind != 'own' && kind != 'consented') {
    return const ClonePlan(allowed: false, speech: 'Jerry will not clone a celebrity or someone else\'s voice.');
  }
  return const ClonePlan(allowed: true, speech: 'A short sample can tune Chatterbox on this laptop. It is not sent to a paid voice service.');
}

/// Speaks one sentence at a time. A barge-in drops the rest. The relay is tried first.
class SpeechQueue {
  var cancelled = false;
  final spoken = <String>[];

  Future<void> speak(
    String text, {
    required Future<bool> Function(String sentence) relay,
    required Future<void> Function(String sentence) device,
  }) async {
    cancelled = false;
    for (final sentence in splitSentences(text)) {
      if (cancelled) {
        return;
      }
      final streamed = await relay(sentence);
      if (cancelled) {
        return;
      }
      if (!streamed) {
        await device(sentence);
      }
      if (!cancelled) {
        spoken.add(sentence);
      }
    }
  }

  void bargeIn() {
    cancelled = true;
  }
}

class VoicePickerScreen extends StatefulWidget {
  const VoicePickerScreen({super.key, this.initial = SavedVoice.jerry, this.onSave, this.relay});

  final SavedVoice initial;
  final ValueChanged<SavedVoice>? onSave;
  final RelayVoice? relay;

  @override
  State<VoicePickerScreen> createState() => _VoicePickerScreenState();
}

class _VoicePickerScreenState extends State<VoicePickerScreen> {
  late SavedVoice _saved = widget.initial;
  String _preview = '';
  var _consent = false;
  var _edge = false;
  var _chatter = false;
  var _private = true;

  @override
  Widget build(BuildContext context) {
    return Theme(
      data: jerryHudTheme,
      child: Scaffold(
        appBar: AppBar(title: const Text('VOICES')),
        body: ListView(
          padding: const EdgeInsets.all(20),
          children: [
            Text('Using ${_saved.label}', key: const Key('voice-saved')),
            const SizedBox(height: 8),
            SwitchListTile(
              key: const Key('private-mode'),
              contentPadding: EdgeInsets.zero,
              title: const Text('Private mode for email and notes'),
              subtitle: Text(PrivateMode().notice(_private ? 'email' : 'chat')),
              value: _private,
              onChanged: (value) {
                setState(() => _private = value);
                widget.relay?.privateMode = value;
              },
            ),
            SwitchListTile(
              key: const Key('edge-optional'),
              contentPadding: EdgeInsets.zero,
              title: const Text('Edge voices, online, unofficial'),
              value: _edge,
              onChanged: (value) => setState(() => _edge = value),
            ),
            SwitchListTile(
              key: const Key('chatterbox-optional'),
              contentPadding: EdgeInsets.zero,
              title: const Text('Chatterbox on this laptop'),
              value: _chatter,
              onChanged: (value) => setState(() => _chatter = value),
            ),
            for (final voice in freeVoices)
              ListTile(
                contentPadding: EdgeInsets.zero,
                title: Text(voice.label),
                subtitle: Text(voice.note),
                selected: _saved.engine == voice.engine && _saved.id == voice.id,
                trailing: TextButton(
                  key: Key('preview-${voice.engine}-${voice.id}'),
                  onPressed: () async {
                    if (voice.engine == 'edge' && !_edge) {
                      setState(() => _preview = 'Edge is off. It is online and unofficial.');
                      return;
                    }
                    if (voice.engine == 'chatterbox' && !_chatter) {
                      setState(() => _preview = 'Chatterbox is optional, laptop-only, and off.');
                      return;
                    }
                    final relay = widget.relay;
                    if (relay != null && voice.engine == 'kokoro') {
                      final played = await relay.speak('Hi sir, how are you?', voice: voice.id);
                      if (!mounted) {
                        return;
                      }
                      setState(() {
                        _saved = SavedVoice(engine: voice.engine, id: voice.id, label: voice.label);
                        _preview = played
                            ? 'Playing Kokoro from the relay.'
                            : 'The relay is unreachable. This phone uses the system voice until the relay answers.';
                        widget.onSave?.call(_saved);
                      });
                      return;
                    }
                    final ready = {'kokoro', 'system', if (_edge) 'edge', if (_chatter) 'chatterbox'};
                    final plan = planVoicePreview(voice.engine, voice.id, 'Hi sir, how are you?', ready: ready);
                    setState(() {
                      _saved = SavedVoice(engine: plan.engine, id: plan.voice, label: plan.label);
                      _preview = plan.note;
                      widget.onSave?.call(_saved);
                    });
                  },
                  child: const Text('Preview'),
                ),
              ),
            if (_preview.isNotEmpty) Text(_preview, key: const Key('voice-preview-note')),
            const SizedBox(height: 12),
            CheckboxListTile(
              key: const Key('clone-consent'),
              contentPadding: EdgeInsets.zero,
              value: _consent,
              title: const Text('This is my voice, or a voice I have consent to use. Do not clone a celebrity.'),
              onChanged: (value) => setState(() => _consent = value ?? false),
            ),
            OutlinedButton(
              key: const Key('clone-own-voice'),
              onPressed: () {
                final plan = planVoiceClone(consent: _consent, source: 'own');
                setState(() => _preview = plan.speech);
              },
              child: const Text('Use my voice on this laptop'),
            ),
          ],
        ),
      ),
    );
  }
}
