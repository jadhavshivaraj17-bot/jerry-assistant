import '../api/jerry_api.dart';
import '../device/control.dart';
import '../files/catalog.dart';
import '../schedule/engines.dart';
import '../studio/router.dart';
import 'device_llm.dart';
import 'token_store.dart';

const routeRequired =
    'Choose on this device or through the relay in Settings. Nothing is selected until you do, and the key stays here unless you pick the relay.';

/// Sends a chat turn. The device path never puts the API key in a JERRY request.
class ChatCoordinator {
  ChatCoordinator({
    required this.api,
    DeviceLlm? deviceLlm,
    this.notifier,
    this.alarms,
    this.calendar,
    this.phone,
    this.files,
    this.timezone,
  }) : deviceLlm = deviceLlm ?? HttpDeviceLlm();

  final JerryApi api;
  final DeviceLlm deviceLlm;
  final LocalNotifier? notifier;
  final AlarmScheduler? alarms;
  final DeviceCalendar? calendar;
  final PhoneControls? phone;
  final FileCatalog? files;
  final String? timezone;
  final List<Map<String, dynamic>> pendingDrafts = [];

  void _remember(List<Map<String, dynamic>> tools) {
    pendingDrafts
      ..clear()
      ..addAll(tools.where((item) => item['status'] == 'needs_confirmation'));
  }

  Future<void> _apply(List<Map<String, dynamic>> tools) async {
    await applyScheduleTools(tools, notifier: notifier, alarms: alarms, calendar: calendar);
    await applyPhoneTools(tools, phone);
  }

  Future<String> send(
    AccountSession session, {
    required String text,
    ModelChoice? model,
    String? targetDeviceId,
    bool online = true,
    List<Map<String, dynamic>> providers = const [],
  }) async {
    if (studioUtterance(text)) {
      final result = await api.studioAsk(
        session,
        text: text,
        online: online,
        targetDeviceId: targetDeviceId,
        providers: providers,
      );
      return result['reply']?.toString() ?? '';
    }
    if (!online) {
      final result = await api.studioAsk(session, text: text, online: false, targetDeviceId: targetDeviceId);
      return result['reply']?.toString() ?? '';
    }
    if (model == null || !model.connected) {
      final reply = await api.sendChat(session, text: text, targetDeviceId: targetDeviceId, timezone: timezone);
      await _apply(reply.tools);
      _remember(reply.tools);
      return _withPhoneSearch(reply.reply, reply.tools);
    }
    if (model.route == 'relay') {
      final reply = await api.sendChat(
        session,
        text: text,
        model: model.relayBody,
        targetDeviceId: targetDeviceId,
        timezone: timezone,
      );
      await _apply(reply.tools);
      _remember(reply.tools);
      return _withPhoneSearch(reply.reply, reply.tools);
    }
    if (model.route != 'device') {
      return routeRequired;
    }
    final prepared = await api.prepareChat(session, text: text);
    if (!prepared.ready) {
      return prepared.reply ?? '';
    }
    final first = await deviceLlm.complete(
      baseUrl: model.baseUrl,
      apiKey: model.apiKey,
      model: model.model,
      messages: prepared.messages,
      tools: prepared.tools,
    );
    var spoken = first.content ?? '';
    var tools = const <Map<String, dynamic>>[];
    if (first.toolCalls.isNotEmpty) {
      final round = await api.runChatTools(
        session,
        calls: [
          for (final call in first.toolCalls) {'id': call.id, 'name': call.name, 'arguments': call.arguments},
        ],
        targetDeviceId: targetDeviceId,
      );
      tools = round.tools;
      await _apply(tools);
      final second = await deviceLlm.complete(
        baseUrl: model.baseUrl,
        apiKey: model.apiKey,
        model: model.model,
        messages: [...prepared.messages, ...round.messages],
      );
      spoken = second.content ?? '';
    }
    final finished = await api.finishChat(session, text: spoken, tools: tools);
    _remember(tools);
    return _withPhoneSearch(finished.reply, tools);
  }

  String _withPhoneSearch(String reply, List<Map<String, dynamic>> tools) {
    final catalog = files;
    if (catalog == null) {
      return reply;
    }
    for (final tool in tools) {
      if (tool['name'] == 'phone_search_files' && tool['status'] == 'needs_device') {
        final described = describeFiles(catalog.search('${tool['kind'] ?? 'name'}', '${tool['query'] ?? ''}'));
        return '$reply $described'.trim();
      }
    }
    return reply;
  }
}
