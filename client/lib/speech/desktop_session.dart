/// Tray and login-start behavior. Tests use [ScriptedDesktopSession].
abstract class DesktopSession {
  bool get supported;

  bool get tray;

  bool get launchAtLogin;

  bool get windowVisible;

  Future<void> prepare();

  Future<void> setTray(bool enabled);

  Future<void> setLaunchAtLogin(bool enabled);

  Future<void> showWindow();

  Future<void> hideToBackground();

  Future<void> refreshTray({bool paused = false, bool screenOn = false}) async {}
}

class ScriptedDesktopSession implements DesktopSession {
  ScriptedDesktopSession({this.supported = true});

  @override
  final bool supported;

  @override
  var tray = false;

  @override
  var launchAtLogin = false;

  @override
  var windowVisible = true;

  var prepares = 0;

  @override
  Future<void> prepare() async {
    prepares += 1;
  }

  @override
  Future<void> setTray(bool enabled) async {
    tray = supported && enabled;
    if (!tray) {
      windowVisible = true;
    }
  }

  @override
  Future<void> setLaunchAtLogin(bool enabled) async {
    launchAtLogin = supported && enabled;
  }

  @override
  Future<void> showWindow() async {
    windowVisible = true;
  }

  @override
  Future<void> hideToBackground() async {
    if (tray) {
      windowVisible = false;
    }
  }

  var paused = false;
  var screenOn = false;

  @override
  Future<void> refreshTray({bool paused = false, bool screenOn = false}) async {
    this.paused = paused;
    this.screenOn = screenOn;
  }
}
