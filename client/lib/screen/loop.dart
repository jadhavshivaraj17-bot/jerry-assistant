import 'driver.dart';
import 'protocol.dart';

/// One line at a time, the way a model would answer "what next?".
///
/// [ScriptedScreenModel] is the deterministic stand-in used in tests. A hosted
/// model can implement the same method later. The loop still plans each line
/// with [planScreenControl], so a model cannot skip a confirmation or a
/// financial refusal.
abstract class ScreenModel {
  Future<String> next({
    required String goal,
    required ScreenSnapshot screen,
    required List<String> transcript,
  });
}

class ScriptedScreenModel implements ScreenModel {
  ScriptedScreenModel(this.lines);

  final List<String> lines;
  var _index = 0;

  @override
  Future<String> next({
    required String goal,
    required ScreenSnapshot screen,
    required List<String> transcript,
  }) async {
    if (_index >= lines.length) {
      return 'done';
    }
    return lines[_index++];
  }
}

class ScreenLoopResult {
  const ScreenLoopResult({
    required this.status,
    required this.speech,
    required this.transcript,
    required this.performed,
  });

  /// done, confirm, refused, stopped, or blocked.
  final String status;
  final String speech;
  final List<String> transcript;

  /// Kinds that were actually sent to the device. Pending confirms are absent.
  final List<String> performed;
}

/// Captures, asks the model, plans, then acts. It captures again before the
/// next step so a tap is planned against the screen that is showing now.
class LiveScreenLoop {
  Future<ScreenLoopResult> run({
    required String goal,
    required ScreenDriver driver,
    required ScreenModel model,
    bool guide = false,
    int maxSteps = 8,
    Duration settle = const Duration(milliseconds: 900),
    bool Function()? shouldStop,
  }) async {
    final transcript = <String>[];
    final performed = <String>[];
    await driver.setIndicator(guide ? 'Jerry is guiding' : 'Jerry is watching');
    for (var step = 0; step < maxSteps; step++) {
      if (shouldStop?.call() == true) {
        await driver.stop();
        return ScreenLoopResult(
          status: 'stopped',
          speech: "Stopped. I'm not watching the screen.",
          transcript: transcript,
          performed: performed,
        );
      }
      final screen = await driver.capture();
      final line = (await model.next(
        goal: goal,
        screen: screen,
        transcript: transcript,
      )).trim();
      if (line.isEmpty || line.toLowerCase() == 'done') {
        return ScreenLoopResult(
          status: 'done',
          speech: transcript.isEmpty ? 'Done.' : transcript.last,
          transcript: transcript,
          performed: performed,
        );
      }
      final plan = planScreenControl(
        request: line,
        screen: screen,
        enabled: true,
        guide: guide,
      );
      final seen = _seen(screen);
      transcript.add(plan.speech);
      if (plan.refused) {
        await driver.stop();
        return ScreenLoopResult(
          status: 'refused',
          speech: '${plan.speech} $seen',
          transcript: transcript,
          performed: performed,
        );
      }
      if (plan.needsConfirmation) {
        await driver.setIndicator('Jerry is watching');
        return ScreenLoopResult(
          status: 'confirm',
          speech: '${plan.speech} $seen',
          transcript: transcript,
          performed: performed,
        );
      }
      if (plan.stop) {
        for (final action in plan.steps) {
          await driver.perform(action);
          performed.add(action.kind);
        }
        return ScreenLoopResult(
          status: 'stopped',
          speech: plan.speech,
          transcript: transcript,
          performed: performed,
        );
      }
      if (plan.steps.isEmpty) {
        return ScreenLoopResult(
          status: 'blocked',
          speech: '${plan.speech} $seen',
          transcript: transcript,
          performed: performed,
        );
      }
      for (final action in plan.steps) {
        var ok = await driver.perform(action);
        if (!ok && action.kind == 'type') {
          for (var attempt = 0; attempt < 3 && !ok; attempt++) {
            await Future.delayed(Duration(milliseconds: 400 * (attempt + 1)));
            ok = await driver.perform(action);
          }
          if (!ok) {
            await Future.delayed(settle);
            continue;
          }
        }
        if (!ok && action.kind != 'highlight') {
          return ScreenLoopResult(
            status: 'blocked',
            speech: 'Could not ${action.kind}. ${plan.speech} $seen',
            transcript: transcript,
            performed: performed,
          );
        }
        performed.add(action.kind);
      }
      await Future.delayed(settle);
    }
    final screen = await driver.capture();
    return ScreenLoopResult(
      status: 'blocked',
      speech: 'Stopped after $maxSteps steps. ${_seen(screen)}',
      transcript: transcript,
      performed: performed,
    );
  }
}

String _seen(ScreenSnapshot screen) {
  final lines = [
    for (final node in screen.nodes)
      if (node.text.trim().isNotEmpty) node.text.trim(),
  ].take(8);
  return 'package=${screen.packageName} nodes=${lines.join(' | ')}';
}
