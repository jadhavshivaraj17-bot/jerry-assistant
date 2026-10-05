import 'dart:convert';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import 'live.dart';
import 'router.dart';

class ProviderVault {
  const ProviderVault({this.providers = const [], this.search = const [], this.videoOrder = const ['runway', 'veo', 'sora']});

  final List<ProviderConfig> providers;
  final List<SearchConfig> search;
  final List<String> videoOrder;

  Map<String, dynamic> toJson() {
    return {
      'providers': [
        for (final row in providers) {'id': row.id, 'base_url': row.baseUrl, 'model': row.model, 'api_key': row.apiKey, 'enabled': row.enabled},
      ],
      'search': [
        for (final row in search) {'id': row.id, 'api_key': row.apiKey, 'cx': row.cx, 'enabled': row.enabled},
      ],
      'video_order': videoOrder,
    };
  }

  factory ProviderVault.fromJson(Map<String, dynamic> json) {
    final providers = <ProviderConfig>[];
    final rawProviders = json['providers'];
    if (rawProviders is List) {
      for (final row in rawProviders) {
        if (row is! Map) {
          continue;
        }
        providers.add(
          ProviderConfig(
            id: row['id']?.toString() ?? '',
            baseUrl: row['base_url']?.toString() ?? '',
            model: row['model']?.toString() ?? '',
            apiKey: row['api_key']?.toString() ?? '',
            enabled: row['enabled'] == true,
          ),
        );
      }
    }
    final search = <SearchConfig>[];
    final rawSearch = json['search'];
    if (rawSearch is List) {
      for (final row in rawSearch) {
        if (row is! Map) {
          continue;
        }
        search.add(
          SearchConfig(
            id: row['id']?.toString() ?? '',
            apiKey: row['api_key']?.toString() ?? '',
            cx: row['cx']?.toString() ?? '',
            enabled: row['enabled'] == true,
          ),
        );
      }
    }
    final order = <String>[];
    final rawOrder = json['video_order'];
    if (rawOrder is List) {
      for (final item in rawOrder) {
        final id = item.toString();
        if (videoPreference.contains(id) && !order.contains(id)) {
          order.add(id);
        }
      }
    }
    for (final id in videoPreference) {
      if (!order.contains(id)) {
        order.add(id);
      }
    }
    return ProviderVault(providers: providers, search: search, videoOrder: order);
  }
}

abstract class ProviderVaultStore {
  Future<ProviderVault?> read();

  Future<void> write(ProviderVault vault);
}

class MemoryProviderVault implements ProviderVaultStore {
  ProviderVault? vault;

  @override
  Future<ProviderVault?> read() async => vault;

  @override
  Future<void> write(ProviderVault value) async {
    vault = value;
  }
}

class SecureProviderVault implements ProviderVaultStore {
  SecureProviderVault({FlutterSecureStorage? storage}) : _storage = storage ?? const FlutterSecureStorage();

  static const key = 'jerry.provider-vault';
  final FlutterSecureStorage _storage;

  @override
  Future<ProviderVault?> read() async {
    final raw = await _storage.read(key: key);
    if (raw == null || raw.isEmpty) {
      return null;
    }
    final decoded = jsonDecode(raw);
    if (decoded is! Map) {
      return null;
    }
    return ProviderVault.fromJson(Map<String, dynamic>.from(decoded));
  }

  @override
  Future<void> write(ProviderVault vault) {
    return _storage.write(key: key, value: jsonEncode(vault.toJson()));
  }
}
