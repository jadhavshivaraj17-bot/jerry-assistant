import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:flutter/widgets.dart';

import 'protocol.dart';

/// What a phone or, later, a Windows laptop must do. Snapshots carry no image.
abstract class ScreenDriver {
  Future<bool> isPermitted();

  Future<void> openPermissionSettings();

  Future<void> setEnabled(bool enabled);

  Future<ScreenSnapshot> capture();

  /// A PNG for one vision call, or null. The caller must not store it.
  Future<List<int>?> captureFrame();

  Future<bool> perform(ScreenStep step);

  Future<void> setIndicator(String? label);

  Future<void> stop();
}

class AndroidScreenDriver implements ScreenDriver {
  AndroidScreenDriver({MethodChannel? channel})
    : _channel = channel ?? const MethodChannel('jerry/device');

  final MethodChannel _channel;

  bool get _onAndroid {
    if (kIsWeb || defaultTargetPlatform != TargetPlatform.android) {
      return false;
    }
    return !WidgetsBinding.instance.runtimeType.toString().contains('Test');
  }

  Future<T?> _call<T>(String method, [Map<String, dynamic>? args]) async {
    if (!_onAndroid) {
      return null;
    }
    try {
      return await _channel.invokeMethod<T>(method, args);
    } catch (_) {
      return null;
    }
  }

  @override
  Future<bool> isPermitted() async =>
      await _call<bool>('screenPermitted') ?? false;

  @override
  Future<void> openPermissionSettings() async {
    await _call<bool>('openScreenSettings');
  }

  @override
  Future<void> setEnabled(bool enabled) async {
    await _call<bool>('setScreenEnabled', {'enabled': enabled});
  }

  @override
  Future<ScreenSnapshot> capture() async {
    final raw = await _call<Map>('screenCapture');
    if (raw == null) {
      return const ScreenSnapshot(packageName: '', appLabel: '');
    }
    return ScreenSnapshot.fromJson(Map<String, dynamic>.from(raw));
  }

  @override
  Future<List<int>?> captureFrame() async {
    final raw = await _call<Uint8List>('screenFrame');
    if (raw == null || raw.isEmpty) {
      return null;
    }
    return raw;
  }

  @override
  Future<bool> perform(ScreenStep step) async {
    return await _call<bool>('screenPerform', step.toJson()) ?? false;
  }

  @override
  Future<void> setIndicator(String? label) async {
    await _call<bool>('screenIndicator', {'label': label ?? ''});
  }

  @override
  Future<void> stop() async {
    await _call<bool>('screenStop');
  }
}
