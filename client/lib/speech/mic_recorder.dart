import 'package:flutter/foundation.dart';
import 'package:record/record.dart';

/// PCM16 mono at 16 kHz. The wake phrase stays on the device recognizer.
/// This recorder is the command microphone after Jerry is already awake.
abstract class MicRecorder {
  Future<bool> ensurePermission();

  Future<Stream<Uint8List>> start();

  Future<void> stop();
}

/// Mean absolute PCM16 sample. Silence is under [speechEnergyThreshold].
const speechEnergyThreshold = 400;

bool speechEnergy(Uint8List pcm, {int threshold = speechEnergyThreshold}) {
  if (pcm.length < 2) {
    return false;
  }
  var total = 0;
  var count = 0;
  for (var i = 0; i + 1 < pcm.length; i += 2) {
    var sample = pcm[i] | (pcm[i + 1] << 8);
    if (sample >= 0x8000) {
      sample -= 0x10000;
    }
    total += sample.abs();
    count++;
  }
  return count > 0 && total ~/ count >= threshold;
}

int pcmDurationMs(Uint8List pcm, {int sampleRate = 16000}) {
  final bytesPerMs = (sampleRate * 2) ~/ 1000;
  if (bytesPerMs <= 0 || pcm.isEmpty) {
    return 0;
  }
  return pcm.length ~/ bytesPerMs;
}

Uint8List pcmTone({int samples = 1600, int amplitude = 8000}) {
  final bytes = Uint8List(samples * 2);
  final view = ByteData.sublistView(bytes);
  for (var i = 0; i < samples; i++) {
    view.setInt16(i * 2, i.isEven ? amplitude : -amplitude, Endian.little);
  }
  return bytes;
}

Uint8List pcmSilence({int samples = 1600}) => Uint8List(samples * 2);

Uint8List pcmToWav(List<int> pcm, {int sampleRate = 16000}) {
  final data = Uint8List.fromList(pcm);
  final header = ByteData(44);
  void writeString(int offset, String value) {
    for (var i = 0; i < value.length; i++) {
      header.setUint8(offset + i, value.codeUnitAt(i));
    }
  }

  writeString(0, 'RIFF');
  header.setUint32(4, 36 + data.length, Endian.little);
  writeString(8, 'WAVE');
  writeString(12, 'fmt ');
  header.setUint32(16, 16, Endian.little);
  header.setUint16(20, 1, Endian.little);
  header.setUint16(22, 1, Endian.little);
  header.setUint32(24, sampleRate, Endian.little);
  header.setUint32(28, sampleRate * 2, Endian.little);
  header.setUint16(32, 2, Endian.little);
  header.setUint16(34, 16, Endian.little);
  writeString(36, 'data');
  header.setUint32(40, data.length, Endian.little);
  return Uint8List.fromList([...header.buffer.asUint8List(), ...data]);
}

/// Recorded frames. Tests drive the home screen through this same interface.
class FixtureMic implements MicRecorder {
  FixtureMic(this.frames, {this.permit = true});

  final List<Uint8List> frames;
  final bool permit;
  var starts = 0;
  var stops = 0;

  @override
  Future<bool> ensurePermission() async => permit;

  @override
  Future<Stream<Uint8List>> start() async {
    starts++;
    if (!permit) {
      return const Stream.empty();
    }
    return Stream<Uint8List>.fromIterable(frames);
  }

  @override
  Future<void> stop() async {
    stops++;
  }
}

/// Android and Windows microphone. PCM16, 16 kHz, one channel.
class PcmMic implements MicRecorder {
  PcmMic({AudioRecorder? recorder}) : _recorder = recorder ?? AudioRecorder();

  final AudioRecorder _recorder;

  @override
  Future<bool> ensurePermission() => _recorder.hasPermission(request: true);

  @override
  Future<Stream<Uint8List>> start() async {
    final allowed = await ensurePermission();
    if (!allowed) {
      return const Stream.empty();
    }
    return _recorder.startStream(
      const RecordConfig(encoder: AudioEncoder.pcm16bits, sampleRate: 16000, numChannels: 1),
    );
  }

  @override
  Future<void> stop() async {
    try {
      if (await _recorder.isRecording()) {
        await _recorder.stop();
      }
    } catch (error) {
      debugPrint('microphone stop: $error');
    }
  }
}

/// The phone and the Windows app capture the command microphone. Other platforms do not.
MicRecorder? platformMic() {
  if (kIsWeb) {
    return null;
  }
  if (defaultTargetPlatform == TargetPlatform.android || defaultTargetPlatform == TargetPlatform.windows) {
    return PcmMic();
  }
  return null;
}
