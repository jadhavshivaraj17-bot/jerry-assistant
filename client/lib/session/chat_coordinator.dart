import '../api/jerry_api.dart';
import '../security/guards.dart';
import '../device/control.dart';
import '../files/catalog.dart';
import '../schedule/engines.dart';
import '../studio/live.dart';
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
    this.transport,
  }) : deviceLlm = deviceLlm ?? HttpDeviceLlm();

  final JerryApi api;
  final DeviceLlm deviceLlm;
  final LocalNotifier? notifier;
  final AlarmScheduler? alarms;
  final DeviceCalendar? calendar;
  final PhoneControls? phone;
  final FileCatalog? files;
  final String? timezone;
  final LiveTransport? transport;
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
    List<ProviderConfig> localProviders = const [],
    List<SearchConfig> search = const [],
    List<String> videoOrder = const [],
    String? imageBase64,
  }) async {
    final finances = financialRefusal(text);
    if (finances != null) {
      return finances;
    }
    if (studioUtterance(text)) {
      final result = await api.studioAsk(
        session,
        text: text,
        online: online,
        targetDeviceId: targetDeviceId,
        providers: [for (final row in localProviders) row.public],
        videoOrder: videoOrder,
      );
      return _finishStudio(result, localProviders: localProviders, search: search, videoOrder: videoOrder, imageBase64: imageBase64);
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
    if (localProviders.isNotEmpty) {
      final first = await completeWithFallback(
        task: 'chat',
        providers: localProviders,
        messages: prepared.messages,
        tools: prepared.tools,
        transport: transport ?? PackageHttpTransport(),
        imageBase64: imageBase64,
      );
      var spoken = first.text;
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
        final second = await completeWithFallback(
          task: 'chat',
          providers: localProviders,
          messages: [...prepared.messages, ...round.messages],
          transport: transport ?? PackageHttpTransport(),
        );
        spoken = second.text;
      }
      final finished = await api.finishChat(session, text: spoken, tools: tools);
      _remember(tools);
      return _withPhoneSearch(finished.reply, tools);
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

  Future<String> _finishStudio(
    Map<String, dynamic> result, {
    required List<ProviderConfig> localProviders,
    required List<SearchConfig> search,
    required List<String> videoOrder,
    String? imageBase64,
  }) async {
    final tools = result['tools'];
    if (tools is List && tools.isNotEmpty && tools.first is Map && (tools.first as Map)['status'] == 'needs_device') {
      return runDevicePlan(
        tool: Map<String, dynamic>.from(tools.first as Map),
        providers: localProviders,
        search: search,
        transport: transport ?? PackageHttpTransport(),
        videoOrder: videoOrder,
        imageBase64: imageBase64,
      );
    }
    return result['reply']?.toString() ?? '';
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
