import '../session/token_store.dart';
import 'engines.dart';

/// Opt-in background wake. The store stays off until a confirmed enable.
class AlwaysListeningController {
  AlwaysListeningController({required this.store, required this.wake});

  final SpeechSettingsStore store;
  final BackgroundWake wake;

  Future<bool> read() => store.readAlwaysListening();

  Future<bool> set(bool enabled, {required bool confirmed, required bool wakeEnabled}) async {
    if (!enabled) {
      await wake.stop();
      await store.writeAlwaysListening(false);
      return false;
    }
    if (!confirmed || !wakeEnabled || !wake.supported) {
      return await store.readAlwaysListening();
    }
    await wake.start();
    await store.writeAlwaysListening(true);
    return true;
  }
}
