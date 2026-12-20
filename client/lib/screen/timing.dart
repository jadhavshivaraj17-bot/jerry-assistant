/// Local-only timing for screen actions. Nothing is uploaded.
class ScreenTimingLog {
  final List<Map<String, Object>> entries = [];

  void record(String action, int elapsedMs) {
    entries.add({'action': action, 'ms': elapsedMs});
    if (entries.length > 200) {
      entries.removeAt(0);
    }
  }
}

final screenTiming = ScreenTimingLog();

String screenCaptureNotice({required bool geminiKey}) {
  if (geminiKey) {
    return 'The control tree stays on this device. If the tree is empty, one window image can be sent to Gemini and then discarded. Groq and OpenRouter do not receive the screenshot.';
  }
  return 'Screen reading stays on this device. No screenshot is sent to Gemini, Groq, or OpenRouter.';
}
