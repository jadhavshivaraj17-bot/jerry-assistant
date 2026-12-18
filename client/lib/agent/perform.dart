import '../present/desk.dart';
import 'planner.dart';

/// After the owner confirms, the Windows command actually runs.
Future<List<String>> performVoiceCommand(
  AgentPlan plan, {
  required bool confirmed,
  DeskLaunch? launch,
  Future<bool> Function(String keys)? sendKeys,
}) async {
  if (!confirmed || plan.refused || plan.stopped) {
    return const [];
  }
  final ran = <String>[];
  for (final step in [...plan.steps, ...plan.pending]) {
    final command = step.args['command'] ?? '';
    if (command.isEmpty || (step.tool != 'display' && step.tool != 'files')) {
      continue;
    }
    final keys = step.args['keys'] ?? '';
    final opened = await dispatchConfirmed(
      OpenPlan(path: step.args['path'] ?? command, kind: step.tool, command: command, speech: step.narration, keys: keys),
      confirmed: true,
      launch: launch,
    );
    if (opened) {
      ran.add(command);
      if (keys.isNotEmpty && sendKeys != null && await sendKeys(keys)) {
        ran.add(keys);
      }
    }
  }
  return ran;
}
