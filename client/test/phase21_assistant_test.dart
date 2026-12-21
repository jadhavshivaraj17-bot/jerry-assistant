import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:jerry/agent/planner.dart';
import 'package:jerry/knowledge/knowledge_screen.dart';
import 'package:jerry/knowledge/store.dart';
import 'package:jerry/meetings/notes_job.dart';
import 'package:jerry/memory/recall.dart';
import 'package:jerry/messages/oauth.dart';
import 'package:jerry/messages/suggest.dart';
import 'package:jerry/present/desk.dart';
import 'package:jerry/screen/protocol.dart';
import 'package:jerry/security/guards.dart';
import 'package:jerry/skills/travel_book.dart';
import 'package:jerry/speech/cascade.dart';
import 'package:jerry/speech/live_session.dart';
import 'package:jerry/speech/voice_catalog.dart';

void main() {
  test('live voice barges in and refuses a paid speaker', () {
    final paid = resolveVoicePlan(tts: 'elevenlabs', gemini: true);
    expect(paid.paid, isFalse);
    expect(paid.tts, 'system');
    expect(paid.voice, 'male');
    expect(paid.refusedPaid, 'elevenlabs');
    expect(paid.stt, 'gemini_live');
    final local = resolveVoicePlan(tts: 'piper', stt: 'vosk', vosk: true, fasterWhisper: true);
    expect(local.tts, 'kokoro');
    expect(local.voice, 'am_michael');
    expect(local.stt, 'vosk');
    expect(local.ttsChain, ['kokoro', 'system']);
    final binary = resolveVoicePlan(tts: 'piper', piperBinary: true);
    expect(binary.tts, 'piper');
    expect(binary.voice, 'en_US-ryan-medium');

    final session = LiveVoiceSession()..startListening();
    session.hearFinal('What is on my list?');
    expect(session.phase, LivePhase.thinking);
    session.beginSpeech('Here is the list.');
    session.feed(const VoiceChunk.partial('wait'));
    expect(session.phase, LivePhase.listening);
    expect(session.ttsCancelled, isTrue);
    expect(session.interrupted, isTrue);
    session.beginSpeech('Continuing.');
    session.finishSpeech();
    expect(session.phase, LivePhase.listening);
  });

  test('memory is opt-in, searchable, and will not store a balance', () {
    final book = RecallBook();
    expect(book.remember('The tracker lives on the shared drive'), 'off');
    book.learning = true;
    expect(book.remember('what is my bank balance'), 'financial');
    expect(book.remember('The tracker lives on the shared drive'), isNull);
    expect(book.remember('Alex prefers morning reviews', kind: 'person'), isNull);
    book.edit(book.entries.first.id, 'The tracker folder is shared.');
    expect(book.search('tracker').single.text, contains('shared'));
    expect(book.contextFor('tracker'), contains('tracker'));
    book.paused = true;
    expect(book.contextFor('tracker'), isEmpty);
    book.delete(book.entries.last.id);
    book.wipe();
    expect(book.entries, isEmpty);
  });

  test('display, fuzzy files, and slideshow commands wait for confirmation', () async {
    expect(planDisplay('Jerry, connect the laptop to the TV')!.command, 'DisplaySwitch.exe /extend');
    expect(planDisplay('duplicate the screen')!.command, contains('/clone'));
    expect(planDisplay('second screen only')!.command, contains('/external'));
    expect(planDisplay('disconnect the TV')!.command, contains('/internal'));
    final cast = planDisplay('cast to the TV')!;
    expect(cast.wireless, isTrue);
    expect(cast.command, contains('devicediscovery'));
    expect(cast.needsConfirmation, isTrue);

    final root = await Directory.systemTemp.createTemp('jerry-d');
    addTearDown(() => root.delete(recursive: true));
    final sheet = File('${root.path}${Platform.pathSeparator}PSPC tracker.xlsx');
    final deck = File('${root.path}${Platform.pathSeparator}Friday deck.pptx');
    final brief = File('${root.path}${Platform.pathSeparator}brief.pdf');
    await sheet.writeAsString('sheet');
    await deck.writeAsString('deck');
    await brief.writeAsString('pdf');
    final hidden = Directory('${root.path}${Platform.pathSeparator}payroll')..createSync();
    await File('${hidden.path}${Platform.pathSeparator}wages.xlsx').writeAsString('no');

    final index = NameIndex(excluded: ['payroll'])..update(root);
    index.update(root);
    final hits = index.query('pspc trakcer');
    expect(hits.single.name, 'PSPC tracker.xlsx');
    expect(searchFiles('wages', index.seen.keys.toList(), excluded: ['payroll']), isEmpty);
    final opened = planOpen(hits.single.path);
    expect(opened.kind, 'sheet');
    expect(opened.command, contains('excel'));
    expect(opened.needsConfirmation, isTrue);
    expect(planOpen(deck.path).command, contains('powerpnt.exe /s'));
    expect(planOpen(sheet.path).keys, 'ctrl+shift+f1');
    expect(planOpen(brief.path).keys, 'f11');
    expect(planOpen(brief.path).command, contains('/MAX'));
    expect(planOpen('${hidden.path}${Platform.pathSeparator}wages.xlsx', excluded: ['payroll']).refused, isTrue);

    final slide = planScreenControl(
      request: 'next slide',
      screen: const ScreenSnapshot(packageName: 'powerpnt.exe', appLabel: 'Slideshow'),
      enabled: true,
      guide: false,
    );
    expect(slide.steps.single.text, 'right');
    expect(planPage('zoom in')!.key, 'ctrl+=');

    if (Platform.isWindows) {
      final echo = await Process.run('cmd', ['/c', 'echo', opened.command]);
      expect(echo.exitCode, 0);
      expect(echo.stdout, contains('excel'));
    }
  });

  test('notes from a sample recording can be searched, and capture waits for consent', () {
    final when = DateTime(2026, 12, 16, 8);
    final job = parseNotesRequest('There is a presentation on Friday at 10:00, take notes', now: when)!;
    expect(job.when, DateTime(2026, 12, 18, 10));
    expect(job.capture['method'], 'wasapi_loopback');
    expect(job.capture['consent'], isTrue);
    final attend = parseNotesRequest('attend it https://zoom.us/j/42', now: when)!;
    expect(attend.attend, isTrue);
    expect(attend.capture['method'], 'meeting');

    var heard = false;
    final notes = notesFromAudio(
      wav: silentWav(),
      consent: true,
      transcribe: (chunk) {
        expect(String.fromCharCodes(chunk.take(4)), 'RIFF');
        if (heard) {
          return '';
        }
        heard = true;
        return 'We decided to ship the tracker. Action: update the deck. The bank balance is 10.';
      },
    )!;
    expect(notes.decisions.single, contains('ship the tracker'));
    expect(notes.actions.single, contains('update the deck'));
    expect(notes.summary, isNot(contains('bank balance')));
    expect(answerNotes("what did we decide in Friday's presentation?", [notes]), contains('ship the tracker'));
    expect(notesFromAudio(wav: silentWav(), consent: false, transcribe: (_) => 'We decided to wait.'), isNull);
    expect(answerNotes('what is my bank balance', [notes]), financialRefusalSpeech);
  });

  test('mail drafts never send and a booking stops before payment', () {
    final inbox = suggestInbox(const [
      MailNote(sender: 'ada@example.com', subject: 'Deck review?', body: 'Can you reply today?'),
      MailNote(sender: 'pay@example.com', subject: 'Your bank balance', body: 'Open the statement'),
    ]);
    expect(inbox.sends, isFalse);
    expect(inbox.drafts.single, contains('Deck review'));
    expect(inbox.connectUrl, contains('login.microsoft.com/device'));
    expect(inbox.needsConfirmation, isTrue);
    expect(suggestInbox(const [], method: 'imap').connectUrl, startsWith('imap:'));

    final trip = planTrip('plan a trip to Lisbon', now: DateTime(2026, 12, 16, 8));
    expect(trip.flightUrl, contains('Lisbon'));
    expect(trip.hotelUrl, contains('Lisbon'));
    expect(trip.reminders, isNotEmpty);
    expect(trip.stopsAtPayment, isTrue);
    expect(trip.entersCard, isFalse);
    final booking = planTrip('book a flight to Lisbon');
    expect(booking.needsConfirmation, isTrue);
    expect(booking.speech, contains('stop at payment'));
    expect(planTrip('book a flight with my credit card').refused, isTrue);
    expect(tripPlace('plan a trip to Muscat next Friday and book flights'), 'Muscat');
    expect(searchFiles('wages', [r'D:\work\wages.xlsx', r'D:\work\notes.txt']), isEmpty);
  });

  test('the agent chains tools and holds the confirm gate', () {
    final files = [r'D:\work\PSPC tracker.xlsx'];
    final plan = planAgent('pull the PSPC tracker from my D drive and next slide', files: files);
    expect(plan.steps.map((step) => step.tool), contains('page'));
    expect(plan.pending.single.tool, 'files');
    expect(plan.pending.single.needsConfirmation, isTrue);
    final money = planAgent('open the tracker and read my bank balance', files: files);
    expect(money.refused, isTrue);
    expect(money.steps, isEmpty);
    expect(planAgent('stop').stopped, isTrue);
    final mail = planAgent('summarize my inbox');
    expect(mail.pending.single.tool, 'email');
    expect(mail.pending.single.narration, contains('will not send'));
  });

  test('quota, private mode, instant commands, and the kill switch stay local', () {
    final quota = VoiceQuota();
    final live = routeSpeech(quota: quota, privateMode: false);
    expect(live.stt, 'gemini_live');
    expect(live.tts, 'kokoro');
    expect(live.voice, 'am_michael');
    expect(quota.geminiLive, 19);
    expect(live.notice, contains('left'));
    final quiet = routeSpeech(quota: VoiceQuota(), privateMode: true);
    expect(quiet.stt, 'faster_whisper');
    expect(quiet.textModel, 'openrouter_free_nolog');
    expect(PrivateMode().notice('email'), contains('Private mode is on'));
    expect(instantCommand('next slide'), 'page');
    expect(instantCommand('what is the capital of France'), isNull);
    final kill = KillSwitch();
    expect(kill.press('escape'), isFalse);
    expect(kill.press('escape'), isTrue);
    expect(KillSwitch().press('Jerry stop'), isTrue);
    final same = const ScreenSnapshot(packageName: 'notepad.exe', appLabel: 'Notepad', nodes: [ScreenNode(id: '1', text: 'Hello', left: 1, top: 1)]);
    expect(screenChanged(same, same), isFalse);
    final typed = planScreenControl(
      request: 'type my password',
      screen: const ScreenSnapshot(
        packageName: 'notepad.exe',
        appLabel: 'Notepad',
        nodes: [ScreenNode(id: '1', text: 'box', editable: true)],
      ),
      enabled: true,
      guide: false,
    );
    expect(typed.refused, isTrue);
    expect(planVoicePreview('piper', 'en_US-ryan-medium', 'Hello').refused, isTrue);
    expect(planVoicePreview('edge', 'en-US-GuyNeural', 'Hello').engine, 'kokoro');
  });

  testWidgets('the voice picker keeps Edge off until the switch is on', (tester) async {
    SavedVoice? saved;
    tester.view.physicalSize = const Size(800, 4000);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(MaterialApp(home: VoicePickerScreen(onSave: (voice) => saved = voice)));
    expect(find.text('Using Jerry'), findsOneWidget);
    expect(tester.widget<SwitchListTile>(find.byKey(const Key('private-mode'))).value, isTrue);
    expect(tester.widget<SwitchListTile>(find.byKey(const Key('edge-optional'))).value, isFalse);
    await tester.ensureVisible(find.byKey(const Key('preview-edge-en-US-GuyNeural')));
    await tester.tap(find.byKey(const Key('preview-edge-en-US-GuyNeural')));
    await tester.pump();
    expect(find.textContaining('online and unofficial'), findsOneWidget);
    expect(saved, isNull);
    await tester.ensureVisible(find.byKey(const Key('preview-kokoro-bm_george')));
    await tester.tap(find.byKey(const Key('preview-kokoro-bm_george')));
    await tester.pump();
    expect(saved?.id, 'bm_george');
  });

  testWidgets('what Jerry knows can edit a memory, and the desk shows notes without a send button', (tester) async {
    final store = WorkKnowledge();
    final recall = RecallBook()..learning = true;
    recall.remember('The tracker is shared.');
    await tester.pumpWidget(MaterialApp(home: KnowledgeScreen(store: store, recall: recall)));
    expect(find.text('The tracker is shared.'), findsOneWidget);
    await tester.enterText(find.byKey(const Key('memory-text')), 'Reviews are in the morning.');
    await tester.tap(find.byKey(const Key('memory-add')));
    await tester.pump();
    expect(find.text('Reviews are in the morning.'), findsOneWidget);
    await tester.tap(find.byKey(const Key('delete-memory-1')));
    await tester.pump();
    expect(find.text('The tracker is shared.'), findsNothing);

    await tester.pumpWidget(
      const MaterialApp(
        home: DeskScreen(
          phase: 'listening',
          matches: ['PSPC tracker.xlsx'],
          notes: true,
          travel: 'I stop at payment.',
          draft: 'Draft: thanks, I will reply.',
        ),
      ),
    );
    expect(find.byKey(const Key('voice-phase')), findsOneWidget);
    expect(find.text('Jerry is taking notes'), findsOneWidget);
    expect(find.text('I stop at payment.'), findsOneWidget);
    expect(find.text('Send'), findsNothing);
  });
}
