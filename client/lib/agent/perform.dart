import '../present/desk.dart';
import 'planner.dart';

/// After the owner confirms, the Windows command actually runs.
Future<List<String>> performVoiceCommand(
  AgentPlan plan, {
  required bool confirmed,
  DeskLaunch? launch,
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
    final opened = await dispatchConfirmed(
      OpenPlan(path: step.args['path'] ?? command, kind: step.tool, command: command, speech: step.narration, keys: step.args['keys'] ?? ''),
      confirmed: true,
      launch: launch,
    );
    if (opened) {
      ran.add(command);
    }
  }
  return ran;
}
