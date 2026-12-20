import 'package:flutter_test/flutter_test.dart';
import 'package:jerry/messages/oauth.dart';
import 'package:jerry/onboarding/controller.dart';
import 'package:jerry/product.dart';
import 'package:jerry/security/guards.dart';
import 'package:jerry/skills/voice_skills.dart';
import 'package:jerry/speech/speech_engine.dart';
import 'package:jerry/speech/wake_answer.dart';
import 'package:jerry/studio/router.dart';

void main() {
  test(
    'Hi Jerry, Hey Jerry, and Jerry all wake, and the stored phrase still wins',
    () {
      expect(commandAfterPhrase('Hi Jerry', 'Hey Jerry'), '');
      expect(commandAfterPhrase('Hey Jerry.', 'Hey Jerry'), '');
      expect(
        commandAfterPhrase('Jerry, what time is it', 'Hey Jerry'),
        'what time is it',
      );
      expect(
        commandAfterPhrase('Hey Nova open notes', 'Hey Nova'),
        'open notes',
      );
      expect(commandAfterPhrase('hello there', 'Hey Jerry'), isNull);
      expect(
        commandAfterPhrase(
          'Hi Jerry play Bollywood songs on YouTube',
          'Hey Jerry',
        ),
        'play Bollywood songs on YouTube',
      );
      final kept = planAssistantTurn(
        command: commandAfterPhrase(
          'Hi Jerry play Bollywood songs on YouTube',
          'Hey Jerry',
        )!,
        locked: false,
        hasAiKey: false,
      );
      expect(kept.args['url'], youtubeUrl('Bollywood songs'));
    },
  );

  test('the home greeting follows the time of day', () {
    expect(
      homeGreeting(DateTime(2026, 10, 25, 8)),
      'Good morning. $defaultWakeGreeting',
    );
    expect(
      homeGreeting(DateTime(2026, 10, 25, 14)),
      'Good afternoon. $defaultWakeGreeting',
    );
    expect(
      homeGreeting(DateTime(2026, 10, 25, 19)),
      'Good evening. $defaultWakeGreeting',
    );
    expect(
      homeGreeting(DateTime(2026, 10, 25, 8), greeting: 'Hello there'),
      'Hello there',
    );
  });

  test('a bare wake greets and listens again', () {
    final plan = planWakeAnswer('', locked: true);
    expect(plan.speech, defaultWakeGreeting);
    expect(plan.listenAgain, isTrue);
    expect(plan.run, isFalse);
    final turn = planAssistantTurn(command: '', locked: false, hasAiKey: false);
    expect(turn.kind, 'greeting');
    expect(turn.speech, defaultWakeGreeting);
    expect(turn.listenAgain, isTrue);
    expect(turn.sends, isFalse);
  });

  test(
    'personal setup fills Jerry, a male voice, wake, and the self-hosted relay',
    () {
      final setup = DemoOnboarding();
      setup.personalSetup();
      expect(setup.snapshot.assistantName, 'Jerry');
      expect(setup.snapshot.voiceId, 'male');
      expect(setup.snapshot.wakePhrase, 'Hey Jerry');
      expect(setup.snapshot.relayMode, 'self_hosted');
      expect(setup.snapshot.relayUrl, selfHostedRelayUrl);
      expect(setup.snapshot.modelName, modelDefaults['gemini']);
      expect(setup.snapshot.modelRoute, 'device');
      setup.setSelfHostedUrl('http://192.168.1.20:8787');
      expect(setup.snapshot.relayUrl, 'http://192.168.1.20:8787');
      setup.setSelfHostedUrl('file:///tmp/relay');
      expect(setup.snapshot.relayUrl, 'http://192.168.1.20:8787');
    },
  );

  test('banking and cards are refused, and a JERRY account is not', () {
    expect(financialRefusal('sign in to my JERRY account'), isNull);
    expect(financialRefusal('what is my account'), isNull);
    expect(financialRefusal('update my account name'), isNull);
    const refused = [
      'what is my bank balance',
      'what is my card balance',
      'what is my checking balance',
      'what is my savings balance',
      'what is the balance on my debit card',
      'what is my salary',
      'show my paycheck',
      'show my paycheque',
      'what are my wages',
      'what is my payroll',
      'show my direct deposit',
      'read my bank statement',
      'what is my credit limit',
      'what is my brokerage account balance',
    ];
    for (final phrase in refused) {
      expect(financialRefusal(phrase), financialRefusalSpeech, reason: phrase);
    }
    final blocked = planAssistantTurn(
      command: 'what is my bank balance',
      locked: false,
      hasAiKey: true,
    );
    expect(blocked.kind, 'financial');
    expect(blocked.speech, financialRefusalSpeech);
    expect(blocked.askModel, isFalse);
    expect(blocked.sends, isFalse);
  });

  test('email triage drafts a reply and never sends', () {
    final notes = [
      const MailNote(
        sender: 'ada@example.com',
        subject: 'Flight change',
        body: 'Please reply with the new time.',
      ),
      const MailNote(
        sender: 'bank@example.com',
        subject: 'Your account balance',
        body: 'Please reply with the code.',
      ),
    ];
    final turn = planAssistantTurn(
      command: 'check my emails',
      locked: false,
      hasAiKey: true,
      inbox: notes,
    );
    expect(turn.kind, 'email');
    expect(turn.sends, isFalse);
    expect(turn.needsConfirmation, isFalse);
    expect(turn.speech, contains('Important'));
    expect(turn.drafts, isNotEmpty);
    expect(turn.drafts.join(' '), contains('ada@example.com'));
    expect(turn.drafts.join(' '), isNot(contains('account balance')));
    final confirmed = confirmAssistantTurn(turn);
    expect(confirmed.sends, isFalse);
    expect(confirmed.speech, contains('will not send'));
  });

  test('travel, twice-daily reminders, health reminders, and YouTube stay local', () {
    final now = DateTime(2026, 10, 25, 8);
    final trip = planAssistantTurn(
      command: 'check my travel schedule',
      locked: false,
      hasAiKey: false,
      now: now,
      travel: [
        TravelFact(
          kind: 'flight',
          title: 'Flight to Dubai',
          when: DateTime(2026, 10, 27, 9, 30),
        ),
        TravelFact(
          kind: 'hotel',
          title: 'Hotel check-in',
          when: DateTime(2026, 10, 27, 15),
        ),
      ],
    );
    expect(trip.kind, 'travel');
    expect(trip.speech, contains('Flight to Dubai'));
    expect(trip.speech, contains('Hotel check-in'));
    expect(trip.askModel, isFalse);

    final twice = planAssistantTurn(
      command:
          'remember the passport is in the blue bag and remind me twice a day',
      locked: false,
      hasAiKey: false,
      now: now,
    );
    expect(twice.kind, 'reminder');
    expect(twice.speech, contains('9:00'));
    expect(twice.speech, contains('18:00'));
    expect(twice.notices, hasLength(2));
    expect(twice.notices.map((notice) => notice.dueAt.hour), [9, 18]);

    final water = planAssistantTurn(
      command: 'remind me to drink water',
      locked: false,
      hasAiKey: false,
      now: now,
    );
    expect(water.kind, 'health');
    expect(water.speech, contains('9:00'));
    expect(water.speech, contains('18:00'));

    final song = planAssistantTurn(
      command: 'play Bollywood songs on YouTube',
      locked: false,
      hasAiKey: false,
    );
    expect(song.kind, 'youtube');
    expect(song.args['url'], youtubeUrl('Bollywood songs'));
    expect(song.sends, isFalse);
  });

  test('timers, calls, texts, jokes, shopping, and maps confirm before they leave the app', () {
    final now = DateTime(2026, 10, 25, 8);
    final timer = planAssistantTurn(
      command: 'set a 5 minute timer',
      locked: false,
      hasAiKey: false,
      now: now,
    );
    expect(timer.kind, 'timer');
    expect(timer.speech, contains('5 minute'));
    expect(timer.notices.single.dueAt, now.add(const Duration(minutes: 5)));

    final call = planAssistantTurn(
      command: 'call +14155550100',
      locked: false,
      hasAiKey: true,
    );
    expect(call.kind, 'call');
    expect(call.needsConfirmation, isTrue);
    expect(call.sends, isFalse);
    final dial = confirmAssistantTurn(call);
    expect(dial.needsConfirmation, isFalse);
    expect(dial.args['number'], '+14155550100');

    final sms = planAssistantTurn(
      command: 'text +14155550100 I am running late',
      locked: false,
      hasAiKey: true,
    );
    expect(sms.kind, 'sms');
    expect(sms.needsConfirmation, isTrue);
    expect(sms.sends, isFalse);

    final joke = planAssistantTurn(
      command: 'tell me a joke',
      locked: false,
      hasAiKey: false,
    );
    expect(joke.kind, 'joke');
    expect(joke.speech, isNotEmpty);

    final list = planAssistantTurn(
      command: 'add milk to my shopping list',
      locked: false,
      hasAiKey: false,
    );
    expect(list.kind, 'shopping');
    expect(list.shopping, ['milk']);

    final maps = planAssistantTurn(
      command: 'navigate to the airport',
      locked: false,
      hasAiKey: false,
    );
    expect(maps.kind, 'maps');
    expect(maps.args['url'], mapsUrl('the airport'));
  });

  test('a missing model key is spoken, and a handoff is not delegated', () {
    final clock = planAssistantTurn(
      command: 'what time is it',
      locked: false,
      hasAiKey: false,
      now: DateTime(2026, 12, 20, 9, 5),
    );
    expect(clock.kind, 'time');
    expect(clock.speech, 'It is 9:05 AM.');
    expect(clock.askModel, isFalse);

    final site = planAssistantTurn(
      command: 'open youtube',
      locked: false,
      hasAiKey: false,
    );
    expect(site.kind, 'open');
    expect(site.args['url'], 'https://www.youtube.com');

    final missing = planAssistantTurn(
      command: 'what is the weather',
      locked: false,
      hasAiKey: false,
    );
    expect(missing.kind, 'missing_key');
    expect(missing.speech, missingAiKeySpeech);
    expect(missing.askModel, isFalse);

    final food = handoffFor('order pasta from the corner restaurant');
    expect(food, isNotNull);
    expect(food!.kind, 'food');
    expect(food.needsConfirmation, isTrue);
    expect(food.delegated, isFalse);
    expect(food.speech, contains('Nothing was ordered'));

    final book = planAssistantTurn(
      command: 'book a flight to Dubai',
      locked: false,
      hasAiKey: true,
    );
    expect(book.kind, 'handoff');
    expect(book.args['handoff'], 'flight_book');
    expect(book.speech.toLowerCase(), contains('will not book'));
    expect(book.speech.toLowerCase(), contains('payment page'));
    expect(book.args['url'], contains('travel/flights'));

    final meeting = planAssistantTurn(
      command: 'add a meeting site review',
      locked: false,
      hasAiKey: false,
    );
    expect(meeting.kind, 'calendar');
    expect(meeting.needsConfirmation, isTrue);
  });

  test('calendar write scope is optional and mail stays draft-only', () {
    final readOnly = authorizeUrl(
      provider: 'outlook',
      clientId: 'client-1',
      challenge: 'challenge',
      state: 'state-1',
    );
    expect(readOnly, contains('Calendars.Read'));
    expect(readOnly, isNot(contains('Calendars.ReadWrite')));
    expect(readOnly, isNot(contains('Mail.Send')));
    final write = authorizeUrl(
      provider: 'outlook',
      clientId: 'client-1',
      challenge: 'challenge',
      state: 'state-1',
      calendarWrite: true,
    );
    expect(write, contains('Calendars.ReadWrite'));
    expect(write, isNot(contains('Mail.Send')));
    expect(mailScopes('gmail', calendarWrite: true), contains('calendar.events'));
    expect(mailScopes('gmail'), isNot(contains('gmail.send')));
  });
}
