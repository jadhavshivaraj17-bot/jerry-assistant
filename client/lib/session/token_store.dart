import 'dart:convert';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import '../api/jerry_api.dart';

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
