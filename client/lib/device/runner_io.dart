import 'dart:io';

import 'control.dart';

CommandRunner systemCommandRunner() => IoCommandRunner();

class IoCommandRunner implements CommandRunner {
  @override
  Future<int> run(String executable, List<String> arguments) async {
    final result = await Process.run(executable, arguments);
    return result.exitCode;
  }
}
