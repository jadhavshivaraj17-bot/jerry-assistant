/// Direct laptop sentences. The wording matches the server parser, including the trailing period.
({String name, Map<String, String> args})? parseDirectCommand(String utterance) {
  final text = utterance.trim();
  final settings = RegExp(r'^open (wifi|bluetooth|display|sound|general) settings on my laptop\.?$', caseSensitive: false).firstMatch(text);
  if (settings != null) {
    return (name: 'open_settings', args: {'page': settings.group(1)!.toLowerCase()});
  }
  final wifi = RegExp(r'^(enable|disable) wi-fi on my laptop\.?$', caseSensitive: false).firstMatch(text);
  if (wifi != null) {
    return (name: 'set_wifi', args: {'state': wifi.group(1)!.toLowerCase() == 'enable' ? 'on' : 'off'});
  }
  final bluetooth = RegExp(r'^(enable|disable) bluetooth on my laptop\.?$', caseSensitive: false).firstMatch(text);
  if (bluetooth != null) {
    return (name: 'set_bluetooth', args: {'state': bluetooth.group(1)!.toLowerCase() == 'enable' ? 'on' : 'off'});
  }
  const app = r'[A-Za-z0-9][A-Za-z0-9 ._-]{0,40}';
  final closed = RegExp('^close ($app) on my laptop\\.?\$', caseSensitive: false).firstMatch(text);
  if (closed != null) {
    return (name: 'close_app', args: {'name': closed.group(1)!.trim()});
  }
  final switched = RegExp('^switch to ($app) on my laptop\\.?\$', caseSensitive: false).firstMatch(text);
  if (switched != null) {
    return (name: 'switch_app', args: {'name': switched.group(1)!.trim()});
  }
  final volume = RegExp(r'^set the volume to (\d{1,3}) on my laptop\.?$', caseSensitive: false).firstMatch(text);
  final volumeLevel = volume == null ? null : _percent(volume.group(1)!);
  if (volumeLevel != null) {
    return (name: 'set_volume', args: {'level': volumeLevel});
  }
  if (RegExp(r'^mute my laptop\.?$', caseSensitive: false).hasMatch(text)) {
    return (name: 'mute', args: {});
  }
  if (RegExp(r'^unmute my laptop\.?$', caseSensitive: false).hasMatch(text)) {
    return (name: 'unmute', args: {});
  }
  final bright = RegExp(r'^set the brightness to (\d{1,3}) on my laptop\.?$', caseSensitive: false).firstMatch(text);
  final brightLevel = bright == null ? null : _percent(bright.group(1)!);
  if (brightLevel != null) {
    return (name: 'set_brightness', args: {'level': brightLevel});
  }
  if (RegExp(r'^play on my laptop\.?$', caseSensitive: false).hasMatch(text)) {
    return (name: 'media_play', args: {});
  }
  if (RegExp(r'^pause on my laptop\.?$', caseSensitive: false).hasMatch(text)) {
    return (name: 'media_pause', args: {});
  }
  if (RegExp(r'^next track on my laptop\.?$', caseSensitive: false).hasMatch(text)) {
    return (name: 'media_next', args: {});
  }
  if (RegExp(r'^lock my laptop\.?$', caseSensitive: false).hasMatch(text)) {
    return (name: 'lock_screen', args: {});
  }
  if (RegExp(r'^take a screenshot on my laptop\.?$', caseSensitive: false).hasMatch(text)) {
    return (name: 'screenshot', args: {});
  }
  if (RegExp(r'^shut down my laptop\.?$', caseSensitive: false).hasMatch(text)) {
    return (name: 'shutdown', args: {});
  }
  if (RegExp(r'^restart my laptop\.?$', caseSensitive: false).hasMatch(text)) {
    return (name: 'restart', args: {});
  }
  const file = r'[A-Za-z0-9][A-Za-z0-9 ._-]{0,80}';
  const folder = r'[A-Za-z0-9][A-Za-z0-9 ._-]{0,40}';
  final inside = RegExp('^search inside files for ($file) on my laptop\\.?\$', caseSensitive: false).firstMatch(text);
  if (inside != null) {
    return (name: 'search_files', args: {'kind': 'content', 'query': inside.group(1)!.trim()});
  }
  final typed = RegExp(r'^search for (pdf|docx|xlsx|txt|png|jpg) files on my laptop\.?$', caseSensitive: false).firstMatch(text);
  if (typed != null) {
    return (name: 'search_files', args: {'kind': 'type', 'query': typed.group(1)!.toLowerCase()});
  }
  final named = RegExp('^search for ($file) on my laptop\\.?\$', caseSensitive: false).firstMatch(text);
  if (named != null) {
    return (name: 'search_files', args: {'kind': 'name', 'query': named.group(1)!.trim()});
  }
  if (RegExp(r'^show recent files on my laptop\.?$', caseSensitive: false).hasMatch(text)) {
    return (name: 'search_files', args: {'kind': 'recent', 'query': ''});
  }
  final openedFile = RegExp('^open the file ($file) on my laptop\\.?\$', caseSensitive: false).firstMatch(text);
  if (openedFile != null) {
    return (name: 'open_file', args: {'name': openedFile.group(1)!.trim()});
  }
  final revealed = RegExp('^reveal ($file) on my laptop\\.?\$', caseSensitive: false).firstMatch(text);
  if (revealed != null) {
    return (name: 'reveal_file', args: {'name': revealed.group(1)!.trim()});
  }
  if (RegExp(r"^what(?:'s| is) running on my laptop\.?$", caseSensitive: false).hasMatch(text)) {
    return (name: 'list_running', args: {});
  }
  if (RegExp(r'^battery status on my laptop\.?$', caseSensitive: false).hasMatch(text)) {
    return (name: 'battery_status', args: {});
  }
  final copied = RegExp('^copy ($file) to my other laptop\\.?\$', caseSensitive: false).firstMatch(text);
  if (copied != null) {
    return (name: 'copy_file', args: {'name': copied.group(1)!.trim()});
  }
  final created = RegExp('^create a folder named ($folder) on my laptop\\.?\$', caseSensitive: false).firstMatch(text);
  if (created != null) {
    return (name: 'create_folder', args: {'name': created.group(1)!.trim()});
  }
  final moved = RegExp('^move ($file) to ($folder) on my laptop\\.?\$', caseSensitive: false).firstMatch(text);
  if (moved != null) {
    return (name: 'move_file', args: {'name': moved.group(1)!.trim(), 'folder': moved.group(2)!.trim()});
  }
  final renamed = RegExp('^rename ($file) to ($file) on my laptop\\.?\$', caseSensitive: false).firstMatch(text);
  if (renamed != null) {
    return (name: 'rename_file', args: {'name': renamed.group(1)!.trim(), 'to': renamed.group(2)!.trim()});
  }
  if (RegExp(r'^show me a screenshot of my laptop\.?$', caseSensitive: false).hasMatch(text)) {
    return (name: 'show_screenshot', args: {});
  }
  final openApp = RegExp(r'^open ([a-zA-Z0-9][a-zA-Z0-9 ._-]{0,40}) on my laptop\.?$', caseSensitive: false).firstMatch(text);
  if (openApp != null) {
    return (name: 'open_app', args: {'name': openApp.group(1)!.trim()});
  }
  final openUrl = RegExp(r'^open (https?://\S+) on my laptop\.?$', caseSensitive: false).firstMatch(text);
  if (openUrl != null) {
    return (name: 'open_url', args: {'url': openUrl.group(1)!.trim()});
  }
  final find = RegExp(r'^find (?:the file )?([a-zA-Z0-9][a-zA-Z0-9 ._-]{0,80}) on my laptop\.?$', caseSensitive: false).firstMatch(text);
  if (find != null) {
    return (name: 'find_file', args: {'name': find.group(1)!.trim()});
  }
  final send = RegExp(r'^send ([a-zA-Z0-9][a-zA-Z0-9 ._-]{0,80}) to my phone\.?$', caseSensitive: false).firstMatch(text);
  if (send != null) {
    return (name: 'send_file', args: {'name': send.group(1)!.trim()});
  }
  final email = RegExp(
    r'^email ([a-zA-Z0-9][a-zA-Z0-9 ._-]{0,80}) to ([^@\s]+@[^@\s]+\.[^@\s]+) on my laptop\.?$',
    caseSensitive: false,
  ).firstMatch(text);
  if (email != null) {
    return (name: 'email_file', args: {'name': email.group(1)!.trim(), 'to': email.group(2)!.trim()});
  }
  return null;
}

String? _percent(String raw) {
  final value = int.tryParse(raw);
  if (value == null || value > 100) {
    return null;
  }
  return '$value';
}

const localDeviceCommands = {
  'open_app',
  'close_app',
  'switch_app',
  'set_volume',
  'mute',
  'unmute',
  'set_brightness',
  'media_play',
  'media_pause',
  'media_next',
  'lock_screen',
  'screenshot',
  'open_settings',
  'set_wifi',
  'set_bluetooth',
  'shutdown',
  'restart',
};
