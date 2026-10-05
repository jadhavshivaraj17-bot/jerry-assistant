import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:jerry/api/jerry_api.dart';
import 'package:jerry/studio/router.dart';
import 'package:jerry/studio/studio_screen.dart';

void main() {
  test('the router prefers a configured provider and falls back', () {
    expect(chooseProvider('reasoning', const []), isNull);
    const anthropic = ProviderConfig(
      id: 'anthropic',
      baseUrl: 'https://api.anthropic.com',
      model: 'claude',
      apiKey: 'sk-a',
      enabled: true,
    );
    const openai = ProviderConfig(
      id: 'openai',
      baseUrl: 'https://api.openai.com/v1',
      model: 'gpt',
      apiKey: 'sk-o',
      enabled: true,
    );
    expect(chooseProvider('reasoning', const [openai, anthropic])?.id, 'anthropic');
    expect(chooseProvider('reasoning', const [openai, anthropic], failed: {'anthropic'})?.id, 'openai');
    expect(chooseVideoPlugin(const [openai]), isNull);
    const runway = ProviderConfig(id: 'runway', baseUrl: 'https://api.runwayml.com', model: 'gen', apiKey: 'sk-r', enabled: true);
    const sora = ProviderConfig(id: 'sora', baseUrl: 'https://api.openai.com/v1', model: 'sora', apiKey: 'sk-s', enabled: true);
    expect(chooseVideoPlugin(const [sora, runway])?.id, 'runway');
    final shaped = providerRequest(wire: 'anthropic', baseUrl: 'https://api.anthropic.com', model: 'claude', content: 'Hello');
    expect(shaped['auth'], 'x-api-key');
    expect(shaped['body'].toString().contains('sk-'), isFalse);
    expect(() => ffmpegPlan(action: 'trim', source: 'clip.mp4', dest: 'clip.mp4'), throwsStateError);
    expect(ffmpegPlan(action: 'trim', source: 'clip.mp4', dest: 'clip-copy.mp4').first, 'ffmpeg');
  });

  testWidgets('providers start off and a video asks before it runs', (tester) async {
    final api = MemoryJerryApi();
    await tester.pumpWidget(
      MaterialApp(
        home: StudioScreen(
          api: api,
          session: const AccountSession(token: 'token', userId: 'user', email: 'ada@example.com'),
        ),
      ),
    );
    expect(tester.widget<SwitchListTile>(find.byKey(const Key('provider-openai'))).value, isFalse);
    expect(tester.widget<SwitchListTile>(find.byKey(const Key('provider-gemini'))).value, isFalse);
    expect(tester.widget<SwitchListTile>(find.byKey(const Key('video-runway'))).value, isFalse);
    expect(tester.widget<TextField>(find.byKey(const Key('provider-key-openai'))).controller!.text, isEmpty);
    expect(tester.widget<TextField>(find.byKey(const Key('provider-url-openai'))).controller!.text, isEmpty);
    expect(tester.widget<TextField>(find.byKey(const Key('provider-model-openai'))).controller!.text, isEmpty);
    await tester.enterText(find.byKey(const Key('studio-query')), 'the site walk');
    await tester.ensureVisible(find.byKey(const Key('studio-video')));
    await tester.tap(find.byKey(const Key('studio-video')));
    await tester.pumpAndSettle();
    expect(find.textContaining('Nothing runs until you confirm.'), findsOneWidget);
    expect(api.studioLog.single['text'], 'Make a short video of the site walk.');
    expect(find.textContaining('Answered by'), findsNothing);
    await tester.ensureVisible(find.byKey(const Key('studio-confirm')));
    await tester.tap(find.byKey(const Key('studio-confirm')));
    await tester.pumpAndSettle();
    expect(find.textContaining('Answered by OpenAI.'), findsOneWidget);
    expect(api.studioLog.last['text'], 'Yes, make the video.');
  });
}
