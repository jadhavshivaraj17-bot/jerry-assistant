import 'package:flutter/foundation.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:timezone/data/latest.dart' as tzdata;
import 'package:timezone/timezone.dart' as tz;

import 'engines.dart';

/// Schedules a system notification. Tests use [ScriptedNotifier] instead.
class PlatformLocalNotifier implements LocalNotifier {
  final FlutterLocalNotificationsPlugin _plugin = FlutterLocalNotificationsPlugin();
  var _ready = false;

  Future<void> _ensure() async {
    if (_ready || kIsWeb) {
      _ready = true;
      return;
    }
    tzdata.initializeTimeZones();
    const settings = InitializationSettings(
      android: AndroidInitializationSettings('@mipmap/ic_launcher'),
      iOS: DarwinInitializationSettings(),
      macOS: DarwinInitializationSettings(),
      linux: LinuxInitializationSettings(defaultActionName: 'Open'),
      windows: WindowsInitializationSettings(
        appName: 'JERRY',
        appUserModelId: 'JERRY.Assistant',
        guid: 'c9c3a6a2-7e1d-4c3a-9b2e-6f0a1d2e3b4c',
      ),
    );
    await _plugin.initialize(settings: settings);
    _ready = true;
  }

  @override
  Future<void> schedule(ScheduleNotice notice) async {
    if (kIsWeb) {
      return;
    }
    try {
      await _ensure();
      final when = tz.TZDateTime.from(notice.dueAt.toLocal(), tz.local);
      await _plugin.zonedSchedule(
        id: notice.id.hashCode,
        title: notice.title,
        body: notice.body,
        scheduledDate: when,
        notificationDetails: const NotificationDetails(
          android: AndroidNotificationDetails('jerry.schedule', 'Reminders', channelDescription: 'Reminders and alarms from JERRY'),
          iOS: DarwinNotificationDetails(),
          macOS: DarwinNotificationDetails(),
          linux: LinuxNotificationDetails(),
        ),
        androidScheduleMode: AndroidScheduleMode.inexactAllowWhileIdle,
      );
    } catch (_) {
      // The account still has the reminder when this device cannot notify.
    }
  }

  @override
  Future<void> cancel(String id) async {
    if (kIsWeb) {
      return;
    }
    try {
      await _ensure();
      await _plugin.cancel(id: id.hashCode);
    } catch (_) {}
  }
}
