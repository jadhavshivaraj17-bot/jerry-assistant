import 'control.dart';

/// Web and other builds without a process table. A failed exit keeps the laptop from claiming success.
CommandRunner systemCommandRunner() => const _UnavailableRunner();

class _UnavailableRunner implements CommandRunner {
  const _UnavailableRunner();

  @override
  Future<int> run(String executable, List<String> arguments) async => 1;
}
