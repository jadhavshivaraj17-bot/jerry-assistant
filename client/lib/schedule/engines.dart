import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:flutter/widgets.dart';

import '../messages/engines.dart';

/// A reminder the device should surface with a local notification.
class ScheduleNotice {
  const ScheduleNotice({required this.id, required this.title, required this.body, required this.dueAt});

  final String id;
  final String title;
  final String body;
  final DateTime dueAt;
}

abstract class LocalNotifier {
  Future<void> schedule(ScheduleNotice notice);

  Future<void> cancel(String id);
}

class ScriptedNotifier implements LocalNotifier {
  final List<ScheduleNotice> scheduled = [];
  final List<String> cancelled = [];

  @override
  Future<void> schedule(ScheduleNotice notice) async {
    scheduled.add(notice);
  }

  @override
  Future<void> cancel(String id) async {
    cancelled.add(id);
  }
}

abstract class AlarmScheduler {
  Future<void> setAlarm({required String title, required DateTime dueAt});
}

class ScriptedAlarm implements AlarmScheduler {
  final List<({String title, DateTime dueAt})> alarms = [];

  @override
  Future<void> setAlarm({required String title, required DateTime dueAt}) async {
    alarms.add((title: title, dueAt: dueAt));
  }
}

enum CalendarAccess { unknown, granted, denied }

class DeviceEvent {
  const DeviceEvent({required this.title, required this.startsAt});

  final String title;
  final DateTime startsAt;
}

/// The operating-system calendar. Nothing is read until permission is granted.
abstract class DeviceCalendar {
  CalendarAccess get access;

  Future<CalendarAccess> requestPermission();

  Future<List<DeviceEvent>> upcoming();

  Future<void> add({required String title, required DateTime startsAt});
}

class ScriptedCalendar implements DeviceCalendar {
  ScriptedCalendar({this.grant = CalendarAccess.granted});

  CalendarAccess grant;
  @override
  CalendarAccess access = CalendarAccess.unknown;
  final List<DeviceEvent> events = [];
  var asks = 0;

  @override
  Future<CalendarAccess> requestPermission() async {
    asks += 1;
    access = grant;
    return access;
  }

  @override
  Future<List<DeviceEvent>> upcoming() async {
    if (access != CalendarAccess.granted) {
      return const [];
    }
    return List<DeviceEvent>.from(events);
  }

  @override
  Future<void> add({required String title, required DateTime startsAt}) async {
    if (access != CalendarAccess.granted) {
      return;
    }
    events.add(DeviceEvent(title: title, startsAt: startsAt));
  }
}

/// Android foreground listening. Off until the person opts in.
abstract class BackgroundWake {
  bool get supported;

  bool get running;

  Future<void> start();

  Future<void> stop();
}

class ScriptedBackgroundWake implements BackgroundWake {
  ScriptedBackgroundWake({this.supported = true});

  @override
  final bool supported;
  @override
  var running = false;
  var starts = 0;
  var stops = 0;

  @override
  Future<void> start() async {
    starts += 1;
    running = supported;
  }

  @override
  Future<void> stop() async {
    stops += 1;
    running = false;
  }
}

class WakePresence {
  var alwaysListening = false;
  var trayMode = false;

  bool call() {
    if (alwaysListening || trayMode) {
      return true;
    }
    final state = WidgetsBinding.instance.lifecycleState;
    return state == null || state == AppLifecycleState.resumed;
  }
}

/// Offset such as +05:30. The service treats this as the person's timezone.
String deviceTimezoneOffset([DateTime? clock]) {
  final offset = (clock ?? DateTime.now()).timeZoneOffset;
  final sign = offset.isNegative ? '-' : '+';
  final minutes = offset.inMinutes.abs();
  final hours = (minutes ~/ 60).toString().padLeft(2, '0');
  final rest = (minutes % 60).toString().padLeft(2, '0');
  return '$sign$hours:$rest';
}

DateTime? scheduleInstant(Object? raw) {
  if (raw is! String || raw.isEmpty) {
    return null;
  }
  final parsed = DateTime.tryParse(raw);
  if (parsed == null) {
    return null;
  }
  return parsed.isUtc ? parsed.toLocal() : parsed;
}

Future<void> applyScheduleTools(
  List<Map<String, dynamic>> tools, {
  LocalNotifier? notifier,
  AlarmScheduler? alarms,
  DeviceCalendar? calendar,
}) async {
  for (final tool in tools) {
    final status = tool['status'];
    final id = tool['id']?.toString() ?? '';
    final title = tool['title']?.toString() ?? '';
    final due = scheduleInstant(tool['due_at'] ?? tool['starts_at']);
    if (status == 'saved' && notifier != null && id.isNotEmpty && due != null && title.isNotEmpty) {
      await notifier.schedule(ScheduleNotice(id: id, title: title, body: title, dueAt: due));
      if (tool['kind'] == 'alarm' && alarms != null) {
        await alarms.setAlarm(title: title, dueAt: due);
      }
    }
    if (status == 'needs_device' && calendar != null && calendar.access == CalendarAccess.granted && title.isNotEmpty && due != null) {
      await calendar.add(title: title, startsAt: due);
    }
  }
}

class PlatformBackgroundWake implements BackgroundWake {
  static const _channel = MethodChannel('jerry/device');

  @override
  bool get supported => !kIsWeb && defaultTargetPlatform == TargetPlatform.android;

  @override
  var running = false;

  bool get _testBinding => WidgetsBinding.instance.runtimeType.toString().contains('Test');

  @override
  Future<void> start() async {
    if (!supported || _testBinding) {
      return;
    }
    try {
      final allowed = await _channel.invokeMethod<bool>('requestWakePermissions') ?? false;
      if (!allowed) {
        running = false;
        return;
      }
      await _channel.invokeMethod<void>('startWakeService');
      await _channel.invokeMethod<void>('setWakeBoot', {'enabled': true});
      running = true;
    } catch (_) {
      running = false;
    }
  }

  @override
  Future<void> stop() async {
    if (!supported) {
      running = false;
      return;
    }
    await _channel.invokeMethod<void>('setWakeBoot', {'enabled': false});
    await _channel.invokeMethod<void>('stopWakeService');
    running = false;
  }
}

/// Tells the Android service which phrase to hear, and who owns the microphone.
class WakeNative {
  static const channel = MethodChannel('jerry/device');

  static bool get _onAndroid {
    if (kIsWeb || defaultTargetPlatform != TargetPlatform.android) {
      return false;
    }
    return !WidgetsBinding.instance.runtimeType.toString().contains('Test');
  }

  static Future<void> publish({
    required String phrase,
    required String voiceId,
    required bool flutterOwnsMic,
    String greeting = '',
  }) async {
    if (!_onAndroid) {
      return;
    }
    try {
      await channel.invokeMethod<void>('setWakePhrase', {
        'phrase': phrase,
        'voiceId': voiceId,
        'greeting': greeting,
      });
      await channel.invokeMethod<void>('setFlutterListening', {'enabled': flutterOwnsMic});
    } catch (_) {
      // Tests and desktop builds have no Android channel.
    }
  }

  static Future<bool> requestPermissions() async {
    if (!_onAndroid) {
      return true;
    }
    try {
      return await channel.invokeMethod<bool>('requestWakePermissions') ?? false;
    } catch (_) {
      return false;
    }
  }

  static Future<bool> consumeWakeLaunch() async {
    if (!_onAndroid) {
      return false;
    }
    try {
      return await channel.invokeMethod<bool>('consumeWakeLaunch') ?? false;
    } catch (_) {
      return false;
    }
  }

  static Future<void> openExternal(String url) async {
    if (!_onAndroid || url.isEmpty) {
      return;
    }
    try {
      await channel.invokeMethod<void>('openExternal', {'url': url});
    } catch (_) {}
  }

  static Future<void> composeSms(String number, String body) async {
    if (!_onAndroid) {
      return;
    }
    try {
      await channel.invokeMethod<void>('composeSms', {'recipient': number, 'body': body});
    } catch (_) {}
  }

  static Future<void> dial(String number) async {
    if (!_onAndroid) {
      return;
    }
    try {
      await channel.invokeMethod<void>('dial', {'number': number});
    } catch (_) {}
  }

  static Future<String> takePending() async {
    if (!_onAndroid) {
      return '';
    }
    try {
      return await channel.invokeMethod<String>('takePendingWake') ?? '';
    } catch (_) {
      return '';
    }
  }

  static Future<bool> isLocked() async {
    if (!_onAndroid) {
      return false;
    }
    try {
      return await channel.invokeMethod<bool>('isDeviceLocked') ?? false;
    } catch (_) {
      return false;
    }
  }

  static Future<void> requestUnlock() async {
    if (!_onAndroid) {
      return;
    }
    try {
      await channel.invokeMethod<void>('requestUnlock');
    } catch (_) {}
  }
}

class PlatformAlarmScheduler implements AlarmScheduler {
  PlatformAlarmScheduler(this.notifications);

  final LocalNotifier notifications;
  static const _channel = MethodChannel('jerry/device');

  @override
  Future<void> setAlarm({required String title, required DateTime dueAt}) async {
    if (!kIsWeb && defaultTargetPlatform == TargetPlatform.android) {
      try {
        await _channel.invokeMethod<void>('setAlarm', {
          'title': title,
          'hour': dueAt.hour,
          'minute': dueAt.minute,
        });
        return;
      } catch (_) {
        // A desktop-style notification is the fallback when the clock app is missing.
      }
    }
    await notifications.schedule(
      ScheduleNotice(id: 'alarm-${dueAt.millisecondsSinceEpoch}', title: title, body: 'Alarm', dueAt: dueAt),
    );
  }
}

class PlatformDeviceCalendar implements DeviceCalendar {
  static const _channel = MethodChannel('jerry/device');

  @override
  CalendarAccess access = CalendarAccess.unknown;

  @override
  Future<CalendarAccess> requestPermission() async {
    if (!deviceCalendarSupported(web: kIsWeb, platform: defaultTargetPlatform)) {
      access = CalendarAccess.denied;
      return access;
    }
    try {
      final granted = await _channel.invokeMethod<bool>('requestCalendar') ?? false;
      access = granted ? CalendarAccess.granted : CalendarAccess.denied;
    } catch (_) {
      access = CalendarAccess.denied;
    }
    return access;
  }

  @override
  Future<List<DeviceEvent>> upcoming() async {
    if (access != CalendarAccess.granted) {
      return const [];
    }
    try {
      final raw = await _channel.invokeMethod<List<dynamic>>('listCalendar');
      if (raw == null) {
        return const [];
      }
      return [
        for (final item in raw)
          if (item is Map)
            DeviceEvent(
              title: item['title']?.toString() ?? '',
              startsAt: DateTime.fromMillisecondsSinceEpoch(int.tryParse(item['startMillis']?.toString() ?? '') ?? 0),
            ),
      ];
    } catch (_) {
      return const [];
    }
  }

  @override
  Future<void> add({required String title, required DateTime startsAt}) async {
    if (access != CalendarAccess.granted) {
      return;
    }
    if (!deviceCalendarSupported(web: kIsWeb, platform: defaultTargetPlatform)) {
      return;
    }
    await _channel.invokeMethod<void>('addCalendar', {
      'title': title,
      'startMillis': startsAt.millisecondsSinceEpoch,
    });
  }
}
