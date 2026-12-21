import 'dart:async';
import 'dart:io';

import 'package:flutter/services.dart';
import 'package:flutter/widgets.dart';
import 'package:tray_manager/tray_manager.dart';
import 'package:window_manager/window_manager.dart';

import '../background/mode.dart';
import 'desktop_session.dart';
import 'relay_voice.dart';

DesktopSession createDesktopSession() {
  if (Platform.isWindows || Platform.isMacOS) {
    return PluginDesktopSession();
  }
  return ScriptedDesktopSession(supported: false);
}

class PluginDesktopSession extends DesktopSession with WindowListener, TrayListener {
  var _tray = false;
  var _launch = false;
  var _visible = true;
  var _ready = false;

  @override
  bool get supported => Platform.isWindows || Platform.isMacOS;

  @override
  bool get tray => _tray;

  @override
  bool get launchAtLogin => _launch;

  @override
  bool get windowVisible => _visible;

  @override
  Future<void> prepare() async {
    if (!supported || _ready) {
      return;
    }
    WidgetsFlutterBinding.ensureInitialized();
    await windowManager.ensureInitialized();
    windowManager.addListener(this);
    trayManager.addListener(this);
    _ready = true;
  }

  @override
  Future<void> setTray(bool enabled) async {
    if (!supported) {
      return;
    }
    await prepare();
    _tray = enabled;
    if (!enabled) {
      await windowManager.setPreventClose(false);
      await trayManager.destroy();
      _visible = true;
      return;
    }
    await windowManager.setPreventClose(true);
    final icon = await _iconFile();
    if (icon != null) {
      await trayManager.setIcon(icon);
    }
    await trayManager.setToolTip('JERRY');
    await _applyMenu();
  }

  var _paused = false;
  var _screenOn = false;

  @override
  Future<void> refreshTray({bool paused = false, bool screenOn = false}) async {
    _paused = paused;
    _screenOn = screenOn;
    if (_tray) {
      await _applyMenu();
    }
  }

  Future<void> _applyMenu() async {
    await trayManager.setContextMenu(
      Menu(
        items: [
          for (final item in trayMenu(paused: _paused, screenOn: _screenOn))
            MenuItem(key: item.key, label: item.label),
        ],
      ),
    );
  }

  @override
  Future<void> setLaunchAtLogin(bool enabled) async {
    if (!supported) {
      return;
    }
    await prepare();
    _launch = enabled;
    final exe = Platform.resolvedExecutable;
    if (Platform.isWindows) {
      final key = r'HKCU\Software\Microsoft\Windows\CurrentVersion\Run';
      if (enabled) {
        await Process.run('reg', ['add', key, '/v', 'JERRY', '/t', 'REG_SZ', '/d', exe, '/f']);
      } else {
        await Process.run('reg', ['delete', key, '/v', 'JERRY', '/f']);
      }
      return;
    }
    if (Platform.isMacOS) {
      final script = enabled
          ? 'tell application "System Events" to make login item at end with properties {path:"$exe", hidden:false}'
          : 'tell application "System Events" to delete login item "jerry"';
      await Process.run('osascript', ['-e', script]);
    }
  }

  @override
  Future<void> showWindow() async {
    if (!supported) {
      _visible = true;
      return;
    }
    await prepare();
    await windowManager.restore();
    await windowManager.show();
    await windowManager.focus();
    _visible = true;
  }

  @override
  Future<void> hideToBackground() async {
    if (!_tray || !supported) {
      return;
    }
    await windowManager.hide();
    _visible = false;
  }

  @override
  void onWindowClose() {
    if (_tray) {
      hideToBackground();
      return;
    }
    unawaited(RelayHost.stopActive());
    windowManager.destroy();
  }

  @override
  void onTrayIconMouseDown() {
    showWindow();
  }

  @override
  void onTrayMenuItemClick(MenuItem menuItem) {
    if (menuItem.key == 'quit') {
      _tray = false;
      unawaited(RelayHost.stopActive());
      windowManager.setPreventClose(false);
      windowManager.destroy();
      return;
    }
    if (menuItem.key == 'listen') {
      _paused = !_paused;
      _applyMenu();
      return;
    }
    if (menuItem.key == 'screen') {
      _screenOn = !_screenOn;
      _applyMenu();
      return;
    }
    showWindow();
  }

  Future<String?> _iconFile() async {
    try {
      final name = Platform.isWindows ? 'assets/tray.ico' : 'assets/tray.png';
      final data = await rootBundle.load(name);
      final dir = Directory(File(Platform.resolvedExecutable).parent.path);
      final file = File('${dir.path}${Platform.pathSeparator}${Platform.isWindows ? 'tray.ico' : 'tray.png'}');
      await file.writeAsBytes(data.buffer.asUint8List(data.offsetInBytes, data.lengthInBytes), flush: true);
      return file.path;
    } catch (_) {
      return null;
    }
  }
}
