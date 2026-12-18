import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:jerry/present/desk.dart';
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
    expect(planDisplay('connect the laptop to the TV')!.command, 'DisplaySwitch.exe /extend');
    final root = await Directory.systemTemp.createTemp('jerry-d');
    final sheet = File('${root.path}\\PSPC tracker.xlsx');
    final deck = File('${root.path}\\Friday deck.pptx');
    final brief = File('${root.path}\\brief.pdf');
    await sheet.writeAsString('sheet');
    await deck.writeAsString('deck');
    await brief.writeAsString('pdf');
    final hits = searchFiles('pspc trakcer', [sheet.path, deck.path, brief.path]);
    expect(hits.first.name, 'PSPC tracker.xlsx');
    expect(planOpen(sheet.path).command, contains('excel'));
    expect(planOpen(deck.path).command, contains('powerpnt.exe /s'));
    expect(planOpen(sheet.path).keys, 'ctrl+shift+f1');
    expect(planOpen(brief.path).command, contains('/MAX'));
    final sheetPlan = planOpen(sheet.path);
    final deckPlan = planOpen(deck.path);
    final pdfPlan = planOpen(brief.path);
    expect(sheetPlan.keys, 'ctrl+shift+f1');
    expect(deckPlan.command, contains('powerpnt.exe /s'));
    expect(pdfPlan.keys, 'f11');
    final launched = <String>[];
    final opened = await dispatchConfirmed(
      sheetPlan,
      confirmed: true,
      launch: (command) async {
        launched.add(command);
        final echo = await Process.run('cmd', ['/c', 'echo', command]);
        return echo.exitCode;
      },
    );
    expect(opened, isTrue);
    expect(launched.single, contains('excel'));
    expect(await dispatchConfirmed(sheetPlan, confirmed: false), isFalse);
    final echoed = await Process.run('cmd', ['/c', 'echo', sheetPlan.command]);
    expect(echoed.exitCode, 0);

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
    expect(
      written.nodes.any((node) => node.right > node.left && node.bottom > node.top && node.index > 0),
      isTrue,
      reason: writtenText,
    );
    final selected = await driver.perform(const ScreenStep(kind: 'key', text: 'ctrl+a'));
    expect(selected, isTrue);
    final held = planScreenControl(
      request: 'double click Send',
      screen: const ScreenSnapshot(
        packageName: 'com.example.messages',
        appLabel: 'Messages',
        nodes: [ScreenNode(id: 'send', text: 'Send', left: 10, top: 10, right: 40, bottom: 30, clickable: true)],
      ),
      enabled: true,
      guide: false,
    );
    expect(held.needsConfirmation, isTrue);
    expect(held.steps, isEmpty);
    final refused = planScreenControl(
      request: 'tap Search',
      screen: const ScreenSnapshot(
        packageName: 'paypal.exe',
        appLabel: 'PayPal',
        nodes: [ScreenNode(id: 'balance', text: 'your bank balance', left: 1, top: 1, right: 20, bottom: 20)],
      ),
      enabled: true,
      guide: false,
    );
    expect(refused.refused, isTrue);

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
    final scrolled = await driver.perform(const ScreenStep(kind: 'scroll', text: 'down'));
    expect(scrolled, isTrue);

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
