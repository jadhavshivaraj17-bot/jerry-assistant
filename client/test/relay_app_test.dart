import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:jerry/agent/perform.dart';
import 'package:jerry/agent/planner.dart';
import 'package:jerry/present/desk.dart';
import 'package:jerry/security/guards.dart';
import 'package:jerry/skills/travel_book.dart';
import 'package:jerry/speech/relay_voice.dart';
import 'package:jerry/speech/speech_preview.dart';

void main() {
  test('the app plays Kokoro from the relay and falls back when it is down', () async {
    final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
    addTearDown(server.close);
    server.listen((request) async {
      final raw = await utf8.decoder.bind(request).join();
      final json = jsonDecode(raw) as Map<String, dynamic>;
      expect(request.uri.path, '/api/assistant/voice/preview');
      expect(json['voice'], 'am_michael');
      request.response.headers.contentType = ContentType.json;
      request.response.write(jsonEncode({'audio': base64Encode(utf8.encode('RIFFfake')), 'engine': 'kokoro', 'voice': json['voice']}));
      await request.response.close();
    });
    final relay = RelayVoice(baseUrl: 'http://${server.address.host}:${server.port}');
    final device = MemorySpeech();
    final speech = RelayFirstSpeech(relay: relay, device: device);
    await speech.speak('Hi sir', );
    expect(relay.playing, isTrue, reason: relay.lastError);
    expect(device.lines, isEmpty);
    await speech.stop();
    expect(relay.stopped, isTrue);

    final down = RelayVoice(baseUrl: 'http://127.0.0.1:1');
    final quiet = MemorySpeech();
    await RelayFirstSpeech(relay: down, device: quiet).speak('Hi sir');
    expect(quiet.lines, isNotEmpty);
  });

  test('a confirmed voice command dispatches DisplaySwitch and a file open', () async {
    final plan = planAgent('extend the screen and pull the tracker', files: [r'D:\work\PSPC tracker.xlsx']);
    expect(plan.pending.map((step) => step.tool), containsAll(['display', 'files']));
    final ran = <String>[];
    final done = await performVoiceCommand(
      plan,
      confirmed: true,
      launch: (command) async {
        ran.add(command);
        return 0;
      },
    );
    expect(done.any((command) => command.contains('DisplaySwitch.exe /extend')), isTrue);
    expect(done.any((command) => command.contains('excel')), isTrue);
    expect(await performVoiceCommand(plan, confirmed: false, launch: (command) async => 0), isEmpty);
    expect(planAgent('transfer 500 AED').refused, isTrue);
    expect(planAgent('pay the invoice').speech, financialRefusalSpeech);
    expect(tripPlace('Abu Dhabi tomorrow'), 'Abu Dhabi');
    expect(tripPlace('hotel in Dubai'), 'Dubai');
    expect(searchFiles('payroll', [r'D:\work\Payroll_2026.xlsx', r'D:\work\Payslip_Dec.pdf']), isEmpty);
  });
}