import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:jerry/api/jerry_api.dart';
import 'package:jerry/session/chat_coordinator.dart';
import 'package:jerry/session/token_store.dart';
import 'package:jerry/studio/live.dart';
import 'package:jerry/studio/router.dart';
import 'package:jerry/studio/studio_screen.dart';

void main() {
  test('the device calls the provider, falls back, and keeps the key out of the body', () async {
    final transport = ScriptedTransport([
      const LiveReply(status: 429, body: '{"error":"quota"}'),
      const LiveReply(status: 200, body: '{"choices":[{"message":{"content":"pong"}}]}'),
    ]);
    const anthropic = ProviderConfig(id: 'anthropic', baseUrl: 'https://api.anthropic.com', model: 'claude', apiKey: 'sk-a', enabled: true);
    const openai = ProviderConfig(id: 'openai', baseUrl: 'https://api.openai.com/v1', model: 'gpt', apiKey: 'sk-o', enabled: true);
    final answer = await completeWithFallback(
      task: 'reasoning',
      providers: const [openai, anthropic],
      messages: const [
        {'role': 'user', 'content': 'Reply with pong'},
      ],
      transport: transport,
      stream: true,
    );
    expect(answer.providerId, 'openai');
    expect(answer.text, 'pong');
    expect(transport.calls.first.url, contains('/v1/messages'));
    expect(transport.calls.first.headers['x-api-key'], 'sk-a');
    expect(transport.calls.first.body, isNot(contains('sk-a')));
    expect(transport.calls.last.headers['Authorization'], 'Bearer sk-o');
    expect(jsonDecode(transport.calls.last.body!)['stream'], isTrue);

    final vision = chatCall(
      provider: openai,
      messages: const [
        {'role': 'user', 'content': 'What is in this photo?'},
      ],
      imageBase64: 'aaaa',
      stream: false,
    );
    final visionBody = jsonDecode(vision.body!) as Map;
    expect(visionBody.containsKey('api_key'), isFalse);
    expect(vision.body, contains('image_url'));
    expect(vision.headers['Authorization'], 'Bearer sk-o');

    final search = ScriptedTransport([
      const LiveReply(status: 500, body: ''),
      const LiveReply(status: 200, body: '{"AbstractText":"A planning firm","AbstractURL":"https://example.com/n","Heading":"Northwind"}'),
    ]);
    final hits = await searchWeb(
      query: 'Northwind',
      providers: const [SearchConfig(id: 'brave', apiKey: 'brave-key', enabled: true)],
      transport: search,
    );
    expect(search.calls.first.headers['X-Subscription-Token'], 'brave-key');
    expect(hits.single.url, 'https://example.com/n');
    expect(estimateUsd('video', 'veo'), '2.00');
    expect(requiresConfirmation('video'), isTrue);
    expect(requiresConfirmation('chat'), isFalse);

    final removal = imageCall(provider: openai, prompt: 'Remove the background. Keep the subject.', imageBase64: 'aaaa');
    expect(removal.url, endsWith('/images/edits'));
    expect(removal.body, contains('Remove the background'));
    expect(jsonDecode(removal.body!).containsKey('api_key'), isFalse);

    final videoTransport = ScriptedTransport([
      const LiveReply(status: 500, body: ''),
      const LiveReply(status: 200, body: '{"id":"task-1"}'),
      const LiveReply(status: 200, body: '{"status":"SUCCEEDED","output":["https://cdn.example/v.mp4"]}'),
      LiveReply(status: 200, body: '', bytes: const [1, 2, 3]),
    ]);
    const veo = ProviderConfig(id: 'veo', baseUrl: 'https://generativelanguage.googleapis.com', model: 'veo-3', apiKey: 'veo-key', enabled: true);
    const runway = ProviderConfig(id: 'runway', baseUrl: 'https://api.dev.runwayml.com', model: 'gen4.5', apiKey: 'rw-key', enabled: true);
    final video = await generateVideo(
      prompt: 'the site walk',
      providers: const [veo, runway],
      transport: videoTransport,
      order: const ['veo', 'runway'],
    );
    expect(video?.providerId, 'runway');
    expect(video?.bytes, [1, 2, 3]);
    expect(videoTransport.calls[1].headers['Authorization'], 'Bearer rw-key');
    expect(videoTransport.calls[1].body, isNot(contains('rw-key')));

    final uploaded = <String, int>{};
    final finished = <String, String>{};
    final sent = await finishLaptopDelivery(
      upload: (name, bytes) async {
        uploaded[name] = bytes.length;
        return {'file_id': 'file-1'};
      },
      finish: (jobId, result) async {
        finished[jobId] = result;
        return {'id': jobId};
      },
      jobId: 'job-1',
      fileName: 'video-copy.mp4',
      bytes: const [9, 9],
      summary: 'The new video is video-copy.mp4.',
    );
    expect(uploaded['video-copy.mp4'], 2);
    expect(sent, contains('file-1'));
    expect(finished['job-1'], contains('ready on the phone'));
    final held = await finishLaptopDelivery(
      upload: (name, bytes) async => {'file_id': 'nope'},
      finish: (jobId, result) async {
        finished[jobId] = result;
        return {'id': jobId};
      },
      jobId: 'job-2',
      fileName: 'big.mp4',
      bytes: List<int>.filled(relayFileLimit + 1, 1),
      summary: 'The new video is big.mp4.',
    );
    expect(held, contains('stayed on the laptop'));
    expect(finished['job-2'], contains('stayed on the laptop'));
  });

  test('a studio plan is executed on the device and the relay never sees the key', () async {
    final api = _PlanApi();
    final transport = ScriptedTransport([
      const LiveReply(status: 200, body: '{"AbstractText":"Cement prices","AbstractURL":"https://example.com/c","Heading":"Cement"}'),
    ]);
    final coordinator = ChatCoordinator(api: api, transport: transport);
    const openai = ProviderConfig(id: 'openai', baseUrl: 'https://api.openai.com/v1', model: 'gpt', apiKey: 'sk-secret', enabled: true);
    final reply = await coordinator.send(
      const AccountSession(token: 'token', userId: 'user', email: 'ada@example.com'),
      text: 'Search the web for cement.',
      model: const ModelChoice(choice: 'connected', baseUrl: 'https://api.openai.com/v1', model: 'gpt', apiKey: 'sk-secret', route: 'device'),
      localProviders: const [openai],
    );
    expect(reply, contains('https://example.com/c'));
    expect(api.studioLog.single['providers'].toString(), isNot(contains('sk-secret')));
  });

  testWidgets('search keys start empty and the person can put Veo first', (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        home: StudioScreen(
          api: MemoryJerryApi(),
          session: const AccountSession(token: 'token', userId: 'user', email: 'ada@example.com'),
        ),
      ),
    );
    expect(tester.widget<TextField>(find.byKey(const Key('search-key-brave'))).controller!.text, isEmpty);
    expect(tester.widget<TextField>(find.byKey(const Key('search-cx-google'))).controller!.text, isEmpty);
    expect(tester.widget<TextField>(find.byKey(const Key('studio-image-b64'))).controller!.text, isEmpty);
    expect(tester.widget<SwitchListTile>(find.byKey(const Key('search-brave'))).value, isFalse);
    expect(tester.widget<SwitchListTile>(find.byKey(const Key('provider-higgsfield'))).value, isFalse);
    expect(find.text('runway, veo, sora'), findsOneWidget);
    await tester.ensureVisible(find.byKey(const Key('video-up-veo')));
    await tester.tap(find.byKey(const Key('video-up-veo')));
    await tester.pump();
    expect(find.text('veo, runway, sora'), findsOneWidget);
  });

  test('a retired or busy Gemini model tries the next name before the next provider', () async {
    expect(modelDefaults['gemini'], 'gemini-3.8-flash');
    expect(modelDefaults['openai'], 'gpt-4o-mini');
    expect(modelDefaults['anthropic'], 'claude-haiku-4-5');
    expect(modelDefaults['kimi'], 'kimi-k3');
    expect(geminiAttemptOrder('gemini-2.5-flash').take(2), ['gemini-2.5-flash', 'gemini-3.8-flash']);
    expect(geminiModelRetry(404, 'gemini-2.0-flash is no longer available'), isTrue);
    expect(geminiModelRetry(503, 'high demand'), isTrue);
    expect(geminiModelRetry(429, 'quota'), isFalse);

    final transport = ScriptedTransport([
      const LiveReply(status: 404, body: '{"error":{"message":"gemini-2.0-flash is no longer available"}}'),
      const LiveReply(status: 503, body: '{"error":{"message":"high demand"}}'),
      const LiveReply(status: 200, body: '{"candidates":[{"content":{"parts":[{"text":"pong"}]}}]}'),
    ]);
    const gemini = ProviderConfig(id: 'gemini', baseUrl: 'https://generativelanguage.googleapis.com', model: 'gemini-2.0-flash', apiKey: 'gem-key', enabled: true);
    final answer = await completeWithFallback(
      task: 'chat',
      providers: const [gemini],
      messages: const [
        {'role': 'user', 'content': 'Reply with pong'},
      ],
      transport: transport,
      stream: false,
    );
    expect(answer.providerId, 'gemini');
    expect(answer.text, 'pong');
    expect(transport.calls.length, 3);
    expect(transport.calls[0].url, contains('/models/gemini-2.0-flash:generateContent'));
    expect(transport.calls[1].url, contains('/models/gemini-3.8-flash:generateContent'));
    expect(transport.calls[2].url, contains('/models/gemini-3.1-flash-lite:generateContent'));
    expect(transport.calls.last.body, isNot(contains('gem-key')));

    final listed = parseGeminiModels(
      '{"models":[{"name":"models/gemini-3.8-flash","supportedGenerationMethods":["generateContent"]},{"name":"models/text-embedding-004","supportedGenerationMethods":["embedContent"]}]}',
    );
    expect(listed, ['gemini-3.8-flash']);
  });

  testWidgets('load models lists generateContent models for the key', (tester) async {
    final transport = ScriptedTransport([
      const LiveReply(
        status: 200,
        body: '{"models":[{"name":"models/gemini-3.8-flash","supportedGenerationMethods":["generateContent"]},{"name":"models/text-embedding-004","supportedGenerationMethods":["embedContent"]}]}',
      ),
    ]);
    await tester.pumpWidget(
      MaterialApp(
        home: StudioScreen(
          api: MemoryJerryApi(),
          session: const AccountSession(token: 'token', userId: 'user', email: 'ada@example.com'),
          transport: transport,
        ),
      ),
    );
    expect(tester.widget<TextField>(find.byKey(const Key('provider-model-gemini'))).controller!.text, isEmpty);
    await tester.enterText(find.byKey(const Key('provider-key-gemini')), 'gem-key');
    await tester.ensureVisible(find.byKey(const Key('provider-models-gemini')));
    await tester.tap(find.byKey(const Key('provider-models-gemini')));
    await tester.pumpAndSettle();
    expect(transport.calls.single.method, 'GET');
    expect(transport.calls.single.url, contains('/v1beta/models?key=gem-key'));
    expect(transport.calls.single.body, isNull);
    expect(find.text('text-embedding-004'), findsNothing);
    await tester.ensureVisible(find.byKey(const Key('gemini-choice-gemini-3.8-flash')));
    await tester.tap(find.byKey(const Key('gemini-choice-gemini-3.8-flash')));
    await tester.pump();
    expect(tester.widget<TextField>(find.byKey(const Key('provider-model-gemini'))).controller!.text, 'gemini-3.8-flash');
  });

  test('OpenRouter retries a rate limit, a refusal, and an empty reply', () async {
    const gemini = ProviderConfig(id: 'gemini', baseUrl: 'https://generativelanguage.googleapis.com', model: 'gemini-3.8-flash', apiKey: 'gem', enabled: true);
    const openrouter = ProviderConfig(id: 'openrouter', baseUrl: '', model: '', apiKey: 'or-key', enabled: true);
    const openai = ProviderConfig(id: 'openai', baseUrl: 'https://api.openai.com/v1', model: 'gpt-4o-mini', apiKey: 'sk-o', enabled: true);
    expect(chooseProvider('chat', const [openai, openrouter, gemini])?.id, 'gemini');
    expect(chooseProvider('chat', const [openai, openrouter, gemini], failed: {'gemini'})?.id, 'openrouter');
    expect(openrouter.public['base_url'], 'https://openrouter.ai/api/v1');
    expect(openrouter.public['model'], isEmpty);
    rememberOpenRouterModels(const ['google/gemma-4-31b-it:free', 'alpha/one:free', 'beta/two:free', 'gamma/three:free']);
    expect(openrouter.public.containsKey('api_key'), isFalse);

    final transport = ScriptedTransport([
      const LiveReply(status: 429, body: '{"error":"upstream rate limit"}'),
      const LiveReply(status: 403, body: '{"error":"agentic harness only"}'),
      const LiveReply(status: 200, body: '{"choices":[{"message":{"content":""}}]}'),
      const LiveReply(status: 200, body: '{"choices":[{"message":{"content":"pong"}}]}'),
    ]);
    const started = ProviderConfig(
      id: 'openrouter',
      baseUrl: 'https://openrouter.ai/api/v1',
      model: 'google/gemma-4-31b-it:free',
      apiKey: 'or-key',
      enabled: true,
    );
    final answer = await completeWithFallback(
      task: 'chat',
      providers: const [started],
      messages: const [
        {'role': 'user', 'content': 'Reply with pong'},
      ],
      transport: transport,
      stream: false,
    );
    expect(answer.providerId, 'openrouter');
    expect(answer.text, 'pong');
    expect(transport.calls.length, 4);
    expect(jsonDecode(transport.calls[0].body!)['model'], 'google/gemma-4-31b-it:free');
    expect(jsonDecode(transport.calls[1].body!)['model'], 'alpha/one:free');
    expect(jsonDecode(transport.calls[2].body!)['model'], 'beta/two:free');
    expect(jsonDecode(transport.calls[3].body!)['model'], 'gamma/three:free');
    expect(jsonDecode(transport.calls.last.body!)['max_tokens'], 1024);
    expect(transport.calls.first.headers['Authorization'], 'Bearer or-key');
    expect(transport.calls.first.headers['HTTP-Referer'], 'JERRY');
    expect(transport.calls.first.headers['X-Title'], 'JERRY');
    expect(transport.calls.first.url, 'https://openrouter.ai/api/v1/chat/completions');
    expect(transport.calls.first.body, isNot(contains('or-key')));

    final names = parseOpenRouterModels('{"data":[{"id":"nvidia/nemotron-3-super-120b-a12b:free"},{"id":"openai/gpt-4o"}]}');
    expect(names, ['nvidia/nemotron-3-super-120b-a12b:free']);
    final filtered = parseOpenRouterModels(
      '{"data":['
      '{"id":"~hidden:free","architecture":{"modality":"text->text"},"pricing":{"prompt":"0","completion":"0"}},'
      '{"id":"google/lyria-3:free","architecture":{"modality":"text->audio"},"pricing":{"prompt":"0","completion":"0"}},'
      '{"id":"acme/tools:free","description":"tool-required agent","architecture":{"modality":"text->text"},"pricing":{"prompt":"0","completion":"0"}},'
      '{"id":"acme/chat:free","architecture":{"modality":"text->text","output_modalities":["text"]},"pricing":{"prompt":"0","completion":"0"}}'
      ']}',
    );
    expect(filtered, ['acme/chat:free']);
  });

  testWidgets('free models only lists OpenRouter ids ending in :free', (tester) async {
    final transport = ScriptedTransport([
      const LiveReply(status: 200, body: '{"data":[{"id":"nvidia/nemotron-3-super-120b-a12b:free"},{"id":"openai/gpt-4o"}]}'),
    ]);
    await tester.pumpWidget(
      MaterialApp(
        home: StudioScreen(
          api: MemoryJerryApi(),
          session: const AccountSession(token: 'token', userId: 'user', email: 'ada@example.com'),
          transport: transport,
        ),
      ),
    );
    expect(tester.widget<SwitchListTile>(find.byKey(const Key('provider-openrouter'))).value, isFalse);
    expect(tester.widget<SwitchListTile>(find.byKey(const Key('openrouter-free'))).value, isFalse);
    expect(tester.widget<TextField>(find.byKey(const Key('provider-model-openrouter'))).controller!.text, isEmpty);
    await tester.enterText(find.byKey(const Key('provider-key-openrouter')), 'or-key');
    await tester.ensureVisible(find.byKey(const Key('openrouter-free')));
    await tester.tap(find.byKey(const Key('openrouter-free')));
    await tester.pumpAndSettle();
    expect(transport.calls.single.method, 'GET');
    expect(transport.calls.single.url, 'https://openrouter.ai/api/v1/models');
    expect(transport.calls.single.headers['Authorization'], 'Bearer or-key');
    expect(transport.calls.single.body, isNull);
    expect(find.text('openai/gpt-4o'), findsNothing);
    await tester.ensureVisible(find.byKey(const Key('openrouter-choice-nvidia/nemotron-3-super-120b-a12b:free')));
    await tester.tap(find.byKey(const Key('openrouter-choice-nvidia/nemotron-3-super-120b-a12b:free')));
    await tester.pump();
    expect(tester.widget<TextField>(find.byKey(const Key('provider-model-openrouter'))).controller!.text, 'nvidia/nemotron-3-super-120b-a12b:free');
  });
}

class _PlanApi extends MemoryJerryApi {
  @override
  Future<Map<String, dynamic>> studioAsk(
    AccountSession session, {
    required String text,
    bool online = true,
    String? targetDeviceId,
    List<Map<String, dynamic>> providers = const [],
    List<String> videoOrder = const [],
  }) async {
    studioLog.add({'text': text, 'providers': providers});
    return {
      'reply': 'The device will search.',
      'tools': [
        {'name': 'web_search', 'status': 'needs_device', 'query': 'cement'},
      ],
    };
  }
}
