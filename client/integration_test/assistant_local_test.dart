import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:jerry/present/desk.dart';
import 'package:jerry/speech/live_session.dart';

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  testWidgets('file search and the live voice state machine', (tester) async {
    final root = await Directory.systemTemp.createTemp('jerry-files');
    final sheet = File('${root.path}/PSPC tracker.xlsx');
    await sheet.writeAsString('sheet');
    final hits = searchFiles('pspc trakcer', [sheet.path]);
    expect(hits.single.name, contains('PSPC'));
    final opened = planOpen(hits.single.path);
    expect(opened.command, contains('excel'));
    expect(opened.needsConfirmation, isTrue);
    expect(planOpen('${root.path}/payroll/wages.xlsx', excluded: ['payroll']).refused, isTrue);

    final voice = LiveVoiceSession()..startListening();
    voice.hearFinal('hello');
    voice.beginSpeech('Hi sir.');
    voice.feed(const VoiceChunk.partial('wait'));
    expect(voice.phase, LivePhase.listening);
    expect(voice.ttsCancelled, isTrue);
    expect(resolveVoicePlan(tts: 'elevenlabs').tts, 'system');

    tester.binding.platformDispatcher.semanticsEnabledTestValue = false;
  }, timeout: const Timeout(Duration(minutes: 2)), semanticsEnabled: false);
}
