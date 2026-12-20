import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import '../speech/mic_recorder.dart';

/// Records three short samples and stores a local voice print. Nothing is uploaded.
class VoiceIdScreen extends StatefulWidget {
  const VoiceIdScreen({super.key, this.mic, this.storage});

  final MicRecorder? mic;
  final FlutterSecureStorage? storage;

  @override
  State<VoiceIdScreen> createState() => _VoiceIdScreenState();
}

class _VoiceIdScreenState extends State<VoiceIdScreen> {
  final _samples = <List<int>>[];
  String _status = 'Record three short samples. Voice ID stays on this device.';

  Future<void> _record() async {
    final mic = widget.mic ?? platformMic();
    if (mic == null) {
      setState(() => _status = 'This device has no microphone Jerry can use.');
      return;
    }
    final allowed = await mic.ensurePermission();
    if (!allowed) {
      setState(() => _status = 'Microphone permission was declined. Nothing was saved.');
      return;
    }
    final stream = await mic.start();
    final bytes = <int>[];
    final sub = stream.listen(bytes.addAll);
    await Future<void>.delayed(const Duration(milliseconds: 700));
    await mic.stop();
    await sub.cancel();
    if (bytes.length < 4) {
      setState(() => _status = 'That sample was empty. Try again.');
      return;
    }
    _samples.add(bytes);
    if (_samples.length < 3) {
      setState(() => _status = 'Sample ${_samples.length} of 3 saved.');
      return;
    }
    final print = voicePrint(_samples);
    final store = widget.storage ?? const FlutterSecureStorage();
    await store.write(key: 'jerry.voice.id', value: print);
    if (!mounted) {
      return;
    }
    setState(() => _status = 'Voice ID enrolled from 3 samples.');
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Voice ID')),
      body: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(_status, key: const Key('voice-id-status')),
            const SizedBox(height: 12),
            FilledButton(key: const Key('voice-id-record'), onPressed: _record, child: const Text('Record a sample')),
          ],
        ),
      ),
    );
  }
}

String voicePrint(List<List<int>> samples) {
  var energy = 0;
  var count = 0;
  for (final sample in samples) {
    final data = ByteData.sublistView(Uint8List.fromList(sample));
    for (var i = 0; i + 1 < sample.length; i += 2) {
      energy += data.getInt16(i, Endian.little).abs();
      count++;
    }
  }
  final mean = count == 0 ? 0 : energy ~/ count;
  return 'samples=${samples.length};energy=$mean';
}
