import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:jerry/agent/perform.dart';
import 'package:jerry/agent/planner.dart';
import 'package:jerry/api/jerry_api.dart';
import 'package:jerry/meetings/notes_job.dart';
import 'package:jerry/present/desk.dart';
import 'package:jerry/security/guards.dart';
import 'package:jerry/session/account_home.dart';
import 'package:jerry/speech/mic_recorder.dart';
import 'package:jerry/skills/travel_book.dart';
import 'package:jerry/speech/relay_voice.dart';
import 'package:jerry/speech/speech_preview.dart';

class RecordingSink implements VoiceSink {
  final played = <Uint8List>[];
  var stops = 0;

  @override
  Future<void> play(Uint8List bytes) async {
    played.add(Uint8List.fromList(bytes));
  }

  @override
  Future<void> stop() async {
    stops += 1;
  }
}

class DirectHttpOverrides extends HttpOverrides {
  @override
  HttpClient createHttpClient(SecurityContext? context) {
    final client = super.createHttpClient(context);
    client.connectionTimeout = const Duration(seconds: 2);
    return client;
  }
}

void main() {
  setUp(() {
    HttpOverrides.global = DirectHttpOverrides();
  });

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
    final sink = RecordingSink();
    final relay = RelayVoice(baseUrl: 'http://${server.address.host}:${server.port}', sink: sink);
    final device = MemorySpeech();
    final speech = RelayFirstSpeech(relay: relay, device: device);
    await speech.speak('Hi sir', );
    expect(relay.playing, isTrue, reason: relay.lastError);
    expect(sink.played, isNotEmpty);
    expect(utf8.decode(sink.played.single), 'RIFFfake');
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
      sendKeys: (keys) async {
        ran.add(keys);
        return true;
      },
    );
    expect(done.any((command) => command.contains('DisplaySwitch.exe /extend')), isTrue);
    expect(done.any((command) => command.contains('excel')), isTrue);
    expect(done, contains('ctrl+shift+f1'));
    expect(await performVoiceCommand(plan, confirmed: false, launch: (command) async => 0), isEmpty);
    expect(planAgent('transfer 500 AED').refused, isTrue);
    expect(planAgent('pay the invoice').speech, financialRefusalSpeech);
    expect(tripPlace('Abu Dhabi tomorrow'), 'Abu Dhabi');
    expect(tripPlace('hotel in Dubai'), 'Dubai');
    expect(searchFiles('payroll', [r'D:\work\Payroll_2026.xlsx', r'D:\work\Payslip_Dec.pdf']), isEmpty);
    expect(searchFiles('invoice', [r'D:\work\Invoice-Payment.pdf']), isEmpty);
  });

  test('microphone frames reach the live socket and barge-in stops playback', () async {
    final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
    addTearDown(server.close);
    server.listen((request) async {
      if (!WebSocketTransformer.isUpgradeRequest(request)) {
        request.response.statusCode = 404;
        await request.response.close();
        return;
      }
      final socket = await WebSocketTransformer.upgrade(request);
      socket.listen((raw) {
        final message = jsonDecode(raw as String) as Map<String, dynamic>;
        if (message['barge'] == true) {
          socket.add(jsonEncode({'event': 'barge', 'stop_playback': true, 'provider': 'gemini_live', 'stt': 'gemini_live', 'text': ''}));
          return;
        }
        socket.add(
          jsonEncode({
            'provider': 'gemini_live',
            'stt': 'gemini_live',
            'audio': base64Encode(utf8.encode('RIFFfake')),
            'text': 'what is my bank balance',
          }),
        );
      });
    });
    final sink = RecordingSink();
    final relay = RelayVoice(baseUrl: 'http://${server.address.host}:${server.port}', sink: sink);
    final events = await relay.streamMic(
      Stream.fromIterable([
        Uint8List.fromList([1, 2, 3, 4]),
        Uint8List.fromList([5, 6, 7, 8]),
      ]),
    );
    expect(events.where((event) => event['provider'] == 'gemini_live'), isNotEmpty);
    expect(sink.played, isNotEmpty);
    expect(sink.stops, greaterThan(0));
    expect(relay.session.interrupted, isTrue);
  });

  test('confirmed notes go through the same start and stop the home screen calls', () async {
    final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
    addTearDown(server.close);
    final hits = <String>[];
    server.listen((request) async {
      await utf8.decoder.bind(request).join();
      hits.add(request.uri.path);
      request.response.headers.contentType = ContentType.json;
      if (request.uri.path.endsWith('/notes/stop')) {
        request.response.write(
          jsonEncode({
            'ok': true,
            'saved': true,
            'summary': 'We decided to keep the notes.',
            'actions': <String>[],
            'decisions': ['We decided to keep the notes'],
            'project': 'presentation',
            'provider': 'faster_whisper',
          }),
        );
      } else {
        request.response.write(jsonEncode({'ok': true, 'running': true, 'method': 'wasapi_loopback'}));
      }
      await request.response.close();
    });
    final relay = RelayVoice(baseUrl: 'http://${server.address.host}:${server.port}');
    final saved = await finishVoiceNotes(start: relay.startNotes, stop: relay.stopNotes, consent: true, save: (note) async {});
    expect(saved?.summary, contains('decided'));
    expect(hits, contains('/api/assistant/notes/start'));
    expect(hits, contains('/api/assistant/notes/stop'));
    expect(planAgent('attend the presentation').pending.single.tool, 'notes');
    expect(planAgent('take notes for the site visit').steps.single.args['project'], 'the site visit');
  });

  testWidgets('the home screen streams the mic and plays the relay audio', (tester) async {
    final incoming = StreamController<String>();
    addTearDown(incoming.close);
    final sink = RecordingSink();
    final relay = RelayVoice(
      sink: sink,
      link: LiveLink(
        incoming: incoming.stream,
        send: (text) {
          final message = jsonDecode(text) as Map<String, dynamic>;
          if (message['barge'] == true) {
            incoming.add(jsonEncode({'stop_playback': true, 'provider': 'gemini_live', 'stt': 'gemini_live', 'text': ''}));
            return;
          }
          incoming.add(
            jsonEncode({
              'provider': 'gemini_live',
              'stt': 'gemini_live',
              'audio': base64Encode(utf8.encode('RIFFfake')),
              'text': 'what is my bank balance',
            }),
          );
        },
      ),
    );
    final speech = MemorySpeech();
    final mic = FixtureMic([pcmTone(), pcmTone()]);
    await tester.pumpWidget(
      MaterialApp(
        home: AccountHome(
          api: MemoryJerryApi(),
          session: const AccountSession(token: 'token', userId: 'user', email: 'demo@example.com', assistantId: 'JRY-1234-ABCD'),
          onSignedOut: () {},
          speech: speech,
          relay: relay,
          mic: mic,
          wakeEnabled: true,
          wakePhrase: 'Jerry',
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('home-orb')));
    for (var i = 0; i < 40 && sink.played.isEmpty; i++) {
      await tester.pump(const Duration(milliseconds: 50));
    }
    expect(
      sink.played,
      isNotEmpty,
      reason: 'error=${relay.lastError} heard=${relay.session.heard} phase=${relay.session.phase} spoken=${speech.lines.map((line) => line.text).join(' / ')}',
    );
    for (var i = 0; i < 40 && find.textContaining("I don't access banking").evaluate().isEmpty; i++) {
      await tester.pump(const Duration(milliseconds: 50));
    }
    expect(
      find.textContaining("I don't access banking"),
      findsOneWidget,
      reason: 'heard=${relay.session.heard} spoken=${speech.lines.map((line) => line.text).join(' / ')}',
    );
    expect(mic.starts, 1);
    expect(mic.stops, greaterThan(0));
  });

  test('silence does not barge in, and a voiced frame does', () async {
    expect(speechEnergy(pcmSilence()), isFalse);
    expect(speechEnergy(pcmTone()), isTrue);
    final incoming = StreamController<String>();
    addTearDown(incoming.close);
    final sink = RecordingSink();
    final relay = RelayVoice(
      sink: sink,
      link: LiveLink(
        incoming: incoming.stream,
        send: (text) {
          final message = jsonDecode(text) as Map<String, dynamic>;
          if (message['barge'] == true) {
            incoming.add(jsonEncode({'stop_playback': true, 'provider': 'gemini_live', 'stt': 'gemini_live', 'text': ''}));
            return;
          }
          incoming.add(jsonEncode({'provider': 'gemini_live', 'stt': 'gemini_live', 'audio': base64Encode(utf8.encode('RIFFfake')), 'text': 'hello'}));
        },
      ),
    );
    await relay.streamMic(Stream.fromIterable([pcmTone(), pcmSilence(), pcmTone()]));
    expect(sink.stops, 1);
    expect(sink.played, isNotEmpty);
  });

  test('without a Gemini key the same recorder posts the cascade', () async {
    final server = await HttpServer.bind(InternetAddress.loopbackIPv4, 0);
    addTearDown(server.close);
    final paths = <String>[];
    server.listen((request) async {
      final raw = await utf8.decoder.bind(request).join();
      paths.add(request.uri.path);
      request.response.headers.contentType = ContentType.json;
      if (request.uri.path.endsWith('/voice/cascade')) {
        final body = jsonDecode(raw) as Map<String, dynamic>;
        expect(body['wav_base64'], isNotEmpty);
        request.response.write(jsonEncode({'stt': 'faster_whisper', 'text': 'what is my bank balance', 'live_ready': false, 'audio': null}));
      } else {
        request.response.write(jsonEncode({'live_ready': false, 'keys': {'gemini': false, 'groq': false}}));
      }
      await request.response.close();
    });
    final mic = FixtureMic([pcmTone()]);
    final relay = RelayVoice(baseUrl: 'http://${server.address.host}:${server.port}');
    final heard = await relay.hear(mic);
    expect(heard.transcript, 'what is my bank balance');
    expect(heard.reply, 'what is my bank balance');
    expect(paths, contains('/api/assistant/voice'));
    expect(paths, contains('/api/assistant/voice/cascade'));
    expect(mic.starts, 1);
  });
}