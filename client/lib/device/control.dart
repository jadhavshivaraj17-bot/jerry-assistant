import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

class DeviceOutcome {
  const DeviceOutcome({required this.ok, required this.message, this.mode = 'done', this.executable, this.arguments = const []});

  final bool ok;
  final String message;
  final String mode;
  final String? executable;
  final List<String> arguments;
}

class DevicePlan {
  const DevicePlan({required this.outcome});

  final DeviceOutcome outcome;

  bool get runs => outcome.ok && outcome.executable != null;
}

/// What the laptop would run. Tests use this without starting a process.
DevicePlan desktopPlan(String platform, String name, Map<String, String> args, {required bool powerEnabled}) {
  if (name == 'shutdown' || name == 'restart') {
    if (!powerEnabled) {
      return const DevicePlan(
        outcome: DeviceOutcome(ok: false, mode: 'disabled', message: 'Shut down and restart stay off until you turn them on in Settings.'),
      );
    }
  }
  final normalized = platform.toLowerCase();
  if ((normalized == 'linux' || normalized == 'macos') && name == 'set_brightness') {
    final which = normalized == 'macos' ? 'macOS does not expose brightness to this app.' : 'Brightness is not available on this Linux session.';
    return DevicePlan(outcome: DeviceOutcome(ok: false, mode: 'unsupported', message: which));
  }
  final rejected = _rejectedArgs(name, args);
  if (rejected != null) {
    return DevicePlan(outcome: DeviceOutcome(ok: false, mode: 'rejected', message: rejected));
  }
  final command = _desktopCommand(normalized, name, args);
  if (command == null) {
    return DevicePlan(outcome: DeviceOutcome(ok: false, mode: 'unsupported', message: 'That control is not available on $normalized.'));
  }
  return DevicePlan(outcome: DeviceOutcome(ok: true, message: command.message, executable: command.executable, arguments: command.arguments));
}

class _Command {
  const _Command({required this.executable, required this.arguments, required this.message});

  final String executable;
  final List<String> arguments;
  final String message;
}

final _appName = RegExp(r'^[A-Za-z0-9][A-Za-z0-9 ._-]{0,80}$');
final _simplePath = RegExp(r'^(?:[A-Za-z0-9/]|[A-Za-z]:[\\/])[A-Za-z0-9 ._:\\/-]{0,259}$');
const _settingsPages = {'general', 'wifi', 'bluetooth', 'display', 'sound'};

String? _rejectedArgs(String name, Map<String, String> args) {
  if (name == 'open_url') {
    final url = (args['url'] ?? '').trim();
    if (!RegExp(r'^https://[A-Za-z0-9._~:/?#\[\]@!$&()*+,;=%-]+$').hasMatch(url)) {
      return 'That address is not allowed.';
    }
  }
  if (name == 'open_app' || name == 'close_app' || name == 'switch_app') {
    final app = (args['name'] ?? '').trim();
    if (!_appName.hasMatch(app)) {
      return 'That app name is not allowed.';
    }
  }
  if (name == 'set_volume' || name == 'set_brightness') {
    final level = int.tryParse((args['level'] ?? '').trim());
    if (level == null || level < 0 || level > 100) {
      return 'Use a level from 0 to 100.';
    }
  }
  if (name == 'open_settings' && !_settingsPages.contains((args['page'] ?? 'general').trim().toLowerCase())) {
    return 'That settings page is not allowed.';
  }
  if ((name == 'set_wifi' || name == 'set_bluetooth') && args['state'] != null && args['state'] != 'on' && args['state'] != 'off') {
    return 'That switch only accepts on or off.';
  }
  if (name == 'open_file' || name == 'reveal_file') {
    final path = (args['path'] ?? '').trim();
    if (!_simplePath.hasMatch(path) || path.contains('..')) {
      return 'That file path is not allowed.';
    }
  }
  return null;
}

String _safe(String value) => value.trim();

String? _filePath(String value) {
  final path = value.trim();
  if (path.isEmpty || path.contains('\n') || path.contains('"') || path.contains("'")) {
    return null;
  }
  return path;
}

String _parent(String path) {
  final slash = path.lastIndexOf('/');
  final back = path.lastIndexOf('\\');
  final cut = slash > back ? slash : back;
  if (cut <= 0) {
    return path;
  }
  return path.substring(0, cut);
}

_Command? _desktopCommand(String platform, String name, Map<String, String> args) {
  final app = _safe(args['name'] ?? args['app'] ?? '');
  final url = _safe(args['url'] ?? '');
  final level = args['level'] ?? '';
  final page = _safe(args['page'] ?? 'general');
  final state = args['state'] == 'off' ? 'off' : 'on';
  final prefs = page == 'wifi' ? 'preference.network' : 'preference';
  final path = _filePath(args['path'] ?? '');
  if (platform == 'macos') {
    return switch (name) {
      'open_url' => _Command(executable: 'open', arguments: [url], message: 'Open the page.'),
      'open_app' || 'switch_app' => _Command(executable: 'open', arguments: ['-a', app], message: 'Open $app.'),
      'close_app' => _Command(executable: 'osascript', arguments: ['-e', 'tell application "' + app + '" to quit'], message: 'Close $app.'),
      'set_volume' => _Command(executable: 'osascript', arguments: ['-e', 'set volume output volume ' + level], message: 'Volume $level.'),
      'mute' => _Command(executable: 'osascript', arguments: ['-e', 'set volume with mute'], message: 'Mute.'),
      'unmute' => _Command(executable: 'osascript', arguments: ['-e', 'set volume without mute'], message: 'Unmute.'),
      'media_play' || 'media_pause' => _Command(
        executable: 'osascript',
        arguments: ['-e', 'tell application "System Events" to keystroke space'],
        message: name,
      ),
      'media_next' => _Command(
        executable: 'osascript',
        arguments: ['-e', 'tell application "System Events" to key code 124 using {command down}'],
        message: name,
      ),
      'lock_screen' => _Command(executable: 'pmset', arguments: ['displaysleepnow'], message: 'Lock.'),
      'screenshot' => _Command(executable: 'screencapture', arguments: ['-x', 'jerry-screen.png'], message: 'Screenshot.'),
      'open_settings' => _Command(
        executable: 'open',
        arguments: ['x-apple.systempreferences:com.apple.' + prefs],
        message: 'Open $page settings.',
      ),
      'set_wifi' => _Command(executable: 'networksetup', arguments: ['-setairportpower', 'en0', state], message: 'Wi-Fi $state.'),
      'set_bluetooth' => _Command(executable: 'blueutil', arguments: ['--power', state == 'on' ? '1' : '0'], message: 'Bluetooth $state.'),
      'shutdown' => _Command(executable: 'osascript', arguments: ['-e', 'tell app "System Events" to shut down'], message: 'Shut down.'),
      'restart' => _Command(executable: 'osascript', arguments: ['-e', 'tell app "System Events" to restart'], message: 'Restart.'),
      'open_file' => path == null ? null : _Command(executable: 'open', arguments: [path], message: 'Open the file.'),
      'reveal_file' => path == null ? null : _Command(executable: 'open', arguments: ['-R', path], message: 'Reveal the file.'),
      _ => null,
    };
  }
  if (platform == 'windows') {
    return switch (name) {
      'open_url' => _Command(executable: 'powershell', arguments: ['-Command', 'Start-Process "' + url + '"'], message: 'Open the page.'),
      'open_app' || 'switch_app' => _Command(executable: 'powershell', arguments: ['-Command', 'Start-Process "' + app + '"'], message: 'Open $app.'),
      'close_app' => _Command(executable: 'powershell', arguments: ['-Command', 'Stop-Process -Name "' + app + '" -ErrorAction SilentlyContinue'], message: 'Close $app.'),
      'set_volume' => _Command(executable: 'powershell', arguments: ['-Command', _windowsAudio('Set', level)], message: 'Volume $level.'),
      'mute' => _Command(executable: 'powershell', arguments: ['-Command', _windowsAudio('Mute', '1')], message: 'Mute.'),
      'unmute' => _Command(executable: 'powershell', arguments: ['-Command', _windowsAudio('Mute', '0')], message: 'Unmute.'),
      'set_brightness' => _Command(
        executable: 'powershell',
        arguments: ['-Command', '(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods).WmiSetBrightness(1,' + level + ')'],
        message: 'Brightness $level.',
      ),
      'media_play' || 'media_pause' => _Command(executable: 'powershell', arguments: ['-Command', _windowsMedia(0xB3)], message: name),
      'media_next' => _Command(executable: 'powershell', arguments: ['-Command', _windowsMedia(0xB0)], message: name),
      'lock_screen' => _Command(executable: 'rundll32.exe', arguments: ['user32.dll,LockWorkStation'], message: 'Lock.'),
      'screenshot' => _Command(executable: 'powershell', arguments: ['-Command', _windowsShot], message: 'Screenshot.'),
      'open_settings' => _Command(executable: 'powershell', arguments: ['-Command', 'Start-Process "ms-settings:' + page + '"'], message: 'Open $page settings.'),
      'set_wifi' => _Command(executable: 'powershell', arguments: ['-Command', 'Start-Process "ms-settings:network-wifi"'], message: 'Wi-Fi settings.'),
      'set_bluetooth' => _Command(executable: 'powershell', arguments: ['-Command', 'Start-Process "ms-settings:bluetooth"'], message: 'Bluetooth settings.'),
      'shutdown' => _Command(executable: 'shutdown', arguments: ['/s', '/t', '0'], message: 'Shut down.'),
      'restart' => _Command(executable: 'shutdown', arguments: ['/r', '/t', '0'], message: 'Restart.'),
      'open_file' => path == null ? null : _Command(executable: 'powershell', arguments: ['-Command', 'Start-Process "' + path + '"'], message: 'Open the file.'),
      'reveal_file' => path == null ? null : _Command(executable: 'explorer.exe', arguments: ['/select,$path'], message: 'Reveal the file.'),
      _ => null,
    };
  }
  if (platform == 'linux') {
    return switch (name) {
      'open_url' => _Command(executable: 'xdg-open', arguments: [url], message: 'Open the page.'),
      'open_app' || 'switch_app' => _Command(executable: 'gtk-launch', arguments: [app], message: 'Open $app.'),
      'close_app' => _Command(executable: 'wmctrl', arguments: ['-c', app], message: 'Close $app.'),
      'set_volume' => _Command(executable: 'pactl', arguments: ['set-sink-volume', '@DEFAULT_SINK@', "$level%"], message: 'Volume $level.'),
      'mute' || 'unmute' => _Command(
        executable: 'pactl',
        arguments: ['set-sink-mute', '@DEFAULT_SINK@', name == 'mute' ? '1' : '0'],
        message: name,
      ),
      'media_play' => _Command(executable: 'playerctl', arguments: ['play'], message: name),
      'media_pause' => _Command(executable: 'playerctl', arguments: ['pause'], message: name),
      'media_next' => _Command(executable: 'playerctl', arguments: ['next'], message: name),
      'lock_screen' => _Command(executable: 'loginctl', arguments: ['lock-session'], message: 'Lock.'),
      'screenshot' => _Command(executable: 'gnome-screenshot', arguments: ['-f', 'jerry-screen.png'], message: 'Screenshot.'),
      'open_settings' => _Command(executable: 'xdg-open', arguments: ["settings://$page"], message: 'Open $page settings.'),
      'set_wifi' => _Command(executable: 'nmcli', arguments: ['radio', 'wifi', state], message: 'Wi-Fi $state.'),
      'set_bluetooth' => _Command(executable: 'rfkill', arguments: [state == 'on' ? 'unblock' : 'block', 'bluetooth'], message: 'Bluetooth $state.'),
      'shutdown' => _Command(executable: 'systemctl', arguments: ['poweroff'], message: 'Shut down.'),
      'restart' => _Command(executable: 'systemctl', arguments: ['reboot'], message: 'Restart.'),
      'open_file' => path == null ? null : _Command(executable: 'xdg-open', arguments: [path], message: 'Open the file.'),
      'reveal_file' => path == null
          ? null
          : _Command(executable: 'xdg-open', arguments: [_parent(path)], message: 'Reveal the file.'),
      _ => null,
    };
  }
  return null;
}

const _windowsShot = r'''
Add-Type -AssemblyName System.Windows.Forms,System.Drawing
$bounds = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$bitmap = New-Object System.Drawing.Bitmap $bounds.Width, $bounds.Height
$graphics = [System.Drawing.Graphics]::FromImage($bitmap)
$graphics.CopyFromScreen($bounds.Location, [System.Drawing.Point]::Empty, $bounds.Size)
$path = Join-Path $env:USERPROFILE "jerry-screen.png"
$bitmap.Save($path)
''';

String _windowsMedia(int virtualKey) {
  return '''
Add-Type -TypeDefinition "using System; using System.Runtime.InteropServices; public class JerryMedia { [DllImport(\\"user32.dll\\")] public static extern void keybd_event(byte bVk, byte bScan, uint dwFlags, UIntPtr dwExtraInfo); public static void Tap(byte key) { keybd_event(key, 0, 0, UIntPtr.Zero); keybd_event(key, 0, 2, UIntPtr.Zero); } }"
[JerryMedia]::Tap($virtualKey)
''';
}

String _windowsAudio(String action, String level) {
  final call = action == 'Mute' ? '[JerryAudio]::Mute(${level == '1' ? r'$true' : r'$false'})' : '[JerryAudio]::Set(${int.tryParse(level) ?? 0} / 100.0)';
  return '''
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
[Guid("5CDF2C82-841E-4546-9722-0CF74078229A"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IAudioEndpointVolume {
  int RegisterControlChangeNotify(IntPtr p);
  int UnregisterControlChangeNotify(IntPtr p);
  int GetChannelCount(out int count);
  int SetMasterVolumeLevel(float level, Guid ctx);
  int SetMasterVolumeLevelScalar(float level, Guid ctx);
  int GetMasterVolumeLevel(out float level);
  int GetMasterVolumeLevelScalar(out float level);
  int SetChannelVolumeLevel(int channel, float level, Guid ctx);
  int SetChannelVolumeLevelScalar(int channel, float level, Guid ctx);
  int GetChannelVolumeLevel(int channel, out float level);
  int GetChannelVolumeLevelScalar(int channel, out float level);
  int SetMute([MarshalAs(UnmanagedType.Bool)] bool mute, Guid ctx);
  int GetMute(out bool mute);
}
[Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IMMDevice { int Activate(ref Guid id, int clsCtx, IntPtr activationParams, [MarshalAs(UnmanagedType.IUnknown)] out object iface); }
[Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IMMDeviceEnumerator { int unused(); int GetDefaultAudioEndpoint(int dataFlow, int role, out IMMDevice endpoint); }
[ComImport, Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")] class MMDeviceEnumeratorComObject { }
public class JerryAudio {
  static IAudioEndpointVolume Vol() {
    var enumerator = (IMMDeviceEnumerator)(new MMDeviceEnumeratorComObject());
    IMMDevice dev;
    Marshal.ThrowExceptionForHR(enumerator.GetDefaultAudioEndpoint(0, 1, out dev));
    object iface;
    var iid = typeof(IAudioEndpointVolume).GUID;
    Marshal.ThrowExceptionForHR(dev.Activate(ref iid, 23, IntPtr.Zero, out iface));
    return (IAudioEndpointVolume)iface;
  }
  public static void Set(float level) { Marshal.ThrowExceptionForHR(Vol().SetMasterVolumeLevelScalar(level, Guid.Empty)); }
  public static void Mute(bool mute) { Marshal.ThrowExceptionForHR(Vol().SetMute(mute, Guid.Empty)); }
}
"@
$call
''';
}

/// Android Wi-Fi and Bluetooth open a settings panel. Direct toggles stay restricted.
DeviceOutcome androidPlan(String name, Map<String, String> args) {
  if (name == 'set_wifi' || name == 'phone_wifi' || (name == 'open_settings' && args['page'] == 'wifi')) {
    return const DeviceOutcome(ok: true, mode: 'settings', message: 'Opening Wi-Fi settings. Android does not allow a direct toggle.');
  }
  if (name == 'set_bluetooth' || name == 'phone_bluetooth' || (name == 'open_settings' && args['page'] == 'bluetooth')) {
    return const DeviceOutcome(ok: true, mode: 'settings', message: 'Opening Bluetooth settings. Android does not allow a direct toggle.');
  }
  if (name == 'shutdown' || name == 'restart') {
    return const DeviceOutcome(ok: false, mode: 'unsupported', message: 'Shut down and restart are laptop controls.');
  }
  return DeviceOutcome(ok: true, message: 'Run $name on Android.', mode: 'done');
}

abstract class CommandRunner {
  Future<int> run(String executable, List<String> arguments);
}

class ScriptedRunner implements CommandRunner {
  final List<({String executable, List<String> arguments})> calls = [];
  var code = 0;

  @override
  Future<int> run(String executable, List<String> arguments) async {
    calls.add((executable: executable, arguments: arguments));
    return code;
  }
}

abstract class DeviceControl {
  DeviceControl({this.powerEnabled = false});

  bool powerEnabled;

  Future<DeviceOutcome> perform(String name, Map<String, String> args);
}

class DesktopDeviceControl extends DeviceControl {
  DesktopDeviceControl({required this.platform, required this.runner, super.powerEnabled});

  final String platform;
  final CommandRunner runner;

  @override
  Future<DeviceOutcome> perform(String name, Map<String, String> args) async {
    final plan = desktopPlan(platform, name, args, powerEnabled: powerEnabled);
    if (!plan.runs) {
      return plan.outcome;
    }
    final code = await runner.run(plan.outcome.executable!, plan.outcome.arguments);
    if (code != 0) {
      return DeviceOutcome(ok: false, mode: 'unsupported', message: 'The system did not run $name.');
    }
    return plan.outcome;
  }
}

class ScriptedDevice extends DeviceControl {
  ScriptedDevice({super.powerEnabled});

  final List<({String name, Map<String, String> args})> calls = [];

  @override
  Future<DeviceOutcome> perform(String name, Map<String, String> args) async {
    calls.add((name: name, args: args));
    if ((name == 'shutdown' || name == 'restart') && !powerEnabled) {
      return const DeviceOutcome(ok: false, mode: 'disabled', message: 'Shut down and restart stay off until you turn them on in Settings.');
    }
    return DeviceOutcome(ok: true, message: 'Ran $name.');
  }
}

abstract class PhoneControls {
  Future<DeviceOutcome> perform(String name, Map<String, String> args);
}

class ScriptedPhone implements PhoneControls {
  final List<({String name, Map<String, String> args})> calls = [];

  @override
  Future<DeviceOutcome> perform(String name, Map<String, String> args) async {
    calls.add((name: name, args: args));
    return androidPlan(name, args);
  }
}

class ChannelPhone implements PhoneControls {
  @override
  Future<DeviceOutcome> perform(String name, Map<String, String> args) {
    return PlatformDeviceChannel().android(name, args);
  }
}

PhoneControls? phoneControlsForPlatform() {
  if (kIsWeb || defaultTargetPlatform != TargetPlatform.android) {
    return null;
  }
  return ChannelPhone();
}

Future<void> applyPhoneTools(List<Map<String, dynamic>> tools, PhoneControls? phone) async {
  if (phone == null) {
    return;
  }
  for (final tool in tools) {
    final toolName = tool['name']?.toString() ?? '';
    if (tool['status'] != 'needs_device' || !toolName.startsWith('phone_')) {
      continue;
    }
    final action = tool['action']?.toString() ?? '';
    if (action.isEmpty) {
      continue;
    }
    final args = <String, String>{
      if (tool['app'] != null) 'name': '${tool['app']}',
      if (tool['level'] != null) 'level': '${tool['level']}',
      if (tool['state'] != null) 'state': '${tool['state']}',
      if (tool['page'] != null) 'page': '${tool['page']}',
      if (tool['kind'] != null) 'kind': '${tool['kind']}',
      if (tool['query'] != null) 'query': '${tool['query']}',
    };
    await phone.perform(action, args);
  }
}

class PlatformDeviceChannel {
  static const channel = MethodChannel('jerry/device');

  Future<DeviceOutcome> android(String name, Map<String, String> args) async {
    final planned = androidPlan(name, args);
    if (!kIsWeb && defaultTargetPlatform == TargetPlatform.android) {
      try {
        await channel.invokeMethod<void>(planned.mode == 'settings' ? 'openSettings' : 'deviceControl', {
          'name': name,
          'page': args['page'],
          'level': args['level'],
          'state': args['state'],
          'app': args['name'],
        });
      } catch (_) {
        return DeviceOutcome(ok: false, mode: 'unsupported', message: 'This phone could not run $name.');
      }
    }
    return planned;
  }
}
