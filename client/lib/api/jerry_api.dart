import 'dart:convert';

import 'package:crypto/crypto.dart';
import 'package:http/http.dart' as http;

class AccountSession {
  const AccountSession({
    required this.token,
    required this.userId,
    required this.email,
    this.deviceId,
    this.assistantId,
    this.role,
    this.platform,
    this.deviceName,
  });

  final String token;
  final String userId;
  final String email;
  final String? deviceId;
  final String? assistantId;
  final String? role;
  final String? platform;
  final String? deviceName;

  factory AccountSession.fromJson(Map<String, dynamic> json, {required String email}) {
    return AccountSession(
      token: json['token'] as String,
      userId: json['user_id'] as String,
      email: (json['email'] as String?) ?? email,
      deviceId: json['device_id'] as String?,
      assistantId: json['assistant_id'] as String?,
      role: json['role'] as String?,
      platform: json['platform'] as String?,
      deviceName: json['device_name'] as String?,
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'token': token,
      'user_id': userId,
      'email': email,
      'device_id': deviceId,
      'assistant_id': assistantId,
      'role': role,
      'platform': platform,
      'device_name': deviceName,
    };
  }
}

class HouseholdView {
  const HouseholdView({required this.id, required this.name, required this.memberCount});

  final String id;
  final String name;
  final int memberCount;
}

class PairingTicket {
  const PairingTicket({required this.code, required this.qrPayload});

  final String code;
  final String qrPayload;
}

class AccountDevice {
  const AccountDevice({
    required this.id,
    required this.name,
    required this.platform,
    required this.role,
    required this.trusted,
    this.revoked = false,
    this.seatState = 'active',
  });

  final String id;
  final String name;
  final String platform;
  final String role;
  final bool trusted;
  final bool revoked;
  final String seatState;

  AccountDevice copy({String? name, bool? trusted, bool? revoked, String? seatState}) {
    return AccountDevice(
      id: id,
      name: name ?? this.name,
      platform: platform,
      role: role,
      trusted: trusted ?? this.trusted,
      revoked: revoked ?? this.revoked,
      seatState: seatState ?? this.seatState,
    );
  }
}

class DeviceRoster {
  const DeviceRoster({required this.devices, this.defaultTargetId});

  final List<AccountDevice> devices;
  final String? defaultTargetId;
}

class RelayView {
  const RelayView({
    required this.commandId,
    required this.status,
    this.result,
    this.name,
  });

  final String commandId;
  final String status;
  final String? result;
  final String? name;
}

abstract class JerryApi {
  Future<AccountSession> register({
    required String email,
    required String password,
    required String deviceName,
    required String platform,
  });

  Future<AccountSession> signIn({
    required String email,
    required String password,
    String? deviceId,
  });

  Future<PairingTicket> createPairingCode(AccountSession session);

  Future<AccountSession> pair({
    required String code,
    required String deviceName,
    required String platform,
    bool acceptFee = false,
  });

  Future<DeviceRoster> listDevices(AccountSession session);

  Future<void> renameDevice(AccountSession session, String deviceId, String name);

  Future<void> revokeDevice(AccountSession session, String deviceId);

  Future<RelayView> sendCommand({
    required AccountSession session,
    required String targetDeviceId,
    required String name,
    required Map<String, String> args,
    String? utterance,
  });

  Future<RelayView> fetchCommand(AccountSession session, String commandId);

  Future<HouseholdView> createHousehold(AccountSession session, String name);

  Future<void> setParentPin(AccountSession session, String pin);

  Future<Map<String, dynamic>> exportAccount(AccountSession session);

  Future<String> resetPersonality(AccountSession session, String confirmation);

  Future<String> resetEverything(AccountSession session, String confirmation);

  Future<String> eraseAccount(AccountSession session, String confirmation);

  Future<ChatReply> sendChat(
    AccountSession session, {
    required String text,
    Map<String, String>? model,
    String? targetDeviceId,
    String? timezone,
  });

  Future<PreparedChat> prepareChat(AccountSession session, {required String text});

  Future<ToolRound> runChatTools(
    AccountSession session, {
    required List<Map<String, dynamic>> calls,
    String? targetDeviceId,
  });

  Future<ChatReply> finishChat(AccountSession session, {required String text, List<Map<String, dynamic>> tools = const []});

  Future<List<Map<String, dynamic>>> listSchedule(AccountSession session);

  Future<Map<String, dynamic>> createSchedule(
    AccountSession session, {
    required String kind,
    required String title,
    required String when,
    required String timezone,
  });

  Future<Map<String, dynamic>> updateSchedule(
    AccountSession session,
    String id, {
    String? title,
    String? when,
    String? timezone,
  });

  Future<void> deleteSchedule(AccountSession session, String id);

  Future<String> scheduleBriefing(AccountSession session, {required String timezone});

  Future<Map<String, dynamic>> addCalendarEvent(
    AccountSession session, {
    required String title,
    required String when,
    required String timezone,
  });

  Future<Map<String, dynamic>> briefingChoice(AccountSession session);

  Future<Map<String, dynamic>> setBriefingChoice(AccountSession session, {required bool spoken, String? time});

  Future<String> messagePolicy(AccountSession session);

  Future<Map<String, dynamic>> connectMailbox(
    AccountSession session, {
    required String provider,
    required String address,
    String? host,
  });

  Future<List<Map<String, dynamic>>> listInbox(AccountSession session);

  Future<Map<String, dynamic>> draftMessage(
    AccountSession session, {
    required String kind,
    required String recipient,
    required String body,
    String? subject,
  });

  Future<Map<String, dynamic>> confirmDraft(
    AccountSession session,
    String id, {
    required bool confirmed,
    required String recipient,
    required String body,
  });

  Future<Map<String, dynamic>> cancelDraft(AccountSession session, String id);

  Future<List<Map<String, dynamic>>> relayInbox(AccountSession session);

  Future<Map<String, dynamic>> confirmRelay(AccountSession session, String commandId);

  Future<Map<String, dynamic>> executeRelay(AccountSession session, String commandId, {String? result, String? fileId});

  Future<Map<String, dynamic>> uploadRelayFile(AccountSession session, {required String name, required List<int> bytes});

  Future<Map<String, dynamic>> markDeviceSent(
    AccountSession session,
    String id, {
    required String recipient,
    required String body,
  });

  Future<Map<String, dynamic>> grantFolder(
    AccountSession session, {
    required String name,
    required bool contentSearch,
    required bool consented,
  });

  Future<Map<String, dynamic>> publishFiles(
    AccountSession session, {
    required String folder,
    required List<Map<String, dynamic>> entries,
  });

  Future<Map<String, dynamic>> searchFiles(AccountSession session, {required String kind, String query = ''});

  Future<Map<String, dynamic>> memoryState(AccountSession session);

  Future<Map<String, dynamic>> memorySettings(AccountSession session);

  Future<Map<String, dynamic>> editMemory(AccountSession session, String id, {required String content, required String kind});

  Future<void> deleteMemory(AccountSession session, String id);

  Future<Map<String, dynamic>> pauseLearning(AccountSession session, {required bool paused});

  Future<Map<String, dynamic>> forgetMemories(AccountSession session, {required String confirmation});

  Future<Map<String, dynamic>> setMemorySource(AccountSession session, {required String source, required bool enabled});

  Future<Map<String, dynamic>> studioAsk(
    AccountSession session, {
    required String text,
    bool online = true,
    String? targetDeviceId,
    List<Map<String, dynamic>> providers = const [],
    List<String> videoOrder = const [],
  });

  Future<Map<String, dynamic>> studioJobs(AccountSession session, {String? deviceId});

  Future<Map<String, dynamic>> finishStudioJob(AccountSession session, String jobId, {required String result});

  Future<Map<String, dynamic>> ingestInbox(
    AccountSession session, {
    required String kind,
    required String sender,
    required String body,
    String? subject,
  });

  Future<bool> devicePower(AccountSession session);

  Future<bool> setDevicePower(AccountSession session, {required bool enabled});

  Future<Map<String, dynamic>> pilotState(AccountSession session);

  Future<Map<String, dynamic>> pilotAct(
    AccountSession session, {
    required String method,
    required String path,
    Map<String, dynamic> body = const {},
  });

  Future<Map<String, dynamic>> pilotApply(AccountSession session, {required String confirmation, String cv = ''});

  Future<Map<String, dynamic>> pilotBuy(AccountSession session, {required String confirmation});
}

class PreparedChat {
  const PreparedChat({required this.status, this.reply, this.messages = const [], this.tools = const []});

  final String status;
  final String? reply;
  final List<Map<String, dynamic>> messages;
  final List<Map<String, dynamic>> tools;

  bool get ready => status == 'ready';
}

class ToolRound {
  const ToolRound({this.tools = const [], this.messages = const []});

  final List<Map<String, dynamic>> tools;
  final List<Map<String, dynamic>> messages;
}

class ChatReply {
  const ChatReply({required this.reply, required this.modelConnected, this.tools = const []});

  final String reply;
  final bool modelConnected;
  final List<Map<String, dynamic>> tools;
}

class ApiException implements Exception {
  ApiException(this.message);

  final String message;

  @override
  String toString() => message;
}

class HttpJerryApi implements JerryApi {
  HttpJerryApi({this.baseUrl = 'http://127.0.0.1:8787', http.Client? client}) : _client = client ?? http.Client();

  final String baseUrl;
  final http.Client _client;

  @override
  Future<AccountSession> register({
    required String email,
    required String password,
    required String deviceName,
    required String platform,
  }) {
    return _session('POST', '/v1/auth/register', email: email, body: {
      'email': email,
      'password': password,
      'device_name': deviceName,
      'platform': platform,
    });
  }

  @override
  Future<AccountSession> signIn({
    required String email,
    required String password,
    String? deviceId,
  }) {
    return _session('POST', '/v1/auth/sign-in', email: email, body: {
      'email': email,
      'password': password,
      'device_id': ?deviceId,
    });
  }

  @override
  Future<PairingTicket> createPairingCode(AccountSession session) async {
    final json = await _json('POST', '/v1/auth/pairing-codes', token: session.token);
    return PairingTicket(code: json['code'] as String, qrPayload: json['qr_payload'] as String);
  }

  @override
  Future<AccountSession> pair({
    required String code,
    required String deviceName,
    required String platform,
    bool acceptFee = false,
  }) {
    return _session('POST', '/v1/auth/pair', email: '', body: {
      'code': code,
      'device_name': deviceName,
      'platform': platform,
      'accept_fee': acceptFee,
    });
  }

  @override
  Future<DeviceRoster> listDevices(AccountSession session) async {
    final json = await _json('GET', '/v1/auth/devices', token: session.token);
    final rows = (json['devices'] as List?) ?? const [];
    return DeviceRoster(
      defaultTargetId: json['default_target_id'] as String?,
      devices: [
        for (final row in rows)
          if (row is Map<String, dynamic>)
            AccountDevice(
              id: row['id'] as String,
              name: row['name'] as String,
              platform: row['platform'] as String,
              role: row['role'] as String,
              trusted: row['trusted'] == true,
              revoked: row['revoked'] == true,
              seatState: (row['seat_state'] as String?) ?? 'active',
            ),
      ],
    );
  }

  @override
  Future<void> renameDevice(AccountSession session, String deviceId, String name) async {
    await _json('POST', '/v1/auth/devices/rename', token: session.token, body: {
      'device_id': deviceId,
      'name': name,
    });
  }

  @override
  Future<void> revokeDevice(AccountSession session, String deviceId) async {
    await _json('POST', '/v1/auth/devices/revoke', token: session.token, body: {'device_id': deviceId});
  }

  @override
  Future<RelayView> sendCommand({
    required AccountSession session,
    required String targetDeviceId,
    required String name,
    required Map<String, String> args,
    String? utterance,
  }) async {
    final source = session.deviceId;
    if (source == null) {
      throw ApiException('This sign-in is not paired to a device.');
    }
    final commandId = 'cmd-${DateTime.now().microsecondsSinceEpoch}';
    final nonce = 'nonce-${DateTime.now().microsecondsSinceEpoch}';
    final issuedAt = DateTime.now().toUtc().toIso8601String().split('.').first;
    final body = <String, dynamic>{
      'command_id': commandId,
      'name': name,
      'args': args,
      'source_device_id': source,
      'target_device_id': targetDeviceId,
      'channel': 'user_text',
      'nonce': nonce,
      'issued_at': issuedAt,
      'utterance': utterance,
    };
    body['signature'] = signEnvelope(session.token, body);
    final json = await _json('POST', '/v1/relay/commands', token: session.token, body: body);
    return _relay(json);
  }

  @override
  Future<RelayView> fetchCommand(AccountSession session, String commandId) async {
    final json = await _json('GET', '/v1/relay/commands/$commandId', token: session.token);
    return _relay(json);
  }

  @override
  Future<HouseholdView> createHousehold(AccountSession session, String name) async {
    final json = await _json('POST', '/v1/household', token: session.token, body: {'name': name});
    final members = json['members'];
    return HouseholdView(
      id: json['id'] as String,
      name: json['name'] as String,
      memberCount: members is List ? members.length : 1,
    );
  }

  @override
  Future<void> setParentPin(AccountSession session, String pin) async {
    await _json('POST', '/v1/household/parent-pin', token: session.token, body: {'pin': pin});
  }

  @override
  Future<Map<String, dynamic>> exportAccount(AccountSession session) {
    return _json('GET', '/v1/privacy/export', token: session.token);
  }

  @override
  Future<String> resetPersonality(AccountSession session, String confirmation) async {
    final json = await _json('POST', '/v1/privacy/reset-personality', token: session.token, body: {
      'confirmation': confirmation,
    });
    return (json['message'] as String?) ?? 'Personality reset. Memories are unchanged.';
  }

  @override
  Future<String> resetEverything(AccountSession session, String confirmation) async {
    final json = await _json('POST', '/v1/privacy/reset-everything', token: session.token, body: {
      'confirmation': confirmation,
    });
    return (json['message'] as String?) ?? 'The assistant was reset. The assistant id is unchanged.';
  }

  @override
  Future<String> eraseAccount(AccountSession session, String confirmation) async {
    final json = await _json('POST', '/v1/privacy/erase', token: session.token, body: {'confirmation': confirmation});
    return (json['message'] as String?) ?? 'The account and its personal data were erased.';
  }

  @override
  Future<ChatReply> sendChat(
    AccountSession session, {
    required String text,
    Map<String, String>? model,
    String? targetDeviceId,
    String? timezone,
  }) async {
    final json = await _json('POST', '/v1/chat', token: session.token, body: {
      'text': text,
      'channel': 'user_text',
      'target_device_id': ?targetDeviceId,
      'timezone': ?timezone,
      'model': ?model,
    });
    final tools = (json['tools'] as List?) ?? const [];
    return ChatReply(
      reply: (json['reply'] as String?) ?? '',
      modelConnected: json['model_connected'] == true,
      tools: [for (final item in tools) if (item is Map<String, dynamic>) item],
    );
  }

  @override
  Future<PreparedChat> prepareChat(AccountSession session, {required String text}) async {
    final json = await _json('POST', '/v1/chat/prepare', token: session.token, body: {
      'text': text,
      'channel': 'user_text',
    });
    return _prepared(json);
  }

  @override
  Future<ToolRound> runChatTools(
    AccountSession session, {
    required List<Map<String, dynamic>> calls,
    String? targetDeviceId,
  }) async {
    final json = await _json('POST', '/v1/chat/tools', token: session.token, body: {
      'calls': calls,
      'target_device_id': ?targetDeviceId,
    });
    return ToolRound(
      tools: [for (final item in (json['tools'] as List?) ?? const []) if (item is Map<String, dynamic>) item],
      messages: [for (final item in (json['messages'] as List?) ?? const []) if (item is Map<String, dynamic>) item],
    );
  }

  @override
  Future<ChatReply> finishChat(
    AccountSession session, {
    required String text,
    List<Map<String, dynamic>> tools = const [],
  }) async {
    final json = await _json('POST', '/v1/chat/finish', token: session.token, body: {'text': text, 'tools': tools});
    return ChatReply(reply: (json['reply'] as String?) ?? '', modelConnected: true);
  }

  PreparedChat _prepared(Map<String, dynamic> json) {
    return PreparedChat(
      status: (json['status'] as String?) ?? 'done',
      reply: json['reply'] as String?,
      messages: [for (final item in (json['messages'] as List?) ?? const []) if (item is Map<String, dynamic>) item],
      tools: [for (final item in (json['tools'] as List?) ?? const []) if (item is Map<String, dynamic>) item],
    );
  }

  Future<AccountSession> _session(String method, String path, {required String email, Map<String, dynamic>? body}) async {
    final json = await _json(method, path, body: body);
    return AccountSession.fromJson(json, email: email);
  }

  Future<Map<String, dynamic>> _json(String method, String path, {String? token, Map<String, dynamic>? body}) async {
    final uri = Uri.parse('$baseUrl$path');
    final headers = {
      'Content-Type': 'application/json',
      if (token != null) 'Authorization': 'Bearer $token',
    };
    final encoded = body == null ? null : jsonEncode(body);
    late http.Response response;
    try {
      response = await switch (method) {
        'POST' => _client.post(uri, headers: headers, body: encoded),
        'GET' => _client.get(uri, headers: headers),
        'PUT' => _client.put(uri, headers: headers, body: encoded),
        'DELETE' => _client.delete(uri, headers: headers),
        _ => throw ApiException('Unsupported method.'),
      };
    } catch (error) {
      if (error is ApiException) {
        rethrow;
      }
      throw ApiException('The JERRY service is not reachable at $baseUrl.');
    }
    final decoded = response.body.isEmpty ? <String, dynamic>{} : jsonDecode(response.body);
    if (decoded is! Map<String, dynamic>) {
      throw ApiException('The service returned an unexpected response.');
    }
    if (response.statusCode >= 400) {
      throw ApiException((decoded['message'] as String?) ?? 'The service rejected that request.');
    }
    return decoded;
  }

  @override
  Future<List<Map<String, dynamic>>> listSchedule(AccountSession session) async {
    final json = await _json('GET', '/v1/schedule/items', token: session.token);
    final items = (json['items'] as List?) ?? const [];
    return [for (final item in items) if (item is Map<String, dynamic>) item else Map<String, dynamic>.from(item as Map)];
  }

  @override
  Future<Map<String, dynamic>> createSchedule(
    AccountSession session, {
    required String kind,
    required String title,
    required String when,
    required String timezone,
  }) {
    return _json('POST', '/v1/schedule/items', token: session.token, body: {
      'kind': kind,
      'title': title,
      'when': when,
      'timezone': timezone,
    });
  }

  @override
  Future<Map<String, dynamic>> updateSchedule(
    AccountSession session,
    String id, {
    String? title,
    String? when,
    String? timezone,
  }) {
    return _json('PUT', '/v1/schedule/items/$id', token: session.token, body: {
      'title': ?title,
      'when': ?when,
      'timezone': ?timezone,
    });
  }

  @override
  Future<void> deleteSchedule(AccountSession session, String id) async {
    await _json('DELETE', '/v1/schedule/items/$id', token: session.token);
  }

  @override
  Future<String> scheduleBriefing(AccountSession session, {required String timezone}) async {
    final json = await _json('POST', '/v1/schedule/briefing', token: session.token, body: {'timezone': timezone});
    return (json['speech'] as String?) ?? '';
  }

  @override
  Future<Map<String, dynamic>> addCalendarEvent(
    AccountSession session, {
    required String title,
    required String when,
    required String timezone,
  }) {
    return _json('POST', '/v1/schedule/calendar', token: session.token, body: {
      'title': title,
      'when': when,
      'timezone': timezone,
    });
  }

  @override
  Future<Map<String, dynamic>> briefingChoice(AccountSession session) {
    return _json('GET', '/v1/schedule/briefing', token: session.token);
  }

  @override
  Future<Map<String, dynamic>> setBriefingChoice(AccountSession session, {required bool spoken, String? time}) {
    return _json('PUT', '/v1/schedule/briefing', token: session.token, body: {'spoken': spoken, 'time': time});
  }

  @override
  Future<String> messagePolicy(AccountSession session) async {
    final json = await _json('GET', '/v1/messages/policy', token: session.token);
    return (json['sms_policy'] as String?) ?? '';
  }

  @override
  Future<Map<String, dynamic>> connectMailbox(
    AccountSession session, {
    required String provider,
    required String address,
    String? host,
  }) {
    return _json('POST', '/v1/messages/accounts', token: session.token, body: {
      'provider': provider,
      'address': address,
      'host': ?host,
    });
  }

  @override
  Future<List<Map<String, dynamic>>> listInbox(AccountSession session) async {
    final json = await _json('GET', '/v1/messages/inbox', token: session.token);
    final items = (json['items'] as List?) ?? const [];
    return [for (final item in items) Map<String, dynamic>.from(item as Map)];
  }

  @override
  Future<Map<String, dynamic>> draftMessage(
    AccountSession session, {
    required String kind,
    required String recipient,
    required String body,
    String? subject,
  }) {
    return _json('POST', '/v1/messages/drafts', token: session.token, body: {
      'kind': kind,
      'recipient': recipient,
      'body': body,
      'subject': ?subject,
    });
  }

  @override
  Future<Map<String, dynamic>> confirmDraft(
    AccountSession session,
    String id, {
    required bool confirmed,
    required String recipient,
    required String body,
  }) {
    return _json('POST', '/v1/messages/drafts/$id/send', token: session.token, body: {
      'confirmed': confirmed,
      'recipient': recipient,
      'body': body,
    });
  }

  @override
  Future<Map<String, dynamic>> cancelDraft(AccountSession session, String id) {
    return _json('POST', '/v1/messages/drafts/$id/cancel', token: session.token, body: {});
  }

  @override
  Future<List<Map<String, dynamic>>> relayInbox(AccountSession session) async {
    final json = await _json('GET', '/v1/relay/inbox', token: session.token);
    final items = (json['commands'] as List?) ?? const [];
    return [for (final item in items) Map<String, dynamic>.from(item as Map)];
  }

  @override
  Future<Map<String, dynamic>> confirmRelay(AccountSession session, String commandId) {
    return _json('POST', '/v1/relay/commands/$commandId/confirm', token: session.token, body: {});
  }

  @override
  Future<Map<String, dynamic>> executeRelay(AccountSession session, String commandId, {String? result, String? fileId}) {
    return _json('POST', '/v1/relay/commands/$commandId/execute', token: session.token, body: {
      'result': ?result,
      'file_id': ?fileId,
    });
  }

  @override
  Future<Map<String, dynamic>> uploadRelayFile(AccountSession session, {required String name, required List<int> bytes}) async {
    final uri = Uri.parse('$baseUrl/v1/relay/files').replace(queryParameters: {'name': name});
    final response = await _client.post(uri, headers: {
      'Authorization': 'Bearer ${session.token}',
      'Content-Type': 'application/octet-stream',
    }, body: bytes);
    final decoded = response.body.isEmpty ? <String, dynamic>{} : jsonDecode(response.body);
    if (decoded is! Map<String, dynamic> || response.statusCode >= 400) {
      final message = decoded is Map ? decoded['message']?.toString() : null;
      throw ApiException(message ?? 'The laptop could not send that file.');
    }
    return decoded;
  }

  @override
  Future<Map<String, dynamic>> markDeviceSent(
    AccountSession session,
    String id, {
    required String recipient,
    required String body,
  }) {
    return _json('POST', '/v1/messages/drafts/$id/device-sent', token: session.token, body: {
      'recipient': recipient,
      'body': body,
    });
  }

  @override
  Future<Map<String, dynamic>> grantFolder(
    AccountSession session, {
    required String name,
    required bool contentSearch,
    required bool consented,
  }) {
    return _json('POST', '/v1/files/folders', token: session.token, body: {
      'name': name,
      'content_search': contentSearch,
      'consented': consented,
    });
  }

  @override
  Future<Map<String, dynamic>> publishFiles(
    AccountSession session, {
    required String folder,
    required List<Map<String, dynamic>> entries,
  }) {
    return _json('POST', '/v1/files/index', token: session.token, body: {'folder': folder, 'entries': entries});
  }

  @override
  Future<Map<String, dynamic>> searchFiles(AccountSession session, {required String kind, String query = ''}) {
    return _json('GET', '/v1/files/search?kind=$kind&q=${Uri.encodeQueryComponent(query)}', token: session.token);
  }

  @override
  Future<Map<String, dynamic>> memoryState(AccountSession session) {
    return _json('GET', '/v1/memory', token: session.token);
  }

  @override
  Future<Map<String, dynamic>> memorySettings(AccountSession session) {
    return _json('GET', '/v1/memory/settings', token: session.token);
  }

  @override
  Future<Map<String, dynamic>> editMemory(AccountSession session, String id, {required String content, required String kind}) {
    return _json('PUT', '/v1/memory/$id', token: session.token, body: {'content': content, 'kind': kind});
  }

  @override
  Future<void> deleteMemory(AccountSession session, String id) async {
    await _json('DELETE', '/v1/memory/$id', token: session.token);
  }

  @override
  Future<Map<String, dynamic>> pauseLearning(AccountSession session, {required bool paused}) {
    return _json('POST', '/v1/memory/pause', token: session.token, body: {'paused': paused});
  }

  @override
  Future<Map<String, dynamic>> forgetMemories(AccountSession session, {required String confirmation}) {
    return _json('POST', '/v1/memory/forget', token: session.token, body: {'confirmation': confirmation});
  }

  @override
  Future<Map<String, dynamic>> setMemorySource(AccountSession session, {required String source, required bool enabled}) {
    return _json('POST', '/v1/memory/sources', token: session.token, body: {'source': source, 'enabled': enabled});
  }

  @override
  Future<Map<String, dynamic>> studioAsk(
    AccountSession session, {
    required String text,
    bool online = true,
    String? targetDeviceId,
    List<Map<String, dynamic>> providers = const [],
    List<String> videoOrder = const [],
  }) {
    return _json('POST', '/v1/studio/ask', token: session.token, body: {
      'text': text,
      'online': online,
      'target_device_id': ?targetDeviceId,
      'providers': providers,
      'video_order': videoOrder,
    });
  }

  @override
  Future<Map<String, dynamic>> studioJobs(AccountSession session, {String? deviceId}) {
    final query = deviceId == null || deviceId.isEmpty ? '' : '?device_id=$deviceId';
    return _json('GET', '/v1/studio/jobs$query', token: session.token);
  }

  @override
  Future<Map<String, dynamic>> finishStudioJob(AccountSession session, String jobId, {required String result}) {
    return _json('POST', '/v1/studio/jobs/$jobId/finish', token: session.token, body: {'result': result});
  }

  @override
  Future<Map<String, dynamic>> ingestInbox(
    AccountSession session, {
    required String kind,
    required String sender,
    required String body,
    String? subject,
  }) {
    return _json('POST', '/v1/messages/inbox', token: session.token, body: {
      'kind': kind,
      'sender': sender,
      'body': body,
      'subject': ?subject,
    });
  }

  @override
  Future<bool> devicePower(AccountSession session) async {
    final json = await _json('GET', '/v1/device/power', token: session.token);
    return json['power'] == true;
  }

  @override
  Future<bool> setDevicePower(AccountSession session, {required bool enabled}) async {
    final json = await _json('PUT', '/v1/device/power', token: session.token, body: {'enabled': enabled});
    return json['power'] == true;
  }

  @override
  Future<Map<String, dynamic>> pilotState(AccountSession session) {
    return _json('GET', '/v1/pilot', token: session.token);
  }

  @override
  Future<Map<String, dynamic>> pilotAct(
    AccountSession session, {
    required String method,
    required String path,
    Map<String, dynamic> body = const {},
  }) {
    return _json(method, path, token: session.token, body: body.isEmpty ? null : body);
  }

  @override
  Future<Map<String, dynamic>> pilotApply(AccountSession session, {required String confirmation, String cv = ''}) async {
    if (cv.trim().isNotEmpty) {
      await _json('POST', '/v1/pilot/cv', token: session.token, body: {'text': cv});
    }
    final found = await _json('POST', '/v1/pilot/jobs/search', token: session.token);
    final jobs = (found['jobs'] as List?)?.cast<Map<String, dynamic>>() ?? const <Map<String, dynamic>>[];
    if (jobs.isEmpty) {
      throw ApiException('No matching jobs. Nothing was sent.');
    }
    final draft = await _json('POST', '/v1/pilot/jobs/${jobs.first['id']}/draft', token: session.token);
    return _json('POST', '/v1/pilot/applications/${draft['id']}/apply', token: session.token, body: {
      'confirmation': confirmation,
      'confirmation_channel': 'typed',
      'device_unlocked': true,
    });
  }

  @override
  Future<Map<String, dynamic>> pilotBuy(AccountSession session, {required String confirmation}) async {
    final prepared = await _json('POST', '/v1/pilot/orders', token: session.token, body: {
      'title': 'Order',
      'lines': [
        {'name': 'Cement', 'qty': 1, 'cents': 2500},
      ],
    });
    return _json('POST', '/v1/pilot/orders/${prepared['id']}/buy', token: session.token, body: {
      'confirmation': confirmation,
      'confirmation_channel': 'typed',
      'device_unlocked': true,
    });
  }
}

String encodeArgs(Map<String, dynamic> args) {
  final keys = args.keys.map((key) => key.toString()).toList()..sort();
  final parts = keys.map((key) => '${jsonEncode(key)}:${jsonEncode(args[key])}');
  return '{${parts.join(',')}}';
}

String signEnvelope(String token, Map<String, dynamic> body) {
  final canonical = [
    body['command_id'] ?? '',
    body['name'] ?? '',
    encodeArgs((body['args'] as Map?)?.cast<String, dynamic>() ?? {}),
    body['source_device_id'] ?? '',
    body['target_device_id'] ?? '',
    body['channel'] ?? '',
    body['nonce'] ?? '',
    body['issued_at'] ?? '',
    body['utterance'] ?? '',
  ].join('|');
  final mac = Hmac(sha256, utf8.encode(token));
  return mac.convert(utf8.encode(canonical)).toString();
}

RelayView _relay(Map<String, dynamic> json) {
  return RelayView(
    commandId: json['command_id'] as String,
    status: json['status'] as String,
    result: json['result'] as String?,
    name: json['name'] as String?,
  );
}

class MemoryJerryApi implements JerryApi {
  final List<Map<String, String>> relayBodies = [];
  AccountSession? last;
  PairingTicket ticket = const PairingTicket(code: 'AB12CD34', qrPayload: 'jerry://pair?code=AB12CD34');
  RelayView? lastCommand;
  String? defaultTargetId = 'laptop-2';
  List<AccountDevice> devices = const [
    AccountDevice(id: 'phone-1', name: 'Phone', platform: 'android', role: 'phone', trusted: true),
    AccountDevice(id: 'laptop-1', name: 'Office laptop', platform: 'macos', role: 'laptop', trusted: true),
    AccountDevice(id: 'laptop-2', name: 'Home laptop', platform: 'windows', role: 'laptop', trusted: true),
  ];

  @override
  Future<AccountSession> register({
    required String email,
    required String password,
    required String deviceName,
    required String platform,
  }) async {
    if (password.length < 8) {
      throw ApiException('Use a password of at least 8 characters.');
    }
    last = AccountSession(
      token: 'memory-token',
      userId: 'user-1',
      email: email,
      deviceId: 'phone-1',
      assistantId: 'JRY-1234-ABCD',
      role: platform == 'android' || platform == 'ios' ? 'phone' : 'laptop',
      platform: platform,
      deviceName: deviceName,
    );
    return last!;
  }

  @override
  Future<AccountSession> signIn({
    required String email,
    required String password,
    String? deviceId,
  }) async {
    return register(email: email, password: password, deviceName: 'Phone', platform: 'android');
  }

  @override
  Future<PairingTicket> createPairingCode(AccountSession session) async => ticket;

  @override
  Future<AccountSession> pair({
    required String code,
    required String deviceName,
    required String platform,
    bool acceptFee = false,
  }) async {
    if (code != ticket.code) {
      throw ApiException('That pairing code is not valid.');
    }
    last = AccountSession(
      token: 'laptop-token',
      userId: 'user-1',
      email: last?.email ?? '',
      deviceId: 'laptop-1',
      assistantId: 'JRY-1234-ABCD',
      role: 'laptop',
      platform: platform,
      deviceName: deviceName,
    );
    return last!;
  }

  @override
  Future<DeviceRoster> listDevices(AccountSession session) async {
    return DeviceRoster(devices: devices, defaultTargetId: defaultTargetId);
  }

  @override
  Future<void> renameDevice(AccountSession session, String deviceId, String name) async {
    devices = [
      for (final device in devices) device.id == deviceId ? device.copy(name: name) : device,
    ];
  }

  @override
  Future<void> revokeDevice(AccountSession session, String deviceId) async {
    devices = [
      for (final device in devices)
        device.id == deviceId ? device.copy(trusted: false, revoked: true, seatState: 'lapsed') : device,
    ];
    if (defaultTargetId == deviceId) {
      final laptops = devices.where((device) => device.role == 'laptop' && device.trusted && !device.revoked);
      defaultTargetId = laptops.isEmpty ? null : laptops.last.id;
    }
  }

  @override
  Future<RelayView> sendCommand({
    required AccountSession session,
    required String targetDeviceId,
    required String name,
    required Map<String, String> args,
    String? utterance,
  }) async {
    lastCommand = RelayView(commandId: 'cmd-1', status: 'queued', name: name, result: null);
    return lastCommand!;
  }

  @override
  Future<RelayView> fetchCommand(AccountSession session, String commandId) async {
    return RelayView(commandId: commandId, status: 'completed', result: 'Found budget.pdf on the laptop.', name: 'find_file');
  }

  @override
  Future<HouseholdView> createHousehold(AccountSession session, String name) async {
    return HouseholdView(id: 'house-1', name: name, memberCount: 1);
  }

  String? parentPin;
  bool personalityReset = false;
  bool everythingReset = false;
  bool erased = false;

  @override
  Future<void> setParentPin(AccountSession session, String pin) async {
    if (!RegExp(r'^\d{4,8}$').hasMatch(pin)) {
      throw ApiException('Use a parent PIN of 4 to 8 digits.');
    }
    parentPin = pin;
  }

  @override
  Future<Map<String, dynamic>> exportAccount(AccountSession session) async {
    return {
      'account': {'email': session.email},
      'profile': {
        'assistant_id': session.assistantId,
        'display_name': 'Nova',
        'text_direction': 'ltr',
      },
      'memories': [
        {'id': 'mem-1', 'content': 'Keep the morning note.'},
      ],
    };
  }

  @override
  Future<String> resetPersonality(AccountSession session, String confirmation) async {
    if (confirmation != 'RESET') {
      throw ApiException('Type RESET to confirm.');
    }
    personalityReset = true;
    return 'Personality reset. Memories are unchanged.';
  }

  @override
  Future<String> resetEverything(AccountSession session, String confirmation) async {
    if (confirmation != 'RESET') {
      throw ApiException('Type RESET to confirm.');
    }
    everythingReset = true;
    return 'The assistant was reset. The assistant id is unchanged.';
  }

  @override
  Future<String> eraseAccount(AccountSession session, String confirmation) async {
    if (confirmation != 'DELETE') {
      throw ApiException('Type DELETE to confirm.');
    }
    erased = true;
    return 'The account and its personal data were erased.';
  }

  @override
  Future<ChatReply> sendChat(
    AccountSession session, {
    required String text,
    Map<String, String>? model,
    String? targetDeviceId,
    String? timezone,
  }) async {
    if (model == null) {
      return const ChatReply(
        reply:
            "A language model isn't connected yet. Add a base URL, model, and API key in Settings. You can keep using setup, the relay, and rename without one.",
        modelConnected: false,
      );
    }
    relayBodies.add(model);
    return const ChatReply(reply: "Hello. I'm Nova.", modelConnected: true);
  }

  @override
  Future<PreparedChat> prepareChat(AccountSession session, {required String text}) async {
    return PreparedChat(
      status: 'ready',
      messages: [
        {'role': 'system', 'content': 'You are Nova.'},
        {'role': 'user', 'content': text},
      ],
      tools: const [],
    );
  }

  @override
  Future<ToolRound> runChatTools(
    AccountSession session, {
    required List<Map<String, dynamic>> calls,
    String? targetDeviceId,
  }) async {
    return const ToolRound();
  }

  @override
  Future<ChatReply> finishChat(
    AccountSession session, {
    required String text,
    List<Map<String, dynamic>> tools = const [],
  }) async {
    return ChatReply(reply: text, modelConnected: true);
  }

  final List<Map<String, dynamic>> scheduleItems = [];
  final List<Map<String, dynamic>> calendarEvents = [];
  var scheduleSeq = 0;
  String briefingSpeech = 'Good morning, Alex. You have three important things today.';

  @override
  Future<List<Map<String, dynamic>>> listSchedule(AccountSession session) async {
    return [for (final item in scheduleItems) Map<String, dynamic>.from(item)];
  }

  @override
  Future<Map<String, dynamic>> createSchedule(
    AccountSession session, {
    required String kind,
    required String title,
    required String when,
    required String timezone,
  }) async {
    scheduleSeq += 1;
    final item = {
      'id': 'item-$scheduleSeq',
      'kind': kind,
      'title': title,
      'when': when,
      'due_at': '2026-10-06T02:30:00',
      'timezone': timezone,
      'status': 'scheduled',
      'important': true,
    };
    scheduleItems.add(item);
    return item;
  }

  @override
  Future<Map<String, dynamic>> updateSchedule(
    AccountSession session,
    String id, {
    String? title,
    String? when,
    String? timezone,
  }) async {
    final item = scheduleItems.firstWhere((row) => row['id'] == id);
    if (title != null) {
      item['title'] = title;
    }
    if (when != null) {
      item['when'] = when;
    }
    if (timezone != null) {
      item['timezone'] = timezone;
    }
    return item;
  }

  @override
  Future<void> deleteSchedule(AccountSession session, String id) async {
    scheduleItems.removeWhere((row) => row['id'] == id);
  }

  @override
  Future<String> scheduleBriefing(AccountSession session, {required String timezone}) async {
    return briefingSpeech;
  }

  @override
  Future<Map<String, dynamic>> addCalendarEvent(
    AccountSession session, {
    required String title,
    required String when,
    required String timezone,
  }) async {
    final event = {
      'id': 'event-${calendarEvents.length + 1}',
      'title': title,
      'when': when,
      'starts_at': '2026-10-06T03:30:00',
      'timezone': timezone,
    };
    calendarEvents.add(event);
    return event;
  }

  Map<String, dynamic> briefingPreference = {'asked': false, 'spoken': false, 'time': null};
  final List<Map<String, dynamic>> drafts = [];
  final List<Map<String, dynamic>> sentMessages = [];
  String policyText =
      'JERRY is not a default SMS app. If SMS permission is unavailable, the system SMS app opens with the recipient and the text filled in.';

  @override
  Future<Map<String, dynamic>> briefingChoice(AccountSession session) async {
    return Map<String, dynamic>.from(briefingPreference);
  }

  @override
  Future<Map<String, dynamic>> setBriefingChoice(AccountSession session, {required bool spoken, String? time}) async {
    briefingPreference = {'asked': true, 'spoken': spoken, 'time': spoken ? time : null};
    return Map<String, dynamic>.from(briefingPreference);
  }

  @override
  Future<String> messagePolicy(AccountSession session) async => policyText;

  @override
  Future<Map<String, dynamic>> connectMailbox(
    AccountSession session, {
    required String provider,
    required String address,
    String? host,
  }) async {
    return {'id': 'mail-1', 'provider': provider, 'address': address, 'host': host, 'status': 'mailto', 'secret_stored': false};
  }

  @override
  Future<List<Map<String, dynamic>>> listInbox(AccountSession session) async => const [];

  @override
  Future<Map<String, dynamic>> draftMessage(
    AccountSession session, {
    required String kind,
    required String recipient,
    required String body,
    String? subject,
  }) async {
    final draft = {
      'id': 'draft-${drafts.length + 1}',
      'kind': kind,
      'recipient': recipient,
      'subject': subject,
      'body': body,
      'status': 'needs_confirmation',
    };
    drafts.add(draft);
    return draft;
  }

  @override
  Future<Map<String, dynamic>> confirmDraft(
    AccountSession session,
    String id, {
    required bool confirmed,
    required String recipient,
    required String body,
  }) async {
    final draft = drafts.firstWhere((row) => row['id'] == id);
    if (!confirmed || draft['recipient'] != recipient || draft['body'] != body) {
      throw ApiException('Nothing was sent.');
    }
    if (deviceProvider != null && draft['kind'] == 'email') {
      draft['status'] = 'device_send';
      draft['provider'] = deviceProvider;
      return draft;
    }
    draft['status'] = 'sent';
    sentMessages.add(draft);
    return draft;
  }

  String? deviceProvider;

  @override
  Future<Map<String, dynamic>> markDeviceSent(
    AccountSession session,
    String id, {
    required String recipient,
    required String body,
  }) async {
    final draft = drafts.firstWhere((row) => row['id'] == id);
    if (draft['status'] != 'device_send' || draft['recipient'] != recipient || draft['body'] != body) {
      throw ApiException('Nothing was sent.');
    }
    draft['status'] = 'sent';
    sentMessages.add(draft);
    return draft;
  }

  final folders = <Map<String, dynamic>>[];
  final indexed = <Map<String, dynamic>>[];

  @override
  Future<Map<String, dynamic>> grantFolder(
    AccountSession session, {
    required String name,
    required bool contentSearch,
    required bool consented,
  }) async {
    if (!consented) {
      throw ApiException('Choose this folder before JERRY reads it.');
    }
    final row = {'name': name, 'content_search': contentSearch};
    folders.add(row);
    return row;
  }

  @override
  Future<Map<String, dynamic>> publishFiles(
    AccountSession session, {
    required String folder,
    required List<Map<String, dynamic>> entries,
  }) async {
    final chosen = folders.cast<Map<String, dynamic>?>().firstWhere((row) => row?['name'] == folder, orElse: () => null);
    if (chosen == null) {
      throw ApiException('Choose this folder before JERRY reads it.');
    }
    indexed.removeWhere((row) => row['folder'] == folder);
    for (final entry in entries) {
      final kind = entry['kind']?.toString() ?? '';
      final content = chosen['content_search'] == true && const {'pdf', 'docx', 'xlsx', 'txt'}.contains(kind);
      indexed.add({...entry, 'folder': folder, 'excerpt': content ? entry['excerpt'] : null});
    }
    return {'folder': folder, 'count': entries.length};
  }

  @override
  var learningPaused = false;
  final memorySources = <String, bool>{'folders': false, 'email': false, 'calendar': false, 'reminders': false};
  final learned = <Map<String, dynamic>>[];

  @override
  Future<Map<String, dynamic>> memoryState(AccountSession session) async {
    return {'paused': learningPaused, 'assistant_id': session.assistantId, 'memories': learned};
  }

  @override
  Future<Map<String, dynamic>> memorySettings(AccountSession session) async {
    return {'paused': learningPaused, 'sources': memorySources, 'embedding': 'local-hash'};
  }

  @override
  Future<Map<String, dynamic>> editMemory(AccountSession session, String id, {required String content, required String kind}) async {
    final row = learned.firstWhere((item) => item['id'] == id);
    row['content'] = content;
    row['kind'] = kind;
    return row;
  }

  @override
  Future<void> deleteMemory(AccountSession session, String id) async {
    learned.removeWhere((item) => item['id'] == id);
  }

  @override
  Future<Map<String, dynamic>> pauseLearning(AccountSession session, {required bool paused}) async {
    learningPaused = paused;
    return memorySettings(session);
  }

  @override
  Future<Map<String, dynamic>> forgetMemories(AccountSession session, {required String confirmation}) async {
    if (confirmation != 'FORGET') {
      throw ApiException('Type FORGET to remove what JERRY has learned. Nothing was deleted.');
    }
    learned.clear();
    return {'forgotten': true, 'memories': 0};
  }

  @override
  Future<Map<String, dynamic>> setMemorySource(AccountSession session, {required String source, required bool enabled}) async {
    memorySources[source] = enabled;
    return memorySettings(session);
  }

  final studioLog = <Map<String, dynamic>>[];

  @override
  Future<Map<String, dynamic>> studioAsk(
    AccountSession session, {
    required String text,
    bool online = true,
    String? targetDeviceId,
    List<Map<String, dynamic>> providers = const [],
    List<String> videoOrder = const [],
  }) async {
    studioLog.add({'text': text, 'online': online, 'providers': providers, 'video_order': videoOrder});
    final lowered = text.toLowerCase();
    if (lowered.startsWith('make a short video') && online) {
      return {
        'reply': 'Short video is about \$2.00. Nothing runs until you confirm.',
        'provider': null,
        'tools': [
          {'status': 'needs_confirmation', 'estimate_usd': '2.00'},
        ],
      };
    }
    if (lowered.startsWith('yes, make the video')) {
      return {'reply': 'Answered by OpenAI. The new video is video-copy.mp4.', 'provider': 'OpenAI', 'tools': []};
    }
    if (!online && lowered.startsWith('search the web')) {
      return {'reply': "You're offline. I saved this search for when the internet is back.", 'provider': null, 'tools': []};
    }
    return {'reply': 'Answered on this device.', 'provider': 'local', 'tools': []};
  }

  final studioJobsList = <Map<String, dynamic>>[];
  final finishedStudioJobs = <String, String>{};

  @override
  Future<Map<String, dynamic>> studioJobs(AccountSession session, {String? deviceId}) async {
    return {'jobs': studioJobsList};
  }

  @override
  Future<Map<String, dynamic>> finishStudioJob(AccountSession session, String jobId, {required String result}) async {
    finishedStudioJobs[jobId] = result;
    return {'id': jobId, 'result': result, 'status': 'done'};
  }

  @override
  Future<Map<String, dynamic>> searchFiles(AccountSession session, {required String kind, String query = ''}) async {
    final hits = indexed.where((row) {
      final name = row['name']?.toString() ?? '';
      if (kind == 'recent') return true;
      if (kind == 'type') return row['kind'] == query;
      if (kind == 'content') return (row['excerpt']?.toString() ?? '').toLowerCase().contains(query.toLowerCase());
      return name.toLowerCase().contains(query.toLowerCase());
    }).toList();
    final speech = hits.isEmpty ? 'No matching files in the folders you chose.' : hits.map((row) => row['name']).join('; ');
    return {'speech': speech, 'count': hits.length};
  }

  @override
  Future<Map<String, dynamic>> cancelDraft(AccountSession session, String id) async {
    final draft = drafts.firstWhere((row) => row['id'] == id);
    draft['status'] = 'cancelled';
    return draft;
  }

  List<Map<String, dynamic>> inbox = [];
  final List<String> confirmed = [];
  final List<String> executed = [];

  @override
  Future<List<Map<String, dynamic>>> relayInbox(AccountSession session) async => inbox;

  @override
  Future<Map<String, dynamic>> confirmRelay(AccountSession session, String commandId) async {
    confirmed.add(commandId);
    return {'command_id': commandId, 'status': 'queued'};
  }

  @override
  Future<Map<String, dynamic>> executeRelay(AccountSession session, String commandId, {String? result, String? fileId}) async {
    executed.add(commandId);
    return {'command_id': commandId, 'status': 'completed', 'result': result ?? 'The laptop ran that.', 'file_id': fileId};
  }

  final List<Map<String, dynamic>> uploadedFiles = [];

  @override
  Future<Map<String, dynamic>> uploadRelayFile(AccountSession session, {required String name, required List<int> bytes}) async {
    if (bytes.length > 52428800) {
      throw ApiException('That file is over the relay limit of 52428800 bytes.');
    }
    final row = {'file_id': 'file-${uploadedFiles.length + 1}', 'name': name, 'size_bytes': bytes.length};
    uploadedFiles.add(row);
    return row;
  }

  final List<Map<String, dynamic>> ingested = [];
  var powerEnabled = false;

  @override
  Future<Map<String, dynamic>> ingestInbox(
    AccountSession session, {
    required String kind,
    required String sender,
    required String body,
    String? subject,
  }) async {
    final row = {'kind': kind, 'sender': sender, 'body': body, 'subject': subject};
    ingested.add(row);
    return row;
  }

  @override
  Future<bool> devicePower(AccountSession session) async => powerEnabled;

  @override
  Future<bool> setDevicePower(AccountSession session, {required bool enabled}) async {
    powerEnabled = enabled;
    return powerEnabled;
  }

  final pilotLog = <Map<String, dynamic>>[];
  final pilotSubmissions = <String>[];
  var pilotAuto = false;
  var pilotLimit = 0;
  var pilotRecording = false;
  var _pilotJob = 0;

  @override
  Future<Map<String, dynamic>> pilotState(AccountSession session) async {
    return {
      'auto_apply': pilotAuto,
      'browser_automation': false,
      'spend_limit_cents': pilotLimit,
      'recording_opt_in': pilotRecording,
      'cv_saved': false,
      'linkedin_warning':
          "LinkedIn's terms restrict automated applying. JERRY prepares the application and opens it for you to submit. Full auto-submit stays off until you turn it on.",
      'recording_note': "A call is not recorded unless you opt in and the other person agrees.",
      'items': <Map<String, dynamic>>[],
    };
  }

  @override
  Future<Map<String, dynamic>> pilotAct(
    AccountSession session, {
    required String method,
    required String path,
    Map<String, dynamic> body = const {},
  }) async {
    pilotLog.add({'method': method, 'path': path, 'body': body});
    final confirmation = body['confirmation']?.toString() ?? '';
    if (path == '/v1/pilot/auto-apply' && body['enabled'] == true && confirmation != 'AUTO') {
      throw ApiException("LinkedIn's terms restrict automated applying. Type AUTO to turn auto-submit on. Nothing was changed.");
    }
    if (path == '/v1/pilot/auto-apply') {
      pilotAuto = body['enabled'] == true;
      return {'auto_apply': pilotAuto};
    }
    if (path == '/v1/pilot/recording' && body['enabled'] == true && confirmation != 'RECORD') {
      throw ApiException('Type RECORD to allow it. Nothing was changed.');
    }
    if (path == '/v1/pilot/recording') {
      pilotRecording = body['enabled'] == true;
      return {'recording_opt_in': pilotRecording};
    }
    if (path == '/v1/pilot/limit') {
      pilotLimit = (body['cents'] as num?)?.toInt() ?? 0;
      return {'spend_limit_cents': pilotLimit};
    }
    if (path == '/v1/pilot/jobs/search') {
      _pilotJob += 1;
      return {
        'jobs': [
          {'id': 'job-$_pilotJob', 'title': 'Planner', 'payload': {'source': 'linkedin'}},
        ],
      };
    }
    return {'ok': true, 'status': 'draft', 'id': 'item-$_pilotJob'};
  }

  @override
  Future<Map<String, dynamic>> pilotApply(AccountSession session, {required String confirmation, String cv = ''}) async {
    pilotLog.add({'path': '/v1/pilot/applications/apply', 'confirmation': confirmation, 'cv': cv});
    if (confirmation != 'APPLY') {
      throw ApiException('Type APPLY to send this application. Nothing was sent.');
    }
    if (!pilotAuto) {
      return {'status': 'ready_to_open', 'submitted': false};
    }
    pilotSubmissions.add('application');
    return {'status': 'submitted', 'submitted': true};
  }

  @override
  Future<Map<String, dynamic>> pilotBuy(AccountSession session, {required String confirmation}) async {
    pilotLog.add({'path': '/v1/pilot/orders/buy', 'confirmation': confirmation});
    if (confirmation != 'BUY') {
      throw ApiException('Type BUY to place this order. Nothing was bought.');
    }
    if (2500 > pilotLimit) {
      throw ApiException('That total is over the spending limit. Nothing was bought.');
    }
    return {'status': 'purchased'};
  }
}
