import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:jerry/screen/driver.dart';
import 'package:jerry/screen/loop.dart';
import 'package:jerry/screen/protocol.dart';

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  testWidgets('Jerry drives Notepad and File Explorer', (tester) async {
    expect(Platform.isWindows, isTrue);
    final driver = WindowsScreenDriver();
    final permitted = await driver.isPermitted();
    expect(permitted, isTrue, reason: 'UI Automation did not start');
    await driver.setEnabled(true);
    await driver.setIndicator('Jerry is watching');

    final notepad = await LiveScreenLoop().run(
      goal: 'Open Notepad and type a line',
      driver: driver,
      model: _NotepadModel(),
      maxSteps: 6,
      settle: const Duration(milliseconds: 1200),
    );
    expect(notepad.status, 'done', reason: '${notepad.status} ${notepad.speech}');
    expect(notepad.performed, contains('open_app'));
    expect(notepad.performed, contains('type'));
    final written = await driver.capture();
    final writtenText = written.nodes.map((node) => node.text).join('\n');
    expect(written.packageName.toLowerCase(), contains('notepad'));
    expect(writtenText, contains('Hello from Jerry'));

    final explorer = await LiveScreenLoop().run(
      goal: 'Open File Explorer',
      driver: driver,
      model: ScriptedScreenModel(['open explorer', 'done']),
      settle: const Duration(milliseconds: 1200),
    );
    expect(explorer.status, 'done', reason: '${explorer.status} ${explorer.speech}');
    final folder = await driver.capture();
    expect(folder.packageName.toLowerCase(), contains('explorer'));
    expect(folder.nodes, isNotEmpty, reason: folder.appLabel);

    await driver.setIndicator(null);
    await driver.stop();
    // The desktop integration host turns semantics on and leaves one handle.
    tester.binding.platformDispatcher.semanticsEnabledTestValue = false;
  }, timeout: const Timeout(Duration(minutes: 4)), semanticsEnabled: false);
}

class _NotepadModel implements ScreenModel {
  var _opened = false;
  var _typed = false;

  @override
  Future<String> next({
    required String goal,
    required ScreenSnapshot screen,
    required List<String> transcript,
  }) async {
    final onNotepad = screen.packageName.toLowerCase().contains('notepad');
    if (!_opened || !onNotepad) {
      _opened = true;
      return 'open notepad';
    }
    if (_typed || screen.nodes.any((node) => node.text.contains('Hello from Jerry'))) {
      return 'done';
    }
    if (!screen.nodes.any((node) => node.editable)) {
      return 'scroll down';
    }
    _typed = true;
    return 'type Hello from Jerry';
  }
}
