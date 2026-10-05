import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

/// Android, and macOS via EventKit. iOS EventKit is later. Web has no device calendar.
bool deviceCalendarSupported({required bool web, required TargetPlatform platform}) {
  if (web) {
    return false;
  }
  return platform == TargetPlatform.android || platform == TargetPlatform.macOS;
}

/// How an SMS leaves the phone. `compose` opens the system app. Nothing sends itself.
class SmsDispatch {
  const SmsDispatch({required this.mode, this.uri});

  final String mode;
  final String? uri;
}

String smsComposeUri(String recipient, String body) {
  return 'sms:$recipient?body=${Uri.encodeComponent(body)}';
}

String mailtoComposeUri({required String recipient, String? subject, required String body}) {
  final query = {'subject': subject ?? '', 'body': body};
  return 'mailto:$recipient?${query.entries.map((entry) => '${Uri.encodeQueryComponent(entry.key)}=${Uri.encodeQueryComponent(entry.value)}').join('&')}';
}

SmsDispatch dispatchSms({required bool canSend, required String recipient, required String body}) {
  if (!canSend) {
    return SmsDispatch(mode: 'compose', uri: smsComposeUri(recipient, body));
  }
  return const SmsDispatch(mode: 'sent');
}

abstract class SmsBridge {
  Future<SmsDispatch> send({required String recipient, required String body});
}

class ScriptedSms implements SmsBridge {
  ScriptedSms({this.canSend = false});

  bool canSend;
  final List<SmsDispatch> sent = [];

  @override
  Future<SmsDispatch> send({required String recipient, required String body}) async {
    final dispatch = dispatchSms(canSend: canSend, recipient: recipient, body: body);
    sent.add(dispatch);
    return dispatch;
  }
}

class PlatformSmsBridge implements SmsBridge {
  static const _channel = MethodChannel('jerry/device');

  @override
  Future<SmsDispatch> send({required String recipient, required String body}) async {
    if (kIsWeb || defaultTargetPlatform != TargetPlatform.android) {
      return dispatchSms(canSend: false, recipient: recipient, body: body);
    }
    try {
      final raw = await _channel.invokeMethod<Map<dynamic, dynamic>>('sendSms', {'recipient': recipient, 'body': body});
      final mode = raw?['mode']?.toString() ?? 'compose';
      if (mode == 'sent') {
        return const SmsDispatch(mode: 'sent');
      }
      return SmsDispatch(mode: 'compose', uri: raw?['uri']?.toString() ?? smsComposeUri(recipient, body));
    } catch (_) {
      return dispatchSms(canSend: false, recipient: recipient, body: body);
    }
  }
}

/// Notification access for messaging apps. Off until the person opts in.
abstract class NotificationAccess {
  bool get enabled;

  Future<bool> setEnabled(bool value, {required bool confirmed});
}

class ScriptedNotificationAccess implements NotificationAccess {
  @override
  bool enabled = false;
  var asks = 0;

  @override
  Future<bool> setEnabled(bool value, {required bool confirmed}) async {
    asks += 1;
    if (value && !confirmed) {
      return enabled;
    }
    enabled = value;
    return enabled;
  }
}
