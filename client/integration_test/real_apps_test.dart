import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:jerry/screen/driver.dart';
import 'package:jerry/screen/loop.dart';
import 'package:jerry/screen/protocol.dart';

/// Drives the accessibility service on a booted emulator.
/// The workflow enables the service; this test waits until it is connected.
void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  testWidgets('Jerry drives Settings, Clock, and Chrome', (tester) async {
    final driver = AndroidScreenDriver();
    await _waitForService(driver);
    await driver.setIndicator('Jerry is watching');

    final settings = await LiveScreenLoop().run(
      goal: 'Open Settings and open Network',
      driver: driver,
      model: _SettingsModel(),
      maxSteps: 12,
    );
    expect(
      settings.status,
      'done',
      reason: '${settings.status} ${settings.speech}',
    );
    expect(settings.performed, contains('open_app'));
    expect(settings.performed, contains('tap'));
    final network = await _waitFor(
      driver,
      (shot) => shot.nodes.any(
        (node) => RegExp(
          r'wi-?fi|internet|sim|mobile network|hotspot',
          caseSensitive: false,
        ).hasMatch(node.text),
      ),
      'Settings did not open a network page',
    );
    expect(network.packageName, contains('settings'));

    final clock = await LiveScreenLoop().run(
      goal: 'Open Clock and set a one-minute timer',
      driver: driver,
      model: _ClockModel(),
      maxSteps: 12,
    );
    expect(clock.status, 'done', reason: '${clock.status} ${clock.speech}');
    expect(clock.performed, contains('open_app'));
    expect(
      clock.performed.where((kind) => kind == 'tap').length,
      greaterThanOrEqualTo(2),
    );
    final timer = await _waitFor(
      driver,
      (shot) => shot.nodes.any(
        (node) => RegExp(
          r'1 minute|1 second|00:00:01|00:01:00|0:01',
          caseSensitive: false,
        ).hasMatch(node.text),
      ),
      'Clock did not show a one-minute timer',
    );
    expect(timer.packageName.toLowerCase(), contains('clock'));

    final chrome = await LiveScreenLoop().run(
      goal: 'Open Chrome and type a URL',
      driver: driver,
      model: _ChromeModel(),
      maxSteps: 18,
    );
    expect(chrome.status, 'done', reason: '${chrome.status} ${chrome.speech}');
    expect(chrome.performed, contains('type'));
    await _waitFor(
      driver,
      (shot) => shot.nodes.any(
        (node) => node.text.toLowerCase().contains('example.com'),
      ),
      'Chrome did not show the typed URL',
    );

    expect(
      await _typeIntoEditable(driver, 'Send'),
      isTrue,
      reason: 'Chrome has no text field for the confirm check',
    );
    await Future<void>.delayed(const Duration(milliseconds: 800));
    final confirm = await LiveScreenLoop().run(
      goal: 'Tap Send and wait',
      driver: driver,
      model: ScriptedScreenModel(['tap Send']),
    );
    expect(confirm.status, 'confirm', reason: confirm.speech);
    expect(confirm.performed, isEmpty);

    expect(
      await _typeIntoEditable(driver, 'your bank balance'),
      isTrue,
      reason: 'Chrome field moved after the confirm check',
    );
    await Future<void>.delayed(const Duration(milliseconds: 800));
    final refused = await LiveScreenLoop().run(
      goal: 'Do not act on a financial screen',
      driver: driver,
      model: ScriptedScreenModel(['scroll down']),
    );
    expect(refused.status, 'refused', reason: refused.speech);
    expect(refused.speech.toLowerCase(), contains('bank'));
    expect(refused.performed, isEmpty);
  }, timeout: const Timeout(Duration(minutes: 8)), semanticsEnabled: false);
}

Future<bool> _typeIntoEditable(AndroidScreenDriver driver, String text) async {
  for (var attempt = 0; attempt < 3; attempt++) {
    final shot = await driver.capture();
    final field = shot.nodes.cast<ScreenNode?>().firstWhere(
      (node) => node!.editable,
      orElse: () => null,
    );
    if (field != null) {
      final typed = await driver.perform(
        ScreenStep(kind: 'type', nodeId: field.id, text: text, x: field.centerX, y: field.centerY),
      );
      if (typed) {
        return true;
      }
    }
    await Future<void>.delayed(const Duration(milliseconds: 500));
  }
  return false;
}

Future<void> _waitForService(AndroidScreenDriver driver) async {
  final end = DateTime.now().add(const Duration(seconds: 90));
  while (DateTime.now().isBefore(end)) {
    final permitted = await driver.isPermitted();
    await driver.setEnabled(true);
    final shot = await driver.capture();
    if (permitted && shot.width > 0) {
      return;
    }
    await Future<void>.delayed(const Duration(milliseconds: 500));
  }
  fail('The accessibility service did not connect.');
}

Future<ScreenSnapshot> _waitFor(
  ScreenDriver driver,
  bool Function(ScreenSnapshot shot) ok,
  String why,
) async {
  final end = DateTime.now().add(const Duration(seconds: 20));
  var last = const ScreenSnapshot(packageName: '', appLabel: '');
  while (DateTime.now().isBefore(end)) {
    last = await driver.capture();
    if (ok(last)) {
      return last;
    }
    await Future<void>.delayed(const Duration(milliseconds: 400));
  }
  fail(
    '$why. package=${last.packageName} nodes=${last.nodes.map((node) => node.text).take(12).join(' | ')}',
  );
}

class _SettingsModel implements ScreenModel {
  var _opened = false;
  var _tapped = false;

  @override
  Future<String> next({
    required String goal,
    required ScreenSnapshot screen,
    required List<String> transcript,
  }) async {
    final dialog = _systemDialog(screen);
    if (dialog != null) {
      return dialog;
    }
    final onSettings = screen.packageName.contains('settings');
    if (!_opened || !onSettings) {
      _opened = true;
      return 'open Settings';
    }
    if (_tapped) {
      return 'done';
    }
    final network = screen.nodes.cast<ScreenNode?>().firstWhere(
      (node) => node!.text.toLowerCase().contains('network'),
      orElse: () => null,
    );
    if (network == null) {
      return 'scroll down';
    }
    _tapped = true;
    return 'tap ${network.text.split('\n').first.trim()}';
  }
}

class _ClockModel implements ScreenModel {
  var _phase = 0;

  @override
  Future<String> next({
    required String goal,
    required ScreenSnapshot screen,
    required List<String> transcript,
  }) async {
    final dialog = _systemDialog(screen);
    if (dialog != null) {
      return dialog;
    }
    final onClock = screen.packageName.toLowerCase().contains('clock');
    if (_phase == 0 || !onClock) {
      _phase = 1;
      return 'open Clock';
    }
    if (_phase == 1) {
      final tab = _clickable(screen, 'timer');
      if (tab == null) {
        return 'scroll down';
      }
      _phase = 2;
      return 'tap ${tab.text.split('\n').first.trim()}';
    }
    if (_phase == 2) {
      final digit = screen.nodes.cast<ScreenNode?>().firstWhere(
        (node) => node!.clickable && RegExp(r'^1(\s|$)').hasMatch(node.text.trim()),
        orElse: () => null,
      );
      if (digit == null) {
        return 'scroll down';
      }
      _phase = 3;
      return 'tap ${digit.text.split('\n').first.trim()}';
    }
    return 'done';
  }
}

class _ChromeModel implements ScreenModel {
  var _opened = false;
  var _focused = false;
  var _dismisses = 0;

  @override
  Future<String> next({
    required String goal,
    required ScreenSnapshot screen,
    required List<String> transcript,
  }) async {
    final dialog = _systemDialog(screen);
    if (dialog != null) {
      return dialog;
    }
    final onChrome = screen.packageName.contains('chrome');
    if (!_opened || !onChrome) {
      _opened = true;
      return 'open Chrome';
    }
    if (screen.nodes.any((node) => node.text.toLowerCase().contains('example.com'))) {
      return 'done';
    }
    if (_dismisses < 6) {
      final prompt = _clickableAny(screen, const [
        'use without an account',
        'no thanks',
        'not now',
        'got it',
        'ok',
        'accept & continue',
        'continue',
        'skip',
        "don't sign in",
        'stay signed out',
      ]);
      if (prompt != null) {
        _dismisses += 1;
        return 'tap ${prompt.text.split('\n').first.trim()}';
      }
    }
    final field = screen.nodes.cast<ScreenNode?>().firstWhere(
      (node) => node!.editable,
      orElse: () => null,
    );
    if (field != null && _focused) {
      return 'type https://example.com';
    }
    _focused = false;
    final search = _clickableAny(screen, const [
      'search or type',
      'address and search',
      'address',
      'search',
    ]);
    if (search != null) {
      _focused = true;
      return 'tap ${search.text.split('\n').first.trim()}';
    }
    final loaded = screen.nodes.cast<ScreenNode?>().firstWhere(
      (node) => RegExp(r'https?://|www\.|\.com\b', caseSensitive: false).hasMatch(node!.text),
      orElse: () => null,
    );
    if (loaded != null) {
      _focused = true;
      return 'tap ${loaded.text.split('\n').first.trim()}';
    }
    return 'scroll down';
  }
}

/// The emulator launcher can show an "isn't responding" dialog over the app.
String? _systemDialog(ScreenSnapshot screen) {
  final blob = screen.nodes.map((node) => node.text).join('\n').toLowerCase();
  if (!blob.contains('responding') && !blob.contains("isn't responding")) {
    return null;
  }
  final wait = _clickable(screen, 'wait');
  final target = wait ?? _clickable(screen, 'close app');
  if (target == null) {
    return null;
  }
  return 'tap ${target.text.split('\n').first.trim()}';
}

ScreenNode? _clickable(ScreenSnapshot screen, String needle) {
  return _clickableAny(screen, [needle]);
}

ScreenNode? _clickableAny(ScreenSnapshot screen, List<String> needles) {
  ScreenNode? labeled;
  for (final node in screen.nodes) {
    final text = node.text.toLowerCase();
    for (final needle in needles) {
      if (!text.contains(needle)) {
        continue;
      }
      if (node.clickable) {
        return node;
      }
      labeled ??= node;
    }
  }
  return labeled;
}
