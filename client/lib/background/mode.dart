/// Opt-in background listening. Off until the person turns it on.
class BackgroundMode {
  var active = false;
  var paused = false;
  var startOnBoot = false;
  var batteryPromptShown = false;

  static const notice = 'Jerry is active in the background';
  static const pausedNotice = 'Jerry is paused';
  static const stoppedNotice = 'Jerry is not running in the background';
  static const hotkey = 'Ctrl+Alt+J';

  String get status {
    if (!active) {
      return stoppedNotice;
    }
    if (paused) {
      return pausedNotice;
    }
    return notice;
  }

  bool get listening => active && !paused;

  void start() {
    active = true;
    paused = false;
  }

  void pause() {
    if (active) {
      paused = true;
    }
  }

  void resume() {
    if (active) {
      paused = false;
    }
  }

  void togglePause() {
    if (!active) {
      start();
      return;
    }
    paused = !paused;
  }

  void stop() {
    active = false;
    paused = false;
  }

  void setStartOnBoot(bool enabled) {
    startOnBoot = enabled;
  }

  void markBatteryPrompt() {
    batteryPromptShown = true;
  }
}

class TrayItem {
  const TrayItem(this.key, this.label);

  final String key;
  final String label;
}

/// Tray menu for the laptop. Closing the window hides Jerry when the tray is on.
List<TrayItem> trayMenu({required bool paused, required bool screenOn}) {
  return [
    const TrayItem('show', 'Open Jerry'),
    TrayItem('listen', paused ? 'Resume Listening' : 'Pause Listening'),
    TrayItem('screen', screenOn ? 'Screen Control is on' : 'Screen Control'),
    const TrayItem('quit', 'Quit'),
  ];
}
