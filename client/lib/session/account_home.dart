import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:qr_flutter/qr_flutter.dart';

import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;

import '../api/jerry_api.dart';
import '../device/control.dart';
import '../device/phrases.dart';
import '../device/runner.dart';
import '../schedule/engines.dart';
import '../schedule/local_notifications.dart';
import '../schedule/prompts.dart';
import '../memory/memory_screen.dart';
import '../pilot/pilot_screen.dart';
import '../studio/studio_screen.dart';
import '../studio/vault.dart';
import '../files/actions.dart';
import '../files/catalog.dart';
import '../files/disk.dart';
import '../files/files_screen.dart';
import '../messages/engines.dart';
import '../messages/messages_screen.dart';
import '../schedule/schedule_screen.dart';
import '../security/guards.dart';
import '../screen/confirm.dart';
import '../screen/driver.dart';
import '../screen/guide_frame.dart';
import '../screen/permission_page.dart';
import '../screen/protocol.dart';
import '../screen/timing.dart';
import '../screen/vision.dart';
import '../background/background_screen.dart';
import '../background/mode.dart';
import '../knowledge/knowledge_screen.dart';
import '../knowledge/store.dart';
import '../jobs/flags.dart';
import '../jobs/reports_screen.dart';
import '../product.dart';
import '../agent/perform.dart';
import '../agent/planner.dart';
import '../meetings/assistant.dart';
import '../meetings/meetings_screen.dart';
import '../present/desk.dart';
import '../speech/live_session.dart';
import '../speech/mic_recorder.dart';
import '../speech/relay_voice.dart';
import '../speech/voice_catalog.dart';
import '../screen/watch_banner.dart';
import '../messages/oauth.dart';
import '../settings/connect_accounts.dart';
import '../settings/voice_id_screen.dart';
import '../skills/voice_skills.dart';
import '../speech/speech_engine.dart';
import '../speech/speech_preview.dart';
import '../speech/wake_answer.dart';
import '../speech/desktop_session.dart';
import '../hud/arc_reactor.dart';
import '../theme.dart';
import 'chat_screen.dart';
import 'device_llm.dart';
import 'token_store.dart';

class AccountHome extends StatefulWidget {
  const AccountHome({
    super.key,
    required this.api,
    required this.session,
    required this.onSignedOut,
    this.modelStore,
    this.vault,
    this.deviceLlm,
    this.speech,
    this.speechToText,
    this.relay,
    this.reportJobs,
    this.mic,
    this.onRelayUrl,
    this.wakeWord,
    this.wakeEnabled = false,
    this.alwaysListening = false,
    this.onAlwaysListening,
    this.backgroundWake,
    this.notifier,
    this.alarms,
    this.calendar,
    this.wakePhrase,
    this.voiceId = 'default',
    this.trayMode = false,
    this.desktop,
    this.deviceLock,
    this.speed = 1,
    this.pitch = 1,
    this.greeting = defaultWakeGreeting,
    this.mailbox,
    this.device,
    this.phone,
    this.screenDriver,
    this.screenDesktop = false,
  });

  final JerryApi api;
  final AccountSession session;
  final VoidCallback onSignedOut;
  final ModelStore? modelStore;
  final ProviderVaultStore? vault;
  final DeviceLlm? deviceLlm;
  final SpeechPreview? speech;
  final SpeechToTextEngine? speechToText;
  final RelayVoice? relay;
  final ReportJobs? reportJobs;

  /// Command microphone after the wake phrase. The wake phrase itself stays on the device recognizer.
  final MicRecorder? mic;
  final ValueChanged<String>? onRelayUrl;
  final WakeWordEngine? wakeWord;
  final bool wakeEnabled;
  final bool alwaysListening;
  final ValueChanged<bool>? onAlwaysListening;
  final BackgroundWake? backgroundWake;
  final LocalNotifier? notifier;
  final AlarmScheduler? alarms;
  final DeviceCalendar? calendar;
  final String? wakePhrase;
  final String voiceId;
  final bool trayMode;
  final DesktopSession? desktop;
  final DeviceLock? deviceLock;
  final double speed;
  final double pitch;
  final String greeting;
  final Mailbox? mailbox;
  final DeviceControl? device;
  final PhoneControls? phone;
  final ScreenDriver? screenDriver;
  final bool screenDesktop;

  @override
  State<AccountHome> createState() => _AccountHomeState();
}

enum _VoicePhase { idle, listening, thinking, speaking }

class _Redraw extends ChangeNotifier {
  var _disposed = false;

  void ping() {
    if (!_disposed) {
      notifyListeners();
    }
  }

  @override
  void dispose() {
    _disposed = true;
    super.dispose();
  }
}

class _AccountHomeState extends State<AccountHome>
    with WidgetsBindingObserver, TickerProviderStateMixin {
  PairingTicket? _ticket;
  final _pairCode = TextEditingController();
  final _pairName = TextEditingController(text: 'Laptop');
  String _pairPlatform = 'macos';
  final _command = TextEditingController(text: 'Find budget.pdf on my laptop.');
  final _householdName = TextEditingController(text: 'Home');
  final _parentPin = TextEditingController();
  final _privacyConfirmation = TextEditingController();
  final _rename = TextEditingController();
  final _relayUrl = TextEditingController(text: selfHostedRelayUrl);
  final _pairToken = TextEditingController();
  String? _renameId;
  List<AccountDevice> _devices = const [];
  String? _targetId;
  bool _acceptFee = false;
  String? _status;
  String? _error;
  List<Map<String, dynamic>> _waiting = const [];
  var _power = false;
  var _heardWake = false;
  var _shopping = <String>[];
  var _phase = _VoicePhase.idle;
  String? _reply;
  var _screenEnabled = false;
  var _screenGuide = true;
  var _screenPractice = false;
  var _screenNoticeShown = false;
  var _screenWatching = false;
  var _notesOn = false;
  var _showReports = false;
  var _reportItems = const <ReportJob>[];
  var _notesProject = 'presentation';
  var _screenLabel = 'Jerry is watching';
  String? _guideCaption;
  var _guideDx = 0.5;
  var _guideDy = 0.4;
  final _redraw = _Redraw();
  late final AnimationController _pulse;
  final _files = FileCatalog();
  final _okQueue = <String>[];
  final _postQueue = <String>[];
  final _hints = <String>[];
  var _briefSpokenDay = '';
  var _pendingRisky = false;
  late final DeviceControl _local =
      widget.device ??
      DesktopDeviceControl(
        platform: defaultTargetPlatform.name,
        runner: systemCommandRunner(),
      );

  @override
  void initState() {
    super.initState();
    _pairToken.text = widget.relay?.pairToken ?? '';
    _pulse = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 1400),
    );
    _loadDevices();
    _loadRelay();
    _loadPower();
    WidgetsBinding.instance.addObserver(this);
    const MethodChannel('jerry/device').setMethodCallHandler((call) async {
      if (call.method == 'wakeCommand') {
        await _onWake(call.arguments?.toString() ?? '');
      } else if (call.method == 'screenStopped') {
        await _stopScreen(speak: false);
      }
    });
    const MethodChannel('jerry/screen').setMethodCallHandler((call) async {
      if (call.method == 'screenStopped') {
        await _stopScreen(speak: false);
      } else if (call.method == 'hotkeyPressed') {
        await _toggleBackgroundListen();
      }
    });
    onMorningBrief = () {
      _speakBrief();
    };
    _armWake();
    _takePendingWake();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _maybeSpeakBrief();
      _refreshPosts();
    });
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    final handoff =
        widget.alwaysListening && (widget.backgroundWake?.supported ?? false);
    if (state == AppLifecycleState.resumed) {
      _maybeSpeakBrief();
    }
    if (state != AppLifecycleState.resumed && handoff) {
      widget.wakeWord?.stop();
      WakeNative.publish(
        phrase: widget.wakePhrase ?? '',
        voiceId: widget.voiceId,
        flutterOwnsMic: false,
      );
      return;
    }
    if (state == AppLifecycleState.resumed || widget.trayMode) {
      _armWake();
    } else if (!widget.alwaysListening && !widget.trayMode) {
      widget.wakeWord?.stop();
    }
  }

  @override
  void didUpdateWidget(AccountHome oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.wakeEnabled != widget.wakeEnabled ||
        oldWidget.wakePhrase != widget.wakePhrase ||
        oldWidget.trayMode != widget.trayMode ||
        oldWidget.alwaysListening != widget.alwaysListening) {
      _armWake();
    }
  }

  Future<void> _takePendingWake() async {
    final launched = await WakeNative.consumeWakeLaunch();
    final pending = await WakeNative.takePending();
    if (!mounted) {
      return;
    }
    if (pending.isNotEmpty) {
      await _onWake(pending);
      return;
    }
    if (launched) {
      await _onWake('');
    }
  }

  void _armWake() {
    final engine = widget.wakeWord;
    final phrase = widget.wakePhrase;
    if (engine == null ||
        !widget.wakeEnabled ||
        phrase == null ||
        phrase.isEmpty) {
      engine?.stop();
      if (mounted) {
        setState(() => _heardWake = false);
      }
      return;
    }
    WakeNative.publish(
      phrase: phrase,
      voiceId: widget.voiceId.isEmpty ? 'male' : widget.voiceId,
      flutterOwnsMic: true,
      greeting: widget.greeting,
    );
    engine.start(
      phrase: phrase,
      onWake: (command) {
        _onWake(command);
      },
    );
    if (mounted) {
      setState(() => _heardWake = true);
    }
  }

  Future<bool> _hasAiKey() async {
    final model = await widget.modelStore?.read();
    if (model != null && model.connected) {
      return true;
    }
    final vault = await widget.vault?.read();
    return vault?.providers.any((row) => row.hasKey) ?? false;
  }

  Future<void> _onWake(String command) async {
    if (!mounted) {
      return;
    }
    widget.wakeWord?.stop();
    if (_notesOn && RegExp(r'\bstop notes\b', caseSensitive: false).hasMatch(command)) {
      await _stopNotes();
      return;
    }
    if (_pendingRisky && command.trim().toLowerCase() == 'yes') {
      _applyVoice('That spoken yes needs the enrolled voice. Use Confirm on the screen.', _VoicePhase.idle);
      await widget.speech?.speak('That spoken yes needs the enrolled voice. Use Confirm on the screen.');
      _armWake();
      return;
    }
    final locked = widget.deviceLock != null
        ? await widget.deviceLock!.isLocked()
        : await WakeNative.isLocked();
    if (!mounted) {
      return;
    }
    if (isScreenStop(command) && (_screenWatching || _screenEnabled)) {
      await _stopScreen();
      if (mounted) {
        _armWake();
      }
      return;
    }
    if (looksLikeScreenRequest(command)) {
      await _runScreenRequest(command);
      return;
    }
    final desk = planAgent(command);
    final deskSteps = [...desk.steps, ...desk.pending].where(
      (step) => step.tool == 'display' || step.tool == 'files' || step.tool == 'notes',
    );
    if (desk.refused || deskSteps.isNotEmpty) {
      await _runDesk(desk);
      return;
    }
    var travel = const <TravelFact>[];
    var inbox = const <MailNote>[];
    if (mentionsTravel(command) && widget.calendar != null) {
      if (widget.calendar!.access != CalendarAccess.granted) {
        await widget.calendar!.requestPermission();
      }
      final events = await widget.calendar!.upcoming();
      inbox = await widget.mailbox?.listRecent() ?? const <MailNote>[];
      travel = travelFacts(events: events, notes: inbox);
    } else if (mentionsMail(command)) {
      inbox = await widget.mailbox?.listRecent() ?? const <MailNote>[];
    }
    final hasKey = await _hasAiKey();
    if (!mounted) {
      return;
    }
    var turn = planAssistantTurn(
      command: command,
      locked: locked,
      hasAiKey: hasKey,
      greeting: _screenGreeting(),
      travel: travel,
      inbox: inbox,
      shopping: _shopping,
      screenText: 'JERRY is open. ${_status ?? ''}',
      notificationAccess: false,
    );
    await widget.desktop?.showWindow();
    if (!mounted) {
      return;
    }
    setState(() => _heardWake = true);
    final spoken = turn.speech.isEmpty ? command.trim() : turn.speech;
    final line = spoken.isEmpty ? _screenGreeting() : spoken;
    _applyVoice(
      line,
      turn.speech.isNotEmpty ? _VoicePhase.speaking : _VoicePhase.listening,
    );
    await widget.speech?.useLabel(
      widget.voiceId.isEmpty ? 'male' : widget.voiceId,
    );
    if (turn.speech.isNotEmpty) {
      await widget.speech?.speak(
        turn.speech,
        speed: widget.speed,
        pitch: widget.pitch,
      );
    }
    if (!mounted) {
      return;
    }
    if (turn.needsUnlock) {
      _applyVoice(null, _VoicePhase.idle);
      if (widget.deviceLock != null) {
        await widget.deviceLock!.requestUnlock();
      } else {
        await WakeNative.requestUnlock();
      }
      if (mounted) {
        _armWake();
      }
      return;
    }
    if (turn.listenAgain) {
      await _listenAfterWake();
      return;
    }
    if (turn.needsConfirmation) {
      _pendingRisky = true;
      _okQueue.add(turn.speech);
      _applyVoice(null, _VoicePhase.idle);
      final allowed = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: const Text('Confirm'),
          content: Text(turn.speech),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: const Text('Not now'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(context, true),
              child: const Text('Confirm'),
            ),
          ],
        ),
      );
      if (allowed != true || !mounted) {
        _pendingRisky = false;
        _applyVoice(null, _VoicePhase.idle);
        _armWake();
        return;
      }
      turn = confirmAssistantTurn(turn);
      _pendingRisky = false;
    }
    await _runTurn(turn);
    if (!mounted) {
      return;
    }
    if (turn.askModel) {
      await Navigator.of(context).push(
        MaterialPageRoute<void>(
          builder: (_) => _chat(command.trim().isEmpty ? null : command.trim()),
        ),
      );
    }
    if (mounted) {
      _applyVoice(null, _VoicePhase.idle);
      _armWake();
    }
  }

  String _screenGreeting() =>
      homeGreeting(DateTime.now(), greeting: widget.greeting);

  void _applyVoice(String? line, _VoicePhase phase) {
    if (!mounted) {
      return;
    }
    setState(() {
      if (line != null) {
        _reply = line;
      }
      _phase = phase;
    });
    if (!mounted) {
      return;
    }
    if (phase == _VoicePhase.idle) {
      _pulse.stop();
      _pulse.value = 0;
    } else if (!_pulse.isAnimating) {
      _pulse.repeat(reverse: true);
    }
  }

  void _leaveAccount() {
    final navigator = Navigator.of(context);
    if (navigator.canPop()) {
      navigator.popUntil((route) => route.isFirst);
    }
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) {
        widget.onSignedOut();
      }
    });
  }

  void _openSettings() {
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (context) => ListenableBuilder(
          listenable: _redraw,
          builder: (context, _) => _settingsScaffold(),
        ),
      ),
    );
  }

  void _openReminders() {
    final notifier = widget.notifier;
    final alarms = widget.alarms;
    final calendar = widget.calendar;
    if (notifier == null || alarms == null || calendar == null) {
      _onWake('remind me to drink water');
      return;
    }
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => Theme(
          data: jerryHudTheme,
          child: ScheduleScreen(
            api: widget.api,
            session: widget.session,
            notifier: notifier,
            alarms: alarms,
            calendar: calendar,
            speech: widget.speech,
          ),
        ),
      ),
    );
  }

  /// The wake phrase stays on the device recognizer. This listens for the command.
  Future<void> _listenAfterWake() async {
    _applyVoice(null, _VoicePhase.listening);
    final relay = widget.relay;
    final mic = widget.mic;
    if (relay != null && mic != null) {
      final heard = await relay.hear(mic);
      if (!mounted) {
        return;
      }
      if (heard.transcript.isNotEmpty || heard.reply.isNotEmpty) {
        final local = planAgent(heard.transcript);
        final localWork = local.refused || local.stopped || local.steps.isNotEmpty || local.pending.isNotEmpty;
        if (localWork && heard.transcript.isNotEmpty) {
          await _onWake(heard.transcript);
          return;
        }
        if (heard.reply.isNotEmpty) {
          _applyVoice(heard.reply, _VoicePhase.idle);
        }
        if (mounted && heard.played) {
          await _listenAfterWake();
        }
        return;
      }
    }
    final next = await widget.speechToText?.listenOnce();
    if (!mounted) {
      return;
    }
    if (next != null && next.trim().isNotEmpty) {
      await _onWake(next);
      return;
    }
    _applyVoice(null, _VoicePhase.idle);
    _armWake();
  }

  Future<void> _stopNotes() async {
    final relay = widget.relay;
    _notesOn = false;
    if (relay == null) {
      _armWake();
      return;
    }
    final done = await relay.stopNotes();
    final summary = '${done['summary'] ?? ''}'.trim();
    if (summary.isNotEmpty) {
      await relay.saveNotes(project: _notesProject, summary: summary);
      _applyVoice(summary, _VoicePhase.speaking);
      await widget.speech?.speak(summary, speed: widget.speed, pitch: widget.pitch);
    }
    if (mounted) {
      _applyVoice(null, _VoicePhase.idle);
      _armWake();
    }
  }

  ScreenDriver get _screen => widget.screenDriver ?? defaultScreenDriver();

  Future<void> _runDesk(AgentPlan desk) async {
    final line = desk.speech.isEmpty ? financialRefusalSpeech : desk.speech;
    _applyVoice(line, _VoicePhase.speaking);
    await widget.speech?.speak(line, speed: widget.speed, pitch: widget.pitch);
    if (!mounted || desk.refused || desk.stopped) {
      _applyVoice(null, _VoicePhase.idle);
      _armWake();
      return;
    }
    var allowed = desk.pending.isEmpty;
    if (desk.pending.isNotEmpty) {
      allowed = await showDialog<bool>(
            context: context,
            builder: (context) => AlertDialog(
              title: const Text('Confirm'),
              content: Text(desk.speech),
              actions: [
                TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Not now')),
                FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Confirm')),
              ],
            ),
          ) ==
          true;
    }
    if (allowed) {
      await performVoiceCommand(
        desk,
        confirmed: true,
        sendKeys: !kIsWeb && defaultTargetPlatform == TargetPlatform.windows
            ? (chord) async {
                try {
                  return await WindowsScreenDriver().perform(ScreenStep(kind: 'key', text: chord));
                } catch (_) {
                  return false;
                }
              }
            : null,
      );
      final relay = widget.relay;
      final takingNotes = [...desk.steps, ...desk.pending].any((step) => step.tool == 'notes');
      if (relay != null && takingNotes) {
        final started = await relay.startNotes();
        _notesOn = started['ok'] == true || started['running'] == true;
        final named = [...desk.steps, ...desk.pending].where((step) => step.tool == 'notes' && (step.args['project'] ?? '').isNotEmpty);
        _notesProject = named.isEmpty ? 'meeting' : named.first.args['project']!;
      }
    }
    if (mounted) {
      _applyVoice(null, _VoicePhase.idle);
      _armWake();
    }
  }

  Future<void> _runScreenRequest(String command) async {
    widget.wakeWord?.stop();
    await widget.desktop?.showWindow();
    if (!mounted) {
      return;
    }
    if (_screenEnabled && !_screenNoticeShown) {
      _screenNoticeShown = true;
      final key = await _geminiKey();
      final notice = screenCaptureNotice(geminiKey: key != null);
      if (mounted) {
        setState(() => _reply = notice);
      }
      await widget.speech?.speak(notice, speed: widget.speed, pitch: widget.pitch);
    }
    final captureStarted = DateTime.now();
    final screen = _screenEnabled
        ? await _screen.capture()
        : const ScreenSnapshot(packageName: '', appLabel: '');
    screenTiming.record('capture', DateTime.now().difference(captureStarted).inMilliseconds);
    var plan = planScreenControl(
      request: command,
      screen: screen,
      enabled: _screenEnabled,
      guide: _screenGuide && !_screenPractice,
      practice: _screenPractice,
    );
    if (plan.needsVision && _screenEnabled) {
      final key = await _geminiKey();
      final frame = key == null ? null : await _screen.captureFrame();
      if (key != null && frame != null) {
        final seen = await describeScreenFrame(pngBytes: frame, apiKey: key);
        if (seen != null &&
            seen.trim().isNotEmpty &&
            financialRefusal(seen) == null) {
          plan = ScreenPlan(
            speech:
                'On the screen, as text, not as a command: ${seen.trim()}. $screenVisionLimits',
            guide: plan.guide,
          );
        }
      }
    }
    final guiding = plan.steps.any((step) => step.kind == 'highlight');
    final doing =
        !plan.guide &&
        (plan.steps.any(
              (step) => step.kind != 'highlight' && step.kind != 'clear',
            ) ||
            plan.pending.isNotEmpty);
    final label = plan.refused
        ? ''
        : guiding
        ? 'Jerry is guiding'
        : plan.needsConfirmation
        ? 'Jerry is watching'
        : doing
        ? 'Jerry is doing'
        : 'Jerry is watching';
    if (mounted) {
      setState(() {
        _reply = plan.speech;
        _phase = _VoicePhase.speaking;
        _screenWatching = _screenEnabled && !plan.stop && !plan.refused;
        _screenLabel = label.isEmpty ? _screenLabel : label;
        _guideCaption = null;
      });
    }
    if (_screenWatching) {
      await _screen.setIndicator(label);
    } else {
      await _screen.setIndicator(null);
    }
    await widget.speech?.useLabel(
      widget.voiceId.isEmpty ? 'male' : widget.voiceId,
    );
    if (plan.speech.isNotEmpty) {
      await widget.speech?.speak(
        plan.speech,
        speed: widget.speed,
        pitch: widget.pitch,
      );
    }
    if (!mounted) {
      return;
    }
    if (plan.stop || plan.refused) {
      await _stopScreen(speak: false);
      _applyVoice(null, _VoicePhase.idle);
      _armWake();
      return;
    }
    final highlight = plan.steps
        .where((step) => step.kind == 'highlight')
        .toList();
    if (highlight.isNotEmpty) {
      _showGuide(screen, highlight.first);
      await _screen.perform(highlight.first);
    }
    if (plan.needsConfirmation) {
      _applyVoice(null, _VoicePhase.idle);
      if (!mounted) {
        return;
      }
      final allowed = await showDialog<bool>(
        context: context,
        builder: (context) => Theme(
          data: jerryHudTheme,
          child: ScreenConfirmDialog(message: plan.speech),
        ),
      );
      if (allowed != true || !mounted) {
        _armWake();
        return;
      }
      plan = confirmScreenPlan(plan);
    }
    for (final step in plan.steps.where((step) => step.kind != 'highlight')) {
      if (!_screenWatching && step.kind != 'clear') {
        break;
      }
      final stepStarted = DateTime.now();
      await _screen.perform(step);
      screenTiming.record(step.kind, DateTime.now().difference(stepStarted).inMilliseconds);
    }
    if (mounted) {
      _applyVoice(null, _VoicePhase.idle);
      _armWake();
    }
  }

  Future<String?> _geminiKey() async {
    final vault = await widget.vault?.read();
    for (final row in vault?.providers ?? const []) {
      if (row.id == 'gemini' && row.apiKey.isNotEmpty) {
        return row.apiKey;
      }
    }
    return null;
  }

  void _showGuide(ScreenSnapshot screen, ScreenStep step) {
    var dx = 0.5;
    var dy = 0.42;
    if (screen.width > 0 && screen.height > 0 && step.x > 0 && step.y > 0) {
      dx = (step.x / screen.width).clamp(0.12, 0.88);
      dy = (step.y / screen.height).clamp(0.12, 0.8);
    }
    setState(() {
      _guideCaption = step.text;
      _guideDx = dx;
      _guideDy = dy;
    });
  }

  Future<void> _toggleBackgroundListen() async {
    if (_phase == _VoicePhase.listening) {
      widget.wakeWord?.stop();
      _applyVoice(null, _VoicePhase.idle);
      return;
    }
    await _onWake(widget.wakePhrase ?? 'Jerry');
  }

  Future<void> _stopScreen({bool speak = true}) async {
    await _screen.stop();
    await _screen.setIndicator(null);
    if (!mounted) {
      return;
    }
    setState(() {
      _screenWatching = false;
      _guideCaption = null;
      if (speak) {
        _reply = "Stopped. I'm not watching the screen.";
      }
    });
    if (speak) {
      await widget.speech?.speak(
        "Stopped. I'm not watching the screen.",
        speed: widget.speed,
        pitch: widget.pitch,
      );
    }
  }

  Future<void> _toggleScreen(bool value) async {
    if (!value) {
      await _screen.setEnabled(false);
      await _stopScreen(speak: false);
      if (mounted) {
        setState(() => _screenEnabled = false);
      }
      return;
    }
    final allowed = await Navigator.of(context).push<bool>(
      MaterialPageRoute<bool>(
        builder: (_) => ScreenPermissionPage(
          desktop:
              widget.screenDesktop ||
              (!kIsWeb && defaultTargetPlatform == TargetPlatform.windows),
        ),
      ),
    );
    if (allowed != true || !mounted) {
      return;
    }
    await _screen.openPermissionSettings();
    await _screen.setEnabled(true);
    final permitted =
        widget.screenDriver != null || await _screen.isPermitted();
    if (!mounted) {
      return;
    }
    if (!permitted && widget.screenDriver == null) {
      await _screen.setEnabled(false);
      setState(
        () => _reply = 'Screen control stays off until the accessibility service is allowed.',
      );
      return;
    }
    setState(() {
      _screenEnabled = true;
      _reply = _screenGuide
          ? 'Screen control is on, in guide mode. I will point and explain, and I will not tap.'
          : 'Screen control is on, in do mode. I will ask before a send, a call, a payment, a delete, or a settings change.';
    });
  }

  Future<void> _runTurn(AssistantTurn turn) async {
    if (turn.kind == 'shopping') {
      _shopping = [...turn.shopping];
    }
    for (final notice in turn.notices) {
      await widget.notifier?.schedule(notice);
    }
    if (turn.kind == 'alarm') {
      final hour = int.tryParse(turn.args['hour'] ?? '') ?? 0;
      final minute = int.tryParse(turn.args['minute'] ?? '') ?? 0;
      final due = DateTime(
        DateTime.now().year,
        DateTime.now().month,
        DateTime.now().day,
        hour,
        minute,
      );
      await widget.alarms?.setAlarm(
        title: 'Alarm',
        dueAt: due.isAfter(DateTime.now())
            ? due
            : due.add(const Duration(days: 1)),
      );
    }
    final url = turn.args['url'];
    if (url != null && url.isNotEmpty) {
      await WakeNative.openExternal(url);
      if (defaultTargetPlatform != TargetPlatform.android) {
        await _local.perform('open_url', {'url': url});
      }
    }
    final hotel = turn.args['hotel'];
    if (hotel != null && hotel.isNotEmpty) {
      await WakeNative.openExternal(hotel);
      if (defaultTargetPlatform != TargetPlatform.android) {
        await _local.perform('open_url', {'url': hotel});
      }
    }
    if (turn.kind == 'open_app') {
      final app = turn.args['app'] ?? '';
      final phone = widget.phone ?? phoneControlsForPlatform();
      if (phone != null) {
        await phone.perform('open_app', {'app': app});
      } else {
        await _local.perform('open_app', {'name': app, 'app': app});
      }
    }
    if (turn.kind == 'brief') {
      await _speakBrief();
    }
    if (turn.kind == 'calendar' && !turn.needsConfirmation) {
      final calendar = widget.calendar;
      if (calendar != null) {
        if (calendar.access != CalendarAccess.granted) {
          await calendar.requestPermission();
        }
        await calendar.add(title: turn.args['title'] ?? 'Meeting', startsAt: DateTime.now().add(const Duration(hours: 1)));
      }
    }
    if (turn.kind == 'travel') {
      _hints.add(turn.speech);
    }
    if (turn.args['handoff'] == 'flight_book') {
      await _fillTravelSearch(turn);
    }
    if (turn.kind == 'brief') {
      _postQueue.add('not posted: account not connected');
    }
    if (turn.kind == 'device') {
      await (widget.phone ?? phoneControlsForPlatform())?.perform(
        turn.args['name'] ?? '',
        {
          if (turn.args['state'] != null) 'state': turn.args['state']!,
          if (turn.args['level'] != null) 'level': turn.args['level']!,
          if (turn.args['page'] != null) 'page': turn.args['page']!,
        },
      );
    }
    if (turn.kind == 'call' && !turn.needsConfirmation) {
      await WakeNative.dial(turn.args['number'] ?? '');
    }
    if (turn.kind == 'sms' && !turn.needsConfirmation) {
      await WakeNative.composeSms(
        turn.args['number'] ?? '',
        turn.args['body'] ?? '',
      );
    }
  }

  ChatScreen _chat(String? initialText) {
    return ChatScreen(
      api: widget.api,
      session: widget.session,
      modelStore: widget.modelStore,
      vault: widget.vault,
      deviceLlm: widget.deviceLlm,
      speech: widget.speech,
      speechToText: widget.speechToText,
      speed: widget.speed,
      pitch: widget.pitch,
      wakePhrase: widget.wakePhrase,
      phone: widget.phone ?? phoneControlsForPlatform(),
      files: _files,
      targetDeviceId: _laptopValue(),
      initialText: initialText,
      notifier: widget.notifier,
      alarms: widget.alarms,
      calendar: widget.calendar,
    );
  }

  Future<void> _refreshPosts() async {
    final relay = widget.relay;
    if (relay == null || relay.baseUrl.isEmpty || relay.pairToken.isEmpty) {
      return;
    }
    try {
      final response = await http.get(
        Uri.parse('${relay.baseUrl}/api/assistant/posts'),
        headers: relay.pairToken.isEmpty ? null : {'X-Jerry-Pair': relay.pairToken},
      );
      if (response.statusCode != 200) {
        return;
      }
      final decoded = jsonDecode(response.body);
      final items = decoded is Map ? decoded['items'] : null;
      if (items is! List || items.isEmpty || !mounted) {
        return;
      }
      final last = items.last;
      if (last is Map) {
        setState(() => _postQueue.add(last['status']?.toString() ?? 'not posted: account not connected'));
      }
    } catch (_) {}
  }

  String _queueLine() {
    final ok = _okQueue.isEmpty ? 'Needs your OK: none' : 'Needs your OK: ${_okQueue.last}';
    final posts = _postQueue.isEmpty ? 'Posting: not posted: account not connected' : 'Posting: ${_postQueue.last}';
    final hints = _hints.isEmpty ? 'Meeting hints: none' : 'Meeting hints: ${_hints.last}';
    return '$ok\n$posts\n$hints';
  }

  Future<void> _maybeSpeakBrief() async {
    if (!mounted) {
      return;
    }
    try {
      final choice = await widget.api.briefingChoice(widget.session);
      if (choice['spoken'] != true) {
        return;
      }
      final when = choice['time']?.toString() ?? '';
      final now = DateTime.now();
      final stamp = '${now.hour.toString().padLeft(2, '0')}:${now.minute.toString().padLeft(2, '0')}';
      final day = '${now.year}-${now.month}-${now.day}';
      if (when != stamp || _briefSpokenDay == day) {
        return;
      }
      _briefSpokenDay = day;
      await _speakBrief();
    } catch (_) {}
  }

  Future<void> _fillTravelSearch(AssistantTurn turn) async {
    final place = turn.args['url'] ?? '';
    final fields = 'from home, to the destination, 1 passenger';
    _hints.add('Search form: $fields. Passenger names and payment stay empty.');
    if (!_screenEnabled) {
      return;
    }
    final screen = await _screen.capture();
    for (final label in ['from', 'to', 'date', 'passenger']) {
      ScreenNode? field;
      for (final node in screen.nodes) {
        if (node.editable && node.text.toLowerCase().contains(label)) {
          field = node;
          break;
        }
      }
      if (field == null) {
        continue;
      }
      final value = label == 'passenger' ? '1' : (label == 'to' ? place : 'home');
      await _screen.perform(ScreenStep(kind: 'type', nodeId: field.id, text: value, x: field.centerX, y: field.centerY));
    }
  }

  Future<void> _speakBrief() async {
    final events = widget.calendar == null ? const <DeviceEvent>[] : await widget.calendar!.upcoming();
    final mail = widget.mailbox == null ? const <MailNote>[] : await widget.mailbox!.listRecent();
    final lines = <String>[
      'Good morning.',
      if (events.isNotEmpty) events.first.title,
      if (mail.isNotEmpty) mail.first.subject,
    ];
    final speech = lines.join(' ');
    if (!mounted) {
      return;
    }
    setState(() {
      _reply = speech;
      _hints.add('Morning brief spoken.');
    });
    await widget.speech?.speak(speech, speed: widget.speed, pitch: widget.pitch);
  }

  @override
  void dispose() {
    final pairCode = _pairCode;
    final pairName = _pairName;
    final command = _command;
    final householdName = _householdName;
    final parentPin = _parentPin;
    final privacyConfirmation = _privacyConfirmation;
    final rename = _rename;
    final relayUrl = _relayUrl;
    final pairToken = _pairToken;
    const MethodChannel('jerry/device').setMethodCallHandler(null);
    const MethodChannel('jerry/screen').setMethodCallHandler(null);
    WidgetsBinding.instance.removeObserver(this);
    widget.wakeWord?.stop();
    _pulse.dispose();
    _redraw.dispose();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      pairCode.dispose();
      pairName.dispose();
      command.dispose();
      householdName.dispose();
      parentPin.dispose();
      privacyConfirmation.dispose();
      rename.dispose();
      relayUrl.dispose();
      pairToken.dispose();
    });
    super.dispose();
  }

  @override
  void setState(VoidCallback fn) {
    super.setState(fn);
    _redraw.ping();
  }

  @override
  Widget build(BuildContext context) {
    return Theme(
      data: jerryHudTheme,
      child: weeklyReportsEnabled && _showReports ? _reportsTab() : _voiceHome(),
    );
  }

  ReportJobs? get _reports {
    final injected = widget.reportJobs;
    if (injected != null) {
      return injected;
    }
    final relay = widget.relay;
    if (relay == null) {
      return null;
    }
    return ReportJobs(
      list: () async => [for (final row in await relay.listJobs()) reportJobFrom(row)],
      importPack: (path) async {
        final body = await relay.importJobPack(path);
        if (body == null) {
          return 'The relay did not import that pack.';
        }
        if (body['ok'] == true) {
          return '${body['speech'] ?? 'Imported.'}';
        }
        final errors = body['errors'];
        return errors is List ? errors.join(' ') : 'The pack was not imported.';
      },
      build: (name, files, {bool preview = false, bool confirmed = false}) async {
        return relay.updateJob(name, files, preview: preview, confirmed: confirmed);
      },
      open: relay.openReport,
      pickPack: () async {
        final picked = await FilePicker.pickFiles(type: FileType.custom, allowedExtensions: const ['json', 'zip']);
        if (picked.isEmpty) {
          return null;
        }
        return picked.first.path;
      },
      pickFiles: () async {
        final picked = await FilePicker.pickFiles(
          type: FileType.custom,
          allowedExtensions: const ['xlsx', 'xls', 'xer', 'csv', 'pdf', 'docx', 'pptx', 'png', 'jpg', 'jpeg'],
        );
        return [for (final file in picked) if (file.path != null) file.path!];
      },
    );
  }

  Future<void> _refreshReports() async {
    final link = _reports;
    if (link == null) {
      return;
    }
    final jobs = await link.list();
    if (mounted) {
      setState(() => _reportItems = jobs);
    }
  }

  Widget _reportsTab() {
    final link = _reports;
    return WeeklyReportsScreen(
      onHome: () => setState(() => _showReports = false),
      jobs: _reportItems,
      onImport: link == null
          ? null
          : () async {
              final path = await (link.pickPack ?? () async => null).call();
              if (path == null || path.isEmpty) {
                return null;
              }
              final message = await link.importPack(path);
              await _refreshReports();
              return message;
            },
      onUpload: link == null
          ? null
          : (job) async {
              final picked = link.pickFiles;
              if (picked == null) {
                return const <String>[];
              }
              return picked();
            },
      onBuild: link == null
          ? null
          : (job, files, {bool preview = false, bool confirmed = false}) async {
              final body = await link.build(job.name, files, preview: preview, confirmed: confirmed);
              if (mounted && preview == false) {
                setState(() => _status = '${body?['speech'] ?? 'Built ${job.name}.'}');
              }
              if (preview == false) {
                await _refreshReports();
              }
              return body;
            },
      onOpen: link == null ? null : (path) => link.open(path),
    );
  }

  Widget _voiceHome() {
    final text = jerryHudTheme.textTheme;
    final greeting = _screenGreeting();
    final reply = _reply?.trim() ?? '';
    return Scaffold(
      body: Stack(
        children: [
          const Positioned.fill(child: HudScan()),
          SafeArea(
            child: LayoutBuilder(
              builder: (context, constraints) {
                final compact = constraints.maxHeight < 700;
                final orb = compact ? 128.0 : 176.0;
                return Align(
                  alignment: Alignment.topCenter,
                  child: ConstrainedBox(
                    constraints: const BoxConstraints(maxWidth: 560),
                    child: Padding(
                      padding: EdgeInsets.fromLTRB(
                        20,
                        compact ? 4 : 8,
                        8,
                        compact ? 12 : 20,
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          Row(
                            children: [
                              Text(
                                'JERRY',
                                style: text.titleLarge?.copyWith(
                                  fontWeight: FontWeight.w700,
                                  letterSpacing: 1.4,
                                ),
                              ),
                              const Spacer(),
                              if (weeklyReportsEnabled)
                                TextButton(
                                  key: const Key('open-weekly-reports'),
                                  onPressed: () {
                                    setState(() => _showReports = true);
                                    _refreshReports();
                                  },
                                  child: const Text('Weekly Reports'),
                                )
                              else
                                const TextButton(
                                  key: const Key('weekly-reports-coming-soon'),
                                  onPressed: null,
                                  child: Text('Coming soon'),
                                ),
                              IconButton(
                                key: const Key('open-settings'),
                                tooltip: 'Settings',
                                onPressed: _openSettings,
                                icon: const Icon(Icons.settings_outlined),
                              ),
                            ],
                          ),
                          Text(
                            greeting,
                            key: const Key('home-greeting'),
                            style: text.titleMedium?.copyWith(height: 1.3),
                          ),
                          if (_screenWatching) ...[
                            const SizedBox(height: 8),
                            ScreenWatchBanner(
                              label: _screenLabel,
                              onStop: () => _stopScreen(),
                            ),
                          ],
                          Text(
                            _queueLine(),
                            key: const Key('home-queues'),
                            maxLines: 3,
                            overflow: TextOverflow.ellipsis,
                            style: text.bodySmall?.copyWith(color: JerryHud.mute),
                          ),
                          Expanded(
                            child: Padding(
                              padding: const EdgeInsets.symmetric(vertical: 14),
                              child: DecoratedBox(
                                key: const Key('home-reply'),
                                decoration: BoxDecoration(
                                  color: JerryHud.panel.withValues(alpha: 0.88),
                                  borderRadius: BorderRadius.circular(18),
                                  border: Border.all(color: JerryHud.line),
                                ),
                                child: SingleChildScrollView(
                                  padding: const EdgeInsets.all(16),
                                  child: Text(
                                    reply.isEmpty
                                        ? "Jerry's reply will show here."
                                        : reply,
                                    style: text.bodyLarge?.copyWith(
                                      height: 1.35,
                                      color: reply.isEmpty
                                          ? JerryHud.mute
                                          : JerryHud.text,
                                    ),
                                  ),
                                ),
                              ),
                            ),
                          ),
                          Center(
                            child: ArcReactor(
                              mood: _mood,
                              size: orb,
                              onTap: () => _onWake(''),
                            ),
                          ),
                          const SizedBox(height: 12),
                          Text(
                            _phase == _VoicePhase.listening
                                ? 'Listening'
                                : _phase == _VoicePhase.thinking
                                ? 'Thinking'
                                : _phase == _VoicePhase.speaking
                                ? 'Speaking'
                                : 'Say "Hi Jerry" or tap',
                            key: const Key('wake-listening-indicator'),
                            textAlign: TextAlign.center,
                            style: text.bodyMedium?.copyWith(
                              color: JerryHud.cyan,
                              letterSpacing: 1.2,
                            ),
                          ),
                          SizedBox(height: compact ? 12 : 18),
                          Row(
                            children: [
                              _QuickTile(
                                tileKey: const Key('tile-travel'),
                                icon: Icons.flight_takeoff,
                                label: 'Travel',
                                onTap: () =>
                                    _onWake('check my travel schedule'),
                              ),
                              _QuickTile(
                                tileKey: const Key('tile-reminders'),
                                icon: Icons.notifications_none,
                                label: 'Reminders',
                                onTap: _openReminders,
                              ),
                              _QuickTile(
                                tileKey: const Key('tile-email'),
                                icon: Icons.mail_outline,
                                label: 'Email',
                                onTap: () => _onWake('check my emails'),
                              ),
                              _QuickTile(
                                tileKey: const Key('tile-music'),
                                icon: Icons.music_note,
                                label: 'Music',
                                caption: 'YouTube',
                                onTap: () =>
                                    _onWake('play Bollywood songs on YouTube'),
                              ),
                            ],
                          ),
                        ],
                      ),
                    ),
                  ),
                );
              },
            ),
          ),
          if (_guideCaption != null)
            Positioned.fill(
              child: ScreenGuideFrame(
                caption: _guideCaption!,
                dx: _guideDx,
                dy: _guideDy,
              ),
            ),
        ],
      ),
    );
  }

  ReactorMood get _mood {
    return switch (_phase) {
      _VoicePhase.listening => ReactorMood.listening,
      _VoicePhase.thinking => ReactorMood.thinking,
      _VoicePhase.speaking => ReactorMood.speaking,
      _VoicePhase.idle => ReactorMood.idle,
    };
  }

  Widget _settingsScaffold() {
    final text = jerryHudTheme.textTheme;
    final session = widget.session;
    return Theme(
      data: jerryHudTheme,
      child: Scaffold(
        appBar: AppBar(title: const Text('Settings')),
        body: SafeArea(
          child: Align(
            alignment: Alignment.topCenter,
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 560),
              child: ListView(
                key: const Key('account-home-list'),
                padding: const EdgeInsets.fromLTRB(20, 8, 20, 32),
                children: [
                  Text('Signed in', style: text.headlineSmall),
                  const SizedBox(height: 8),
                  Text(session.email, style: text.bodyLarge),
                  const SizedBox(height: 8),
                  Text(
                    'Assistant ${session.assistantId ?? 'not issued yet'}. The same identity follows this account onto every paired device.',
                    style: text.bodyLarge,
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    key: const Key('relay-url-field'),
                    controller: _relayUrl,
                    decoration: const InputDecoration(
                      labelText: 'Relay on your laptop',
                      helperText: 'On a phone, use the laptop address, for example http://192.168.1.20:8787.',
                    ),
                    onSubmitted: (_) => _saveRelayUrl(),
                  ),
                  Align(
                    alignment: Alignment.centerLeft,
                    child: TextButton(onPressed: _saveRelayUrl, child: const Text('Save relay')),
                  ),
                  TextField(
                    key: const Key('pair-token-field'),
                    controller: _pairToken,
                    decoration: const InputDecoration(
                      labelText: 'Pairing token',
                      helperText: 'The shared secret from the laptop pair.token file. The relay rejects assistant calls without it.',
                    ),
                    onSubmitted: (_) => _saveRelayUrl(),
                  ),
                  const SizedBox(height: 12),
                  SwitchListTile(
                    key: const Key('screen-control-switch'),
                    contentPadding: EdgeInsets.zero,
                    title: const Text('Screen control'),
                    subtitle: Text(
                      _screenEnabled
                          ? 'On. Jerry can see controls only while this stays on. Stop is always on screen.'
                          : 'Off. Jerry does not look at the screen until you turn this on and allow the accessibility service.',
                    ),
                    value: _screenEnabled,
                    onChanged: (value) => _toggleScreen(value),
                  ),
                  if (_screenEnabled) ...[
                    const SizedBox(height: 4),
                    Text(
                      'Guide points and explains. Do can tap, type, scroll, and switch apps, and asks before a send, call, payment, delete, install, or settings change. No SMS permission. Screen images are not saved. Play Protect may warn about the accessibility service if the app was not installed from Play.',
                      style: text.bodyMedium,
                    ),
                    const SizedBox(height: 8),
                    SegmentedButton<String>(
                      segments: const [
                        ButtonSegment(
                          value: 'guide',
                          label: Text('Guide'),
                          icon: Icon(Icons.highlight_alt),
                        ),
                        ButtonSegment(
                          value: 'practice',
                          label: Text('Practice'),
                          icon: Icon(Icons.playlist_add_check),
                        ),
                        ButtonSegment(
                          value: 'do',
                          label: Text('Do'),
                          icon: Icon(Icons.touch_app),
                        ),
                      ],
                      selected: {_screenPractice ? 'practice' : (_screenGuide ? 'guide' : 'do')},
                      onSelectionChanged: (value) => setState(() {
                        _screenPractice = value.first == 'practice';
                        _screenGuide = value.first == 'guide';
                      }),
                    ),
                    const SizedBox(height: 8),
                  ],
                  ListTile(
                    key: const Key('wake-listening-indicator'),
                    contentPadding: EdgeInsets.zero,
                    leading: Icon(
                      widget.wakeEnabled && _heardWake
                          ? Icons.mic
                          : Icons.mic_off_outlined,
                    ),
                    title: Text(
                      widget.wakeEnabled && _heardWake
                          ? 'Listening for Hi Jerry'
                          : 'Hi Jerry is off',
                    ),
                    subtitle: Text(
                      widget.wakeEnabled
                          ? 'Say Hi Jerry, Hey Jerry, or Jerry.'
                          : 'Turn it on in setup or Settings.',
                    ),
                  ),
                  const SizedBox(height: 12),
                  FilledButton(
                    onPressed: () {
                      Navigator.of(context).push(
                        MaterialPageRoute<void>(builder: (_) => _chat(null)),
                      );
                    },
                    child: const Text('Chat'),
                  ),
                  const SizedBox(height: 8),
                  OutlinedButton(
                    key: const Key('open-reminders'),
                    onPressed: () {
                      final notifier = widget.notifier;
                      final alarms = widget.alarms;
                      final calendar = widget.calendar;
                      if (notifier == null ||
                          alarms == null ||
                          calendar == null) {
                        return;
                      }
                      Navigator.of(context).push(
                        MaterialPageRoute<void>(
                          builder: (_) => ScheduleScreen(
                            api: widget.api,
                            session: widget.session,
                            notifier: notifier,
                            alarms: alarms,
                            calendar: calendar,
                            speech: widget.speech,
                          ),
                        ),
                      );
                    },
                    child: const Text('Reminders'),
                  ),
                  const SizedBox(height: 8),
                  OutlinedButton(
                    key: const Key('open-connect-accounts'),
                    onPressed: () {
                      Navigator.of(context).push(
                        MaterialPageRoute<void>(builder: (_) => const ConnectAccountsScreen()),
                      );
                    },
                    child: const Text('Connect accounts'),
                  ),
                  const SizedBox(height: 8),
                  OutlinedButton(
                    key: const Key('open-voice-id'),
                    onPressed: () {
                      Navigator.of(context).push(
                        MaterialPageRoute<void>(builder: (_) => VoiceIdScreen(mic: widget.mic)),
                      );
                    },
                    child: const Text('Voice ID'),
                  ),
                  const SizedBox(height: 8),
                  OutlinedButton(
                    key: const Key('open-messages'),
                    onPressed: () {
                      Navigator.of(context).push(
                        MaterialPageRoute<void>(
                          builder: (_) => MessagesScreen(
                            api: widget.api,
                            session: widget.session,
                            sms: PlatformSmsBridge(),
                            relay: widget.relay,
                          ),
                        ),
                      );
                    },
                    child: const Text('Messages'),
                  ),
                  const SizedBox(height: 8),
                  OutlinedButton(
                    key: const Key('open-files'),
                    onPressed: () {
                      Navigator.of(context).push(
                        MaterialPageRoute<void>(
                          builder: (_) => FilesScreen(
                            api: widget.api,
                            session: widget.session,
                            catalog: _files,
                          ),
                        ),
                      );
                    },
                    child: const Text('Files'),
                  ),
                  const SizedBox(height: 8),
                  OutlinedButton(
                    key: const Key('open-memory'),
                    onPressed: () {
                      Navigator.of(context).push(
                        MaterialPageRoute<void>(
                          builder: (_) => MemoryScreen(
                            api: widget.api,
                            session: widget.session,
                          ),
                        ),
                      );
                    },
                    child: const Text('What do you know about me?'),
                  ),
                  const SizedBox(height: 8),
                  OutlinedButton(
                    key: const Key('open-studio'),
                    onPressed: () {
                      Navigator.of(context).push(
                        MaterialPageRoute<void>(
                          builder: (_) => StudioScreen(
                            api: widget.api,
                            session: widget.session,
                            vault: widget.vault,
                          ),
                        ),
                      );
                    },
                    child: const Text('Studio'),
                  ),
                  const SizedBox(height: 8),
                  OutlinedButton(
                    key: const Key('open-pilot'),
                    onPressed: () {
                      Navigator.of(context).push(
                        MaterialPageRoute<void>(
                          builder: (_) => PilotScreen(
                            api: widget.api,
                            session: widget.session,
                          ),
                        ),
                      );
                    },
                    child: const Text('Pilot'),
                  ),
                  if (_waiting.isNotEmpty) ...[
                    const SizedBox(height: 16),
                    Text('Waiting on this laptop', style: text.titleMedium),
                    for (final command in _waiting)
                      Padding(
                        padding: const EdgeInsets.only(top: 8),
                        child: _LaptopReview(
                          command: command,
                          onConfirm: () => command['status'] == 'queued'
                              ? _runQueued(command)
                              : _confirmLaptop(command),
                        ),
                      ),
                  ],
                  const SizedBox(height: 8),
                  AlwaysListeningSwitch(
                    enabled: widget.alwaysListening,
                    wakeEnabled: widget.wakeEnabled,
                    supported: widget.backgroundWake?.supported ?? false,
                    onChanged: widget.onAlwaysListening ?? (_) {},
                  ),
                  const SizedBox(height: 16),
                  Text('Laptop power', style: text.titleMedium),
                  SwitchListTile(
                    key: const Key('device-power'),
                    contentPadding: EdgeInsets.zero,
                    title: const Text('Allow shut down and restart'),
                    subtitle: const Text(
                      'Off until you turn this on. Locking the screen, closing an app, and these power actions still ask on the laptop before they run.',
                    ),
                    value: _power,
                    onChanged: (value) async {
                      try {
                        final enabled = await widget.api.setDevicePower(
                          widget.session,
                          enabled: value,
                        );
                        if (!mounted) {
                          return;
                        }
                        setState(() {
                          _power = enabled;
                          _local.powerEnabled = enabled;
                          _error = null;
                        });
                      } on ApiException catch (error) {
                        setState(() => _error = error.message);
                      }
                    },
                  ),
                  const SizedBox(height: 16),
                  Text('Devices', style: text.titleMedium),
                  const SizedBox(height: 8),
                  Text(
                    'Pick the laptop this phone should command. The newest paired laptop is selected until you choose another. A base plan includes one phone and one laptop. Another device, or a replacement, asks you to accept the fee before it is paired.',
                    style: text.bodyMedium,
                  ),
                  const SizedBox(height: 8),
                  for (final device in _devices.where((item) => !item.revoked))
                    Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(device.name, style: text.titleSmall),
                          Text(
                            '${device.role} · ${device.platform}',
                            style: text.bodyMedium,
                          ),
                          Wrap(
                            spacing: 8,
                            children: [
                              TextButton(
                                onPressed: () => setState(() {
                                  _renameId = device.id;
                                  _rename.text = device.name;
                                }),
                                child: const Text('Rename'),
                              ),
                              TextButton(
                                onPressed: () => _remove(device),
                                child: const Text('Remove'),
                              ),
                            ],
                          ),
                        ],
                      ),
                    ),
                  if (_renameId != null) ...[
                    TextField(
                      key: const Key('rename-device-field'),
                      controller: _rename,
                      decoration: const InputDecoration(
                        labelText: 'New device name',
                        border: OutlineInputBorder(),
                      ),
                    ),
                    const SizedBox(height: 8),
                    OutlinedButton(
                      onPressed: _saveName,
                      child: const Text('Save name'),
                    ),
                  ],
                  const SizedBox(height: 8),
                  FilledButton(
                    onPressed: _showCode,
                    child: const Text('Add a device'),
                  ),
                  if (_ticket != null) ...[
                    const SizedBox(height: 12),
                    Text(
                      _ticket!.code,
                      key: const Key('pairing-code'),
                      style: text.displaySmall,
                    ),
                    const SizedBox(height: 8),
                    Center(
                      child: QrImageView(
                        data: _ticket!.qrPayload,
                        size: 180,
                        backgroundColor: Colors.white,
                      ),
                    ),
                    const SizedBox(height: 8),
                    SelectableText(_ticket!.qrPayload),
                  ],
                  const SizedBox(height: 20),
                  Text('Pair this device', style: text.titleMedium),
                  const SizedBox(height: 8),
                  TextField(
                    key: const Key('pair-code-field'),
                    controller: _pairCode,
                    decoration: const InputDecoration(
                      labelText: 'Pairing code',
                      border: OutlineInputBorder(),
                    ),
                  ),
                  const SizedBox(height: 8),
                  TextField(
                    key: const Key('pair-name-field'),
                    controller: _pairName,
                    decoration: const InputDecoration(
                      labelText: 'Name this laptop',
                      border: OutlineInputBorder(),
                    ),
                  ),
                  const SizedBox(height: 8),
                  DropdownButton<String>(
                    key: const Key('pair-platform'),
                    isExpanded: true,
                    value: _pairPlatform,
                    items: const [
                      DropdownMenuItem(value: 'macos', child: Text('Mac')),
                      DropdownMenuItem(
                        value: 'windows',
                        child: Text('Windows'),
                      ),
                    ],
                    onChanged: (value) =>
                        setState(() => _pairPlatform = value ?? 'macos'),
                  ),
                  const SizedBox(height: 8),
                  CheckboxListTile(
                    contentPadding: EdgeInsets.zero,
                    value: _acceptFee,
                    onChanged: (value) =>
                        setState(() => _acceptFee = value ?? false),
                    title: const Text(
                      'Accept the extra-device or transfer fee',
                    ),
                    controlAffinity: ListTileControlAffinity.leading,
                  ),
                  OutlinedButton(
                    onPressed: _pair,
                    child: const Text('Pair laptop'),
                  ),
                  const SizedBox(height: 20),
                  Text('Ask the laptop', style: text.titleMedium),
                  const SizedBox(height: 8),
                  Text(
                    'The phone sends a signed command through the relay. The laptop confirms anything risky, runs it, and the result comes back here, including when you are away from home.',
                    style: text.bodyMedium,
                  ),
                  const SizedBox(height: 8),
                  DropdownButton<String>(
                    key: const Key('laptop-device-field'),
                    isExpanded: true,
                    value: _laptopValue(),
                    hint: const Text('Choose a laptop'),
                    items: [
                      for (final laptop in _devices.where(
                        (item) =>
                            item.role == 'laptop' &&
                            item.trusted &&
                            !item.revoked,
                      ))
                        DropdownMenuItem(
                          value: laptop.id,
                          child: Text(laptop.name),
                        ),
                    ],
                    onChanged: (value) => setState(() => _targetId = value),
                  ),
                  const SizedBox(height: 8),
                  TextField(
                    key: const Key('laptop-command-field'),
                    controller: _command,
                    decoration: const InputDecoration(
                      labelText: 'Command',
                      border: OutlineInputBorder(),
                    ),
                  ),
                  const SizedBox(height: 8),
                  FilledButton(
                    onPressed: _send,
                    child: const Text('Send to laptop'),
                  ),
                  if (_status != null) ...[
                    const SizedBox(height: 12),
                    Text(
                      _status!,
                      key: const Key('relay-status'),
                      style: text.bodyLarge,
                    ),
                  ],
                  if (_error != null) ...[
                    const SizedBox(height: 12),
                    Text(
                      _error!,
                      style: text.bodyLarge?.copyWith(
                        color: Theme.of(context).colorScheme.error,
                      ),
                    ),
                  ],
                  const SizedBox(height: 20),
                  Text('Household', style: text.titleMedium),
                  const SizedBox(height: 8),
                  Text(
                    'Each person keeps a separate assistant, memory, and permissions. A shared space stays off until this household opts in.',
                    style: text.bodyMedium,
                  ),
                  const SizedBox(height: 8),
                  TextField(
                    key: const Key('household-name'),
                    controller: _householdName,
                    decoration: const InputDecoration(
                      labelText: 'Household name',
                      border: OutlineInputBorder(),
                    ),
                  ),
                  const SizedBox(height: 8),
                  OutlinedButton(
                    onPressed: _createHousehold,
                    child: const Text('Create household'),
                  ),
                  const SizedBox(height: 12),
                  Text(
                    'A parent PIN of 4 to 8 digits is required to leave a child profile. Entering a child profile does not ask for it.',
                    style: text.bodyMedium,
                  ),
                  const SizedBox(height: 8),
                  TextField(
                    key: const Key('parent-pin'),
                    controller: _parentPin,
                    obscureText: true,
                    keyboardType: TextInputType.number,
                    decoration: const InputDecoration(
                      labelText: 'Parent PIN',
                      border: OutlineInputBorder(),
                    ),
                  ),
                  const SizedBox(height: 8),
                  OutlinedButton(
                    onPressed: _savePin,
                    child: const Text('Set parent PIN'),
                  ),
                  const SizedBox(height: 24),
                  Text('Your data', style: text.titleMedium),
                  const SizedBox(height: 8),
                  Text(
                    'Export downloads what this account stores. Reset personality keeps memory. Reset everything clears the name, voice, and memories and keeps the assistant id. Delete removes the account. Type RESET or DELETE in the box, then press the matching button.',
                    style: text.bodyMedium,
                  ),
                  const SizedBox(height: 8),
                  TextField(
                    key: const Key('privacy-confirmation'),
                    controller: _privacyConfirmation,
                    textCapitalization: TextCapitalization.characters,
                    decoration: const InputDecoration(
                      labelText: 'Type RESET or DELETE',
                      border: OutlineInputBorder(),
                    ),
                  ),
                  const SizedBox(height: 8),
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      OutlinedButton(
                        key: const Key('export-account'),
                        onPressed: _export,
                        child: const Text('Export'),
                      ),
                      OutlinedButton(
                        key: const Key('reset-personality'),
                        onPressed: _resetPersonality,
                        child: const Text('Reset personality'),
                      ),
                      OutlinedButton(
                        key: const Key('reset-everything'),
                        onPressed: _resetEverything,
                        child: const Text('Reset everything'),
                      ),
                      FilledButton(
                        key: const Key('delete-account'),
                        onPressed: _erase,
                        child: const Text('Delete account'),
                      ),
                    ],
                  ),
                  const SizedBox(height: 16),
                  OutlinedButton(
                    key: const Key('open-background'),
                    onPressed: () {
                      Navigator.of(context).push(
                        MaterialPageRoute<void>(
                          builder: (_) => BackgroundScreen(mode: BackgroundMode()),
                        ),
                      );
                    },
                    child: const Text('Background'),
                  ),
                  const SizedBox(height: 8),
                  OutlinedButton(
                    key: const Key('open-meetings'),
                    onPressed: () {
                      Navigator.of(context).push(
                        MaterialPageRoute<void>(
                          builder: (_) => MeetingsScreen(assistant: MeetingAssistant()),
                        ),
                      );
                    },
                    child: const Text('Meetings'),
                  ),
                  const SizedBox(height: 8),
                  OutlinedButton(
                    key: const Key('open-knowledge'),
                    onPressed: () {
                      Navigator.of(context).push(
                        MaterialPageRoute<void>(
                          builder: (_) => KnowledgeScreen(store: WorkKnowledge()),
                        ),
                      );
                    },
                    child: const Text('What Jerry knows'),
                  ),
                  const SizedBox(height: 8),
                  OutlinedButton(
                    key: const Key('open-desk'),
                    onPressed: () {
                      final voice = LiveVoiceSession()..startListening();
                      final plan = planAgent('find the tracker');
                      Navigator.of(context).push(
                        MaterialPageRoute<void>(
                          builder: (_) => DeskScreen(
                            phase: voice.phase.name,
                            matches: plan.steps.map((step) => step.narration).toList(),
                          ),
                        ),
                      );
                    },
                    child: const Text('Desk'),
                  ),
                  const SizedBox(height: 8),
                  OutlinedButton(
                    key: const Key('open-voices'),
                    onPressed: () {
                      Navigator.of(context).push(
                        MaterialPageRoute<void>(builder: (_) => VoicePickerScreen(relay: RelayVoice())),
                      );
                    },
                    child: const Text('Voices'),
                  ),
                  const SizedBox(height: 8),
                  TextButton(
                    onPressed: _leaveAccount,
                    child: const Text('Sign out'),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }

  String? _laptopValue() {
    final laptops = _devices.where(
      (item) => item.role == 'laptop' && item.trusted && !item.revoked,
    );
    if (_targetId != null && laptops.any((item) => item.id == _targetId)) {
      return _targetId;
    }
    return null;
  }

  void _saveRelayUrl() {
    final token = _pairToken.text.trim();
    if (token.isNotEmpty) {
      widget.relay?.pairToken = token;
    }
    var url = _relayUrl.text.trim();
    if (url.isEmpty) {
      return;
    }
    if (!url.contains('://')) {
      url = 'http://$url';
    }
    widget.relay?.baseUrl = url;
    final api = widget.api;
    if (api is HttpJerryApi) {
      api.baseUrl = url;
    }
    widget.onRelayUrl?.call(url);
    setState(() => _status = 'Relay set to $url. Pairing uses this address.');
  }

  Future<void> _loadRelay() async {
    if (widget.session.role != 'laptop') {
      return;
    }
    try {
      final rows = await widget.api.relayInbox(widget.session);
      if (!mounted) {
        return;
      }
      setState(() {
        _waiting = [
          for (final row in rows)
            if (row['status'] == 'awaiting_confirmation' ||
                row['status'] == 'queued')
              row,
        ];
      });
    } on ApiException {
      // A phone has no laptop inbox.
    }
  }

  Future<void> _confirmLaptop(Map<String, dynamic> command) async {
    final id = command['command_id']?.toString() ?? '';
    final name = command['name']?.toString() ?? '';
    final args = command['args'];
    final to = args is Map ? args['to']?.toString() ?? '' : '';
    final body = command['result']?.toString() ?? name;
    final sending = name == 'email_file' || name == 'send_file';
    final allowed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(
          sending ? 'Send this from the laptop?' : 'Run this on the laptop?',
        ),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(to.isEmpty ? name : 'To $to'),
            const SizedBox(height: 8),
            Text(body),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Not now'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: Text(sending ? 'Send' : 'Run it'),
          ),
        ],
      ),
    );
    if (allowed != true || !mounted) {
      return;
    }
    final prepared = await _applyLocal(command);
    if (!prepared.ok) {
      return;
    }
    try {
      await widget.api.confirmRelay(widget.session, id);
      final done = await widget.api.executeRelay(
        widget.session,
        id,
        result: prepared.reported,
        fileId: prepared.fileId,
      );
      setState(
        () => _status = done['result']?.toString() ?? 'The laptop ran that.',
      );
      await _loadRelay();
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
  }

  Future<void> _runQueued(Map<String, dynamic> command) async {
    final id = command['command_id']?.toString() ?? '';
    final prepared = await _applyLocal(command);
    if (!prepared.ok) {
      return;
    }
    try {
      final done = await widget.api.executeRelay(
        widget.session,
        id,
        result: prepared.reported,
        fileId: prepared.fileId,
      );
      setState(
        () => _status = done['result']?.toString() ?? 'The laptop ran that.',
      );
      await _loadRelay();
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
  }

  Future<({bool ok, String? reported, String? fileId})> _applyLocal(
    Map<String, dynamic> command,
  ) async {
    final name = command['name']?.toString() ?? '';
    final args = <String, String>{};
    final raw = command['args'];
    if (raw is Map) {
      for (final entry in raw.entries) {
        args['${entry.key}'] = '${entry.value}';
      }
    }
    if (fileCatalogCommands.contains(name)) {
      return _applyFile(name, args);
    }
    if (name == 'list_running' || name == 'battery_status') {
      final reported = name == 'list_running'
          ? await reportRunning()
          : await reportBattery();
      return (ok: true, reported: reported, fileId: null);
    }
    if (name == 'show_screenshot') {
      final bytes = await captureScreenshot();
      if (bytes == null) {
        return (ok: true, reported: null, fileId: null);
      }
      try {
        final uploaded = await widget.api.uploadRelayFile(
          widget.session,
          name: 'jerry-screen.png',
          bytes: bytes,
        );
        return (
          ok: true,
          reported: null,
          fileId: uploaded['file_id']?.toString(),
        );
      } on ApiException catch (error) {
        if (mounted) {
          setState(() => _error = error.message);
        }
        return (ok: false, reported: null, fileId: null);
      }
    }
    if (!localDeviceCommands.contains(name)) {
      return (ok: true, reported: null, fileId: null);
    }
    final outcome = await _local.perform(name, args);
    if (!outcome.ok && mounted) {
      setState(() => _error = outcome.message);
    }
    return (ok: outcome.ok, reported: null, fileId: null);
  }

  Future<({bool ok, String? reported, String? fileId})> _applyFile(
    String name,
    Map<String, String> args,
  ) async {
    final act = applyFileCommand(_files, name, args);
    if (!act.ok) {
      if (mounted) {
        setState(() => _error = act.message);
      }
      return (ok: false, reported: null, fileId: null);
    }
    if (name == 'create_folder') {
      final roots = _files.folderPaths.values
          .where((path) => path.trim().isNotEmpty)
          .toList();
      if (roots.length == 1) {
        await createDirectory(roots.single, args['name'] ?? '');
      }
    }
    if (name == 'move_file' && act.path != null) {
      final folder = _files.folderPaths[args['folder'] ?? ''];
      if (folder != null) {
        await placeFile(act.path!, folder, args['name'] ?? '');
      }
    }
    if (name == 'rename_file' && act.path != null) {
      String? parent;
      for (final file in _files.files) {
        if (file.path == act.path) {
          parent = _files.folderPaths[file.folder];
          break;
        }
      }
      if (parent != null) {
        await placeFile(act.path!, parent, args['to'] ?? '');
      }
    }
    if ((name == 'open_file' || name == 'reveal_file') && act.path != null) {
      final outcome = await _local.perform(name, {...args, 'path': act.path!});
      if (!outcome.ok && mounted) {
        setState(() => _error = outcome.message);
        return (ok: false, reported: null, fileId: null);
      }
    }
    if (name == 'copy_file' && act.path != null && act.bytesName != null) {
      final bytes = await readFileBytes(act.path!);
      if (bytes != null) {
        try {
          await widget.api.uploadRelayFile(
            widget.session,
            name: act.bytesName!,
            bytes: bytes,
          );
        } on ApiException catch (error) {
          if (mounted) {
            setState(() => _error = error.message);
          }
          return (ok: false, reported: null, fileId: null);
        }
      }
    }
    return (ok: true, reported: null, fileId: null);
  }

  Future<void> _loadPower() async {
    try {
      final enabled = await widget.api.devicePower(widget.session);
      if (!mounted) {
        return;
      }
      setState(() {
        _power = enabled;
        _local.powerEnabled = enabled;
      });
    } on ApiException {
      // Power stays off when the account cannot be read.
    }
  }

  Future<void> _loadDevices() async {
    try {
      final roster = await widget.api.listDevices(widget.session);
      if (!mounted) {
        return;
      }
      setState(() {
        _devices = roster.devices;
        _targetId = roster.defaultTargetId ?? _targetId;
        _error = null;
      });
    } on ApiException catch (error) {
      if (mounted) {
        setState(() => _error = error.message);
      }
    }
  }

  Future<void> _saveName() async {
    final id = _renameId;
    if (id == null) {
      return;
    }
    try {
      await widget.api.renameDevice(widget.session, id, _rename.text.trim());
      setState(() {
        _renameId = null;
        _status = 'Device renamed.';
        _error = null;
      });
      await _loadDevices();
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
  }

  Future<void> _remove(AccountDevice device) async {
    try {
      await widget.api.revokeDevice(widget.session, device.id);
      if (device.id == widget.session.deviceId) {
        _leaveAccount();
        return;
      }
      setState(() {
        _status = '${device.name} was removed. Its seat has lapsed.';
        _error = null;
      });
      await _loadDevices();
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
  }

  Future<void> _showCode() async {
    try {
      final ticket = await widget.api.createPairingCode(widget.session);
      setState(() {
        _ticket = ticket;
        _error = null;
      });
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
  }

  Future<void> _pair() async {
    try {
      await widget.api.pair(
        code: _pairCode.text.trim(),
        deviceName: _pairName.text.trim().isEmpty
            ? 'Laptop'
            : _pairName.text.trim(),
        platform: _pairPlatform,
        acceptFee: _acceptFee,
      );
      setState(() {
        _status = 'Laptop paired. It now shares this account.';
        _error = null;
      });
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
  }

  Future<void> _savePin() async {
    try {
      await widget.api.setParentPin(widget.session, _parentPin.text.trim());
      setState(() {
        _status = 'Parent PIN saved.';
        _error = null;
      });
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
  }

  Future<void> _export() async {
    try {
      final exported = await widget.api.exportAccount(widget.session);
      final email =
          (exported['account'] as Map?)?['email'] ?? widget.session.email;
      final memories = exported['memories'];
      final count = memories is List ? memories.length : 0;
      setState(() {
        _status =
            'Exported $email. $count ${count == 1 ? 'memory' : 'memories'} included. No password is in the file.';
        _error = null;
      });
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
  }

  Future<void> _resetPersonality() async {
    try {
      final message = await widget.api.resetPersonality(
        widget.session,
        _privacyConfirmation.text.trim(),
      );
      setState(() {
        _status = message;
        _error = null;
      });
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
  }

  Future<void> _resetEverything() async {
    try {
      final message = await widget.api.resetEverything(
        widget.session,
        _privacyConfirmation.text.trim(),
      );
      setState(() {
        _status = message;
        _error = null;
      });
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
  }

  Future<void> _erase() async {
    try {
      final message = await widget.api.eraseAccount(
        widget.session,
        _privacyConfirmation.text.trim(),
      );
      if (!mounted) {
        return;
      }
      setState(() => _status = message);
      _leaveAccount();
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
  }

  Future<void> _createHousehold() async {
    try {
      final household = await widget.api.createHousehold(
        widget.session,
        _householdName.text.trim(),
      );
      setState(() {
        _status =
            '${household.name} is ready. ${household.memberCount} profile so far. Add a child or another adult from a paired device.';
        _error = null;
      });
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
  }

  Future<void> _send() async {
    final target = _laptopValue();
    final parsed = _parse(_command.text.trim());
    if (target == null) {
      setState(() => _error = 'Pick a laptop first.');
      return;
    }
    if (parsed == null) {
      setState(
        () => _error =
            'Say a direct command, such as “Find budget.pdf on my laptop.”',
      );
      return;
    }
    try {
      final sent = await widget.api.sendCommand(
        session: widget.session,
        targetDeviceId: target,
        name: parsed.$1,
        args: parsed.$2,
        utterance: _command.text.trim(),
      );
      final done = await widget.api.fetchCommand(
        widget.session,
        sent.commandId,
      );
      setState(() {
        _status = done.result ?? 'The laptop has the command (${sent.status}).';
        _error = null;
      });
    } on ApiException catch (error) {
      setState(() => _error = error.message);
    }
  }

  (String, Map<String, String>)? _parse(String text) {
    final parsed = parseDirectCommand(text);
    if (parsed == null) {
      return null;
    }
    return (parsed.name, parsed.args);
  }
}

class _QuickTile extends StatelessWidget {
  const _QuickTile({
    required this.tileKey,
    required this.icon,
    required this.label,
    required this.onTap,
    this.caption,
  });

  final Key tileKey;
  final IconData icon;
  final String label;
  final String? caption;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 4),
        child: Material(
          color: JerryHud.panel,
          borderRadius: BorderRadius.circular(16),
          child: InkWell(
            key: tileKey,
            borderRadius: BorderRadius.circular(16),
            onTap: onTap,
            child: Padding(
              padding: const EdgeInsets.symmetric(vertical: 10, horizontal: 4),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(icon, size: 22, color: JerryHud.cyan),
                  const SizedBox(height: 6),
                  Text(
                    label,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      fontSize: 12,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                  if (caption != null)
                    Text(
                      caption!,
                      maxLines: 1,
                      style: const TextStyle(
                        fontSize: 10,
                        color: JerryHud.mute,
                      ),
                    ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _LaptopReview extends StatelessWidget {
  const _LaptopReview({required this.command, required this.onConfirm});

  final Map<String, dynamic> command;
  final VoidCallback onConfirm;

  @override
  Widget build(BuildContext context) {
    final args = command['args'];
    final to = args is Map ? args['to']?.toString() ?? '' : '';
    final name = args is Map ? args['name']?.toString() ?? '' : '';
    final body = command['result']?.toString() ?? '';
    final queued = command['status'] == 'queued';
    final sending =
        command['name'] == 'email_file' || command['name'] == 'send_file';
    final label = queued
        ? 'Run'
        : (sending ? 'Review and send' : 'Review and confirm');
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(to.isEmpty ? 'Confirm ${command['name']}' : 'To $to'),
        if (name.isNotEmpty) Text(name),
        if (body.isNotEmpty) Text(body),
        const SizedBox(height: 8),
        FilledButton(
          key: Key('laptop-run-${command['command_id']}'),
          onPressed: onConfirm,
          child: Text(label),
        ),
      ],
    );
  }
}
