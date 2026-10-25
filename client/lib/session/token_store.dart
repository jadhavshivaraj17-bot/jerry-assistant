import 'dart:convert';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import '../api/jerry_api.dart';
import '../product.dart';

/// Where the signed-in device token lives. Production uses the platform keystore.
abstract class TokenStore {
  Future<AccountSession?> read();

  Future<void> write(AccountSession session);

  Future<void> clear();
}

class MemoryTokenStore implements TokenStore {
  AccountSession? session;

  @override
  Future<AccountSession?> read() async => session;

  @override
  Future<void> write(AccountSession value) async {
    session = value;
  }

  @override
  Future<void> clear() async {
    session = null;
  }
}

class SecureTokenStore implements TokenStore {
  SecureTokenStore({FlutterSecureStorage? storage}) : _storage = storage ?? const FlutterSecureStorage();

  static const key = 'jerry.device-session';
  final FlutterSecureStorage _storage;

  @override
  Future<AccountSession?> read() async {
    final raw = await _storage.read(key: key);
    if (raw == null || raw.isEmpty) {
      return null;
    }
    final decoded = jsonDecode(raw);
    if (decoded is! Map) {
      return null;
    }
    return AccountSession.fromJson(Map<String, dynamic>.from(decoded), email: '');
  }

  @override
  Future<void> write(AccountSession session) {
    return _storage.write(key: key, value: jsonEncode(session.toJson()));
  }

  @override
  Future<void> clear() => _storage.delete(key: key);
}

class RelayChoice {
  const RelayChoice({required this.mode, required this.url});

  final String mode;
  final String url;
}

/// The explicit hosted or self-hosted choice. It is never filled in silently.
abstract class RelayChoiceStore {
  Future<RelayChoice?> read();

  Future<void> write(RelayChoice choice);
}

class MemoryRelayStore implements RelayChoiceStore {
  RelayChoice? choice;

  @override
  Future<RelayChoice?> read() async => choice;

  @override
  Future<void> write(RelayChoice value) async {
    choice = value;
  }
}

class SecureRelayStore implements RelayChoiceStore {
  SecureRelayStore({FlutterSecureStorage? storage}) : _storage = storage ?? const FlutterSecureStorage();

  static const key = 'jerry.relay-choice';
  final FlutterSecureStorage _storage;

  @override
  Future<RelayChoice?> read() async {
    final raw = await _storage.read(key: key);
    if (raw == null || raw.isEmpty) {
      return null;
    }
    final decoded = jsonDecode(raw);
    if (decoded is! Map) {
      return null;
    }
    final mode = decoded['mode'];
    final url = decoded['url'];
    if (mode is! String || url is! String || (mode != 'hosted' && mode != 'self_hosted')) {
      return null;
    }
    return RelayChoice(mode: mode, url: url);
  }

  @override
  Future<void> write(RelayChoice choice) {
    return _storage.write(key: key, value: jsonEncode({'mode': choice.mode, 'url': choice.url}));
  }
}

class ModelChoice {
  const ModelChoice({
    required this.choice,
    this.baseUrl = '',
    this.model = '',
    this.apiKey = '',
    this.route = '',
  });

  final String choice;
  final String baseUrl;
  final String model;
  final String apiKey;

  /// `device` calls the model from this device. `relay` sends the key with the chat.
  /// Empty until the person picks one.
  final String route;

  bool get connected => choice == 'connected' && baseUrl.trim().isNotEmpty && model.trim().isNotEmpty && apiKey.isNotEmpty;

  bool get onDevice => route == 'device';

  /// Only the relay path may put the key in a request to the JERRY service.
  Map<String, String>? get relayBody {
    if (!connected || route != 'relay') {
      return null;
    }
    return {'base_url': baseUrl.trim(), 'model': model.trim(), 'api_key': apiKey};
  }
}

/// The language-model choice and the API key. Production uses the platform keystore.
abstract class ModelStore {
  Future<ModelChoice?> read();

  Future<void> write(ModelChoice choice);

  Future<void> clear();
}

class MemoryModelStore implements ModelStore {
  ModelChoice? choice;

  @override
  Future<ModelChoice?> read() async => choice;

  @override
  Future<void> write(ModelChoice value) async {
    choice = value;
  }

  @override
  Future<void> clear() async {
    choice = null;
  }
}

class SecureModelStore implements ModelStore {
  SecureModelStore({FlutterSecureStorage? storage}) : _storage = storage ?? const FlutterSecureStorage();

  static const key = 'jerry.model-choice';
  final FlutterSecureStorage _storage;

  @override
  Future<ModelChoice?> read() async {
    final raw = await _storage.read(key: key);
    if (raw == null || raw.isEmpty) {
      return null;
    }
    final decoded = jsonDecode(raw);
    if (decoded is! Map) {
      return null;
    }
    final choice = decoded['choice'];
    if (choice != 'connected' && choice != 'skipped') {
      return null;
    }
    final route = decoded['route'];
    return ModelChoice(
      choice: choice as String,
      baseUrl: (decoded['base_url'] as String?) ?? '',
      model: (decoded['model'] as String?) ?? '',
      apiKey: (decoded['api_key'] as String?) ?? '',
      route: route == 'device' || route == 'relay' ? route as String : '',
    );
  }

  @override
  Future<void> write(ModelChoice choice) {
    return _storage.write(
      key: key,
      value: jsonEncode({
        'choice': choice.choice,
        'base_url': choice.baseUrl,
        'model': choice.model,
        'api_key': choice.apiKey,
        'route': choice.route,
      }),
    );
  }

  @override
  Future<void> clear() => _storage.delete(key: key);
}

/// Wake-phrase listening. Off until the person turns it on.
abstract class SpeechSettingsStore {
  Future<bool> readWake();

  Future<void> writeWake(bool enabled);

  Future<bool> readAlwaysListening();

  Future<void> writeAlwaysListening(bool enabled);

  Future<bool> readTray();

  Future<void> writeTray(bool enabled);

  Future<bool> readLaunchAtLogin();

  Future<void> writeLaunchAtLogin(bool enabled);

  Future<String> readVoiceId();

  Future<void> writeVoiceId(String id);

  Future<String> readWakePhrase();

  Future<void> writeWakePhrase(String phrase);

  Future<String> readAssistantName();

  Future<void> writeAssistantName(String name);

  Future<String> readTtsEngine();

  Future<void> writeTtsEngine(String engine);

  Future<String> readCloudVoice();

  Future<void> writeCloudVoice(String id);

  Future<String> readWakeGreeting();

  Future<void> writeWakeGreeting(String greeting);
}

class MemorySpeechSettings implements SpeechSettingsStore {
  var wake = false;
  var alwaysListening = false;
  var tray = false;
  var launchAtLogin = false;
  var voiceId = '';
  var wakePhrase = '';
  var assistantName = '';
  var ttsEngine = 'device';
  var cloudVoice = '';
  var wakeGreeting = '';

  @override
  Future<bool> readWake() async => wake;

  @override
  Future<void> writeWake(bool enabled) async {
    wake = enabled;
  }

  @override
  Future<bool> readAlwaysListening() async => alwaysListening;

  @override
  Future<void> writeAlwaysListening(bool enabled) async {
    alwaysListening = enabled;
  }

  @override
  Future<bool> readTray() async => tray;

  @override
  Future<void> writeTray(bool enabled) async {
    tray = enabled;
  }

  @override
  Future<bool> readLaunchAtLogin() async => launchAtLogin;

  @override
  Future<void> writeLaunchAtLogin(bool enabled) async {
    launchAtLogin = enabled;
  }

  @override
  Future<String> readVoiceId() async => voiceId;

  @override
  Future<void> writeVoiceId(String id) async {
    voiceId = id;
  }

  @override
  Future<String> readWakePhrase() async => wakePhrase;

  @override
  Future<void> writeWakePhrase(String phrase) async {
    wakePhrase = phrase;
  }

  @override
  Future<String> readAssistantName() async => assistantName;

  @override
  Future<void> writeAssistantName(String name) async {
    assistantName = name;
  }

  @override
  Future<String> readTtsEngine() async => ttsEngine;

  @override
  Future<void> writeTtsEngine(String engine) async {
    ttsEngine = engine;
  }

  @override
  Future<String> readCloudVoice() async => cloudVoice;

  @override
  Future<void> writeCloudVoice(String id) async {
    cloudVoice = id;
  }

  @override
  Future<String> readWakeGreeting() async => wakeGreeting;

  @override
  Future<void> writeWakeGreeting(String greeting) async {
    wakeGreeting = greeting;
  }
}

class SecureSpeechSettings implements SpeechSettingsStore {
  SecureSpeechSettings({FlutterSecureStorage? storage}) : _storage = storage ?? const FlutterSecureStorage();

  static const key = 'jerry.wake-enabled';
  static const alwaysKey = 'jerry.always-listening';
  static const trayKey = 'jerry.tray';
  static const launchKey = 'jerry.launch-at-login';
  static const voiceKey = 'jerry.voice-id';
  static const phraseKey = 'jerry.wake-phrase';
  static const nameKey = 'jerry.assistant-name';
  static const engineKey = 'jerry.tts-engine';
  static const cloudKey = 'jerry.cloud-voice';
  static const greetingKey = 'jerry.wake-greeting';
  final FlutterSecureStorage _storage;

  @override
  Future<bool> readWake() async => await _storage.read(key: key) == 'on';

  @override
  Future<void> writeWake(bool enabled) {
    return _storage.write(key: key, value: enabled ? 'on' : 'off');
  }

  @override
  Future<bool> readAlwaysListening() async => await _storage.read(key: alwaysKey) == 'on';

  @override
  Future<void> writeAlwaysListening(bool enabled) {
    return _storage.write(key: alwaysKey, value: enabled ? 'on' : 'off');
  }

  @override
  Future<bool> readTray() async => await _storage.read(key: trayKey) == 'on';

  @override
  Future<void> writeTray(bool enabled) {
    return _storage.write(key: trayKey, value: enabled ? 'on' : 'off');
  }

  @override
  Future<bool> readLaunchAtLogin() async => await _storage.read(key: launchKey) == 'on';

  @override
  Future<void> writeLaunchAtLogin(bool enabled) {
    return _storage.write(key: launchKey, value: enabled ? 'on' : 'off');
  }

  @override
  Future<String> readVoiceId() async => await _storage.read(key: voiceKey) ?? '';

  @override
  Future<void> writeVoiceId(String id) {
    return _storage.write(key: voiceKey, value: id);
  }

  @override
  Future<String> readWakePhrase() async => await _storage.read(key: phraseKey) ?? '';

  @override
  Future<void> writeWakePhrase(String phrase) {
    return _storage.write(key: phraseKey, value: phrase);
  }

  @override
  Future<String> readAssistantName() async => await _storage.read(key: nameKey) ?? '';

  @override
  Future<void> writeAssistantName(String name) {
    return _storage.write(key: nameKey, value: name);
  }

  @override
  Future<String> readTtsEngine() async => await _storage.read(key: engineKey) ?? 'device';

  @override
  Future<void> writeTtsEngine(String engine) {
    return _storage.write(key: engineKey, value: engine);
  }

  @override
  Future<String> readCloudVoice() async => await _storage.read(key: cloudKey) ?? '';

  @override
  Future<void> writeCloudVoice(String id) {
    return _storage.write(key: cloudKey, value: id);
  }

  @override
  Future<String> readWakeGreeting() async => await _storage.read(key: greetingKey) ?? '';

  @override
  Future<void> writeWakeGreeting(String greeting) {
    return _storage.write(key: greetingKey, value: greeting);
  }
}

RelayChoice choiceFor(String mode) {
  if (mode == 'hosted') {
    return const RelayChoice(mode: 'hosted', url: hostedRelayUrl);
  }
  return const RelayChoice(mode: 'self_hosted', url: selfHostedRelayUrl);
}
