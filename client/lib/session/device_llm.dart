import 'dart:convert';

import 'package:http/http.dart' as http;

class LlmToolCall {
  const LlmToolCall({required this.id, required this.name, required this.arguments});

  final String id;
  final String name;
  final Map<String, dynamic> arguments;
}

class LlmTurn {
  const LlmTurn({this.content, this.toolCalls = const []});

  final String? content;
  final List<LlmToolCall> toolCalls;
}

/// Calls an OpenAI-compatible model from this device. The key is an Authorization header.
abstract class DeviceLlm {
  Future<LlmTurn> complete({
    required String baseUrl,
    required String apiKey,
    required String model,
    required List<Map<String, dynamic>> messages,
    List<Map<String, dynamic>>? tools,
  });
}

class ScriptedDeviceLlm implements DeviceLlm {
  ScriptedDeviceLlm(this.turns);

  final List<LlmTurn> turns;
  final List<Map<String, dynamic>> calls = [];

  @override
  Future<LlmTurn> complete({
    required String baseUrl,
    required String apiKey,
    required String model,
    required List<Map<String, dynamic>> messages,
    List<Map<String, dynamic>>? tools,
  }) async {
    calls.add({'base_url': baseUrl, 'api_key': apiKey, 'model': model, 'messages': messages, 'tools': tools});
    if (turns.isEmpty) {
      return const LlmTurn(content: "The language model didn't answer. Check the base URL, model, and API key.");
    }
    return turns.removeAt(0);
  }
}

class HttpDeviceLlm implements DeviceLlm {
  HttpDeviceLlm({http.Client? client}) : _client = client ?? http.Client();

  final http.Client _client;

  @override
  Future<LlmTurn> complete({
    required String baseUrl,
    required String apiKey,
    required String model,
    required List<Map<String, dynamic>> messages,
    List<Map<String, dynamic>>? tools,
  }) async {
    final root = baseUrl.endsWith('/') ? baseUrl.substring(0, baseUrl.length - 1) : baseUrl;
    final uri = Uri.parse('$root/v1/chat/completions');
    final body = <String, dynamic>{
      'model': model,
      'messages': messages,
      'tool_choice': tools == null || tools.isEmpty ? 'none' : 'auto',
      if (tools != null && tools.isNotEmpty) 'tools': tools,
    };
    try {
      final response = await _client.post(
        uri,
        headers: {'Authorization': 'Bearer $apiKey', 'Content-Type': 'application/json'},
        body: jsonEncode(body),
      );
      if (response.statusCode < 200 || response.statusCode >= 300) {
        return const LlmTurn(content: "The language model didn't answer. Check the base URL, model, and API key.");
      }
      final decoded = jsonDecode(response.body);
      if (decoded is! Map) {
        return const LlmTurn(content: "The language model didn't answer. Check the base URL, model, and API key.");
      }
      return parseLlmTurn(Map<String, dynamic>.from(decoded));
    } catch (_) {
      return const LlmTurn(content: "The language model didn't answer. Check the base URL, model, and API key.");
    }
  }
}

LlmTurn parseLlmTurn(Map<String, dynamic> payload) {
  final choices = payload['choices'];
  if (choices is! List || choices.isEmpty || choices.first is! Map) {
    return const LlmTurn(content: "The language model didn't answer. Check the base URL, model, and API key.");
  }
  final message = (choices.first as Map)['message'];
  if (message is! Map) {
    return const LlmTurn();
  }
  final calls = <LlmToolCall>[];
  final rawCalls = message['tool_calls'];
  if (rawCalls is List) {
    for (final item in rawCalls) {
      if (item is! Map) {
        continue;
      }
      final function = item['function'];
      final name = function is Map ? function['name']?.toString() ?? '' : '';
      if (name.isEmpty) {
        continue;
      }
      final rawArgs = function is Map ? function['arguments'] : null;
      var arguments = <String, dynamic>{};
      if (rawArgs is String && rawArgs.isNotEmpty) {
        final parsed = jsonDecode(rawArgs);
        if (parsed is Map) {
          arguments = Map<String, dynamic>.from(parsed);
        }
      } else if (rawArgs is Map) {
        arguments = Map<String, dynamic>.from(rawArgs);
      }
      calls.add(LlmToolCall(id: item['id']?.toString() ?? name, name: name, arguments: arguments));
    }
  }
  final content = message['content'];
  return LlmTurn(content: content is String ? content : null, toolCalls: calls);
}
