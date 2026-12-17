package app.jerry.jerry

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.Bundle
import android.os.IBinder
import android.os.PowerManager
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.TextToSpeech
import java.util.Calendar
import java.util.Locale

/** Foreground microphone service. It restarts after reboot only when the owner opted in. */
class WakeForegroundService : Service() {
    private var wakeLock: PowerManager.WakeLock? = null
    private var recognizer: SpeechRecognizer? = null
    private var tts: TextToSpeech? = null
    private var ttsReady = false
    private var awaitingCommand = false
    private var listening = false

    private val micFlag = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) {
            if (WakeBoot.flutterOwnsMic) {
                stopRecognizer()
            } else {
                startRecognizer()
            }
        }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        val filter = IntentFilter(WakeBoot.MIC_ACTION)
        val controlsFilter = IntentFilter().apply {
            addAction(WakeBoot.ACTION_PAUSE)
            addAction(WakeBoot.ACTION_STOP)
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            registerReceiver(micFlag, filter, RECEIVER_NOT_EXPORTED)
            registerReceiver(controls, controlsFilter, RECEIVER_NOT_EXPORTED)
        } else {
            registerReceiver(micFlag, filter)
            registerReceiver(controls, controlsFilter)
        }
        tts = TextToSpeech(applicationContext) { status ->
            ttsReady = status == TextToSpeech.SUCCESS
            if (ttsReady) {
                tts?.language = Locale.US
                applyMaleVoice()
            }
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val manager = getSystemService(NotificationManager::class.java)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(CHANNEL, "Wake phrase", NotificationManager.IMPORTANCE_LOW)
            channel.description = "Shown while JERRY is listening for the wake phrase."
            manager.createNotificationChannel(channel)
        }
        val notification = notification()
        if (checkSelfPermission(android.Manifest.permission.RECORD_AUDIO) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
            stopSelf()
            return START_NOT_STICKY
        }
        try {
            if (Build.VERSION.SDK_INT >= 34) {
                startForeground(NOTIFICATION_ID, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE)
            } else {
                startForeground(NOTIFICATION_ID, notification)
            }
        } catch (_: SecurityException) {
            stopSelf()
            return START_NOT_STICKY
        }
        val power = getSystemService(PowerManager::class.java)
        if (wakeLock == null) {
            wakeLock = power.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "jerry:wake").apply {
                setReferenceCounted(false)
            }
        }
        if (wakeLock?.isHeld != true) {
            wakeLock?.acquire(12 * 60 * 60 * 1000L)
        }
        if (!WakeBoot.flutterOwnsMic) {
            startRecognizer()
        }
        return START_STICKY
    }

    override fun onDestroy() {
        stopRecognizer()
        tts?.shutdown()
        if (wakeLock?.isHeld == true) {
            wakeLock?.release()
        }
        try {
            unregisterReceiver(micFlag)
        } catch (_: Exception) {
        }
        try {
            unregisterReceiver(controls)
        } catch (_: Exception) {
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.N) {
            stopForeground(STOP_FOREGROUND_REMOVE)
        } else {
            @Suppress("DEPRECATION")
            stopForeground(true)
        }
        super.onDestroy()
    }

    private fun notification(): Notification {
        val launch = packageManager.getLaunchIntentForPackage(packageName)
        val pending = PendingIntent.getActivity(
            this,
            0,
            launch,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            Notification.Builder(this, CHANNEL)
        } else {
            Notification.Builder(this)
        }
        val paused = getSharedPreferences(WakeBoot.PREFS, MODE_PRIVATE).getBoolean(WakeBoot.PAUSED, false)
        val pause = PendingIntent.getBroadcast(
            this,
            1,
            Intent(WakeBoot.ACTION_PAUSE).setPackage(packageName),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        val stop = PendingIntent.getBroadcast(
            this,
            2,
            Intent(WakeBoot.ACTION_STOP).setPackage(packageName),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        return builder
            .setContentTitle(if (paused) "Jerry is paused" else "Jerry is active in the background")
            .setContentText("Say Hi Jerry, Hey Jerry, or Jerry. Pause or stop from this notification.")
            .setSmallIcon(android.R.drawable.ic_btn_speak_now)
            .setContentIntent(pending)
            .setOngoing(true)
            .addAction(Notification.Action.Builder(null, if (paused) "Resume" else "Pause", pause).build())
            .addAction(Notification.Action.Builder(null, "Stop", stop).build())
            .build()
    }

    private val controls = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) {
            when (intent?.action) {
                WakeBoot.ACTION_PAUSE -> togglePause()
                WakeBoot.ACTION_STOP -> {
                    getSharedPreferences(WakeBoot.PREFS, MODE_PRIVATE).edit()
                        .putBoolean(WakeBoot.ENABLED, false)
                        .putBoolean(WakeBoot.PAUSED, false)
                        .apply()
                    stopSelf()
                }
            }
        }
    }

    private fun togglePause() {
        val prefs = getSharedPreferences(WakeBoot.PREFS, MODE_PRIVATE)
        val paused = !prefs.getBoolean(WakeBoot.PAUSED, false)
        prefs.edit().putBoolean(WakeBoot.PAUSED, paused).apply()
        if (paused) {
            stopRecognizer()
        } else if (!WakeBoot.flutterOwnsMic) {
            startRecognizer()
        }
        val manager = getSystemService(NotificationManager::class.java)
        manager.notify(NOTIFICATION_ID, notification())
    }

    private fun startRecognizer() {
        val paused = getSharedPreferences(WakeBoot.PREFS, MODE_PRIVATE).getBoolean(WakeBoot.PAUSED, false)
        if (paused || listening || WakeBoot.flutterOwnsMic || !SpeechRecognizer.isRecognitionAvailable(this)) {
            return
        }
        val prefs = getSharedPreferences(WakeBoot.PREFS, MODE_PRIVATE)
        if (prefs.getString(WakeBoot.PHRASE, "").isNullOrBlank()) {
            return
        }
        val engine = recognizer ?: SpeechRecognizer.createSpeechRecognizer(this).also { created ->
            created.setRecognitionListener(listener)
            recognizer = created
        }
        val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, false)
            putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
        }
        listening = true
        try {
            engine.startListening(intent)
        } catch (_: Exception) {
            listening = false
        }
    }

    private fun stopRecognizer() {
        listening = false
        awaitingCommand = false
        try {
            recognizer?.stopListening()
            recognizer?.cancel()
            recognizer?.destroy()
        } catch (_: Exception) {
        }
        recognizer = null
    }

    private val listener = object : RecognitionListener {
        override fun onReadyForSpeech(params: Bundle?) {}
        override fun onBeginningOfSpeech() {}
        override fun onRmsChanged(rmsdB: Float) {}
        override fun onBufferReceived(buffer: ByteArray?) {}
        override fun onEndOfSpeech() {}
        override fun onError(error: Int) {
            listening = false
            startRecognizer()
        }

        override fun onResults(results: Bundle?) {
            listening = false
            val heard = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull().orEmpty()
            handle(heard)
            if (!WakeBoot.flutterOwnsMic) {
                startRecognizer()
            }
        }

        override fun onPartialResults(partialResults: Bundle?) {}
        override fun onEvent(eventType: Int, params: Bundle?) {}
    }

    private fun handle(heard: String) {
        val prefs = getSharedPreferences(WakeBoot.PREFS, MODE_PRIVATE)
        val phrase = prefs.getString(WakeBoot.PHRASE, "") ?: ""
        val command = if (awaitingCommand) {
            awaitingCommand = false
            heard.trim()
        } else {
            commandAfter(heard, phrase) ?: return
        }
        if (command.isEmpty()) {
            awaitingCommand = true
            MainActivity.markWakeLaunch()
            val opened = openJerry()
            if (!opened) {
                speak(greeting())
            }
            return
        }
        if (needsUnlock(command)) {
            speak("Unlock to confirm that. I won't do it until you do.")
            return
        }
        if (!MainActivity.deliver(command)) {
            prefs.edit().putString(WakeBoot.PENDING, command).apply()
            MainActivity.markWakeLaunch()
            openJerry()
        }
    }

    private fun greeting(): String {
        val stored = getSharedPreferences(WakeBoot.PREFS, MODE_PRIVATE).getString(WakeBoot.GREETING, "") ?: ""
        return homeGreeting(stored, Calendar.getInstance().get(Calendar.HOUR_OF_DAY))
    }

    private fun openJerry(): Boolean {
        val launch = packageManager.getLaunchIntentForPackage(packageName) ?: return false
        launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_REORDER_TO_FRONT)
        launch.putExtra(WakeBoot.EXTRA, true)
        return try {
            startActivity(launch)
            true
        } catch (_: Exception) {
            false
        }
    }

    private fun speak(line: String) {
        if (!ttsReady) {
            return
        }
        applyMaleVoice()
        tts?.speak(line, TextToSpeech.QUEUE_FLUSH, null, "jerry-wake")
    }

    private fun applyMaleVoice() {
        val voiceId = getSharedPreferences(WakeBoot.PREFS, MODE_PRIVATE).getString(WakeBoot.VOICE, "") ?: ""
        if (voiceId.isNotEmpty() && voiceId != "male") {
            return
        }
        val male = tts?.voices?.firstOrNull { voice ->
            val name = voice.name.lowercase()
            name.contains("male") || name.contains("-rjs") || name.contains("-iom") || name.contains("-iol")
        }
        if (male != null) {
            tts?.voice = male
        }
    }

    companion object {
        private const val CHANNEL = "jerry.wake"
        private const val NOTIFICATION_ID = 42
        private val sensitive = listOf(
            "post", "apply", "call", "buy", "purchase", "pay", "delete", "reset",
            "forget", "send", "email", "record", "transfer", "order", "auto",
        )

        const val defaultGreeting = "Hi sir, how are you? What can I do for you?"

        fun homeGreeting(stored: String, hour: Int): String {
            val line = stored.trim().ifEmpty { defaultGreeting }
            if (line != defaultGreeting) {
                return line
            }
            val time = when {
                hour < 12 -> "Good morning."
                hour < 17 -> "Good afternoon."
                else -> "Good evening."
            }
            return "$time $line"
        }

        fun commandAfter(heard: String, phrase: String): String? {
            val trimmed = heard.trim()
            val spoken = trimmed.lowercase().replace(Regex("[.!?]+$"), "")
            if (spoken.isEmpty()) {
                return null
            }
            val wakes = linkedSetOf<String>()
            val stored = phrase.trim().lowercase()
            if (stored.isNotEmpty()) {
                wakes.add(stored)
            }
            wakes.add("hi jerry")
            wakes.add("hey jerry")
            wakes.add("jerry")
            val ordered = wakes.sortedByDescending { it.length }
            val suffix = Regex("[.!?]+$").find(trimmed)?.value?.length ?: 0
            val originalBody = trimmed.substring(0, trimmed.length - suffix)
            val boundary = Regex("^[.!?,]*($|\\s)")
            val leading = Regex("^[.!?,]+\\s*")
            for (wake in ordered) {
                if (spoken == wake) {
                    return ""
                }
                if (!spoken.startsWith(wake)) {
                    continue
                }
                val rest = spoken.substring(wake.length)
                if (!boundary.containsMatchIn(rest)) {
                    continue
                }
                val originalRest = originalBody.substring(wake.length)
                return leading.replace(originalRest, "").trim()
            }
            return null
        }

        fun needsUnlock(command: String): Boolean {
            val text = command.lowercase()
            return sensitive.any { Regex("\\b$it\\b").containsMatchIn(text) }
        }
    }
}

object WakeBoot {
    const val PREFS = "jerry.wake"
    const val ENABLED = "always_listening"
    const val START_ON_BOOT = "start_on_boot"
    const val PAUSED = "paused"
    const val ACTION_PAUSE = "app.jerry.WAKE_PAUSE"
    const val ACTION_STOP = "app.jerry.WAKE_STOP"
    const val PHRASE = "phrase"
    const val VOICE = "voice_id"
    const val GREETING = "greeting"
    const val PENDING = "pending_command"
    const val EXTRA = "jerry_resume_wake"
    const val MIC_ACTION = "app.jerry.WAKE_MIC"

    @Volatile
    var flutterOwnsMic: Boolean = false
}

class WakeBootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent?) {
        val action = intent?.action ?: return
        if (action != Intent.ACTION_BOOT_COMPLETED && action != Intent.ACTION_MY_PACKAGE_REPLACED) {
            return
        }
        val prefs = context.getSharedPreferences(WakeBoot.PREFS, Context.MODE_PRIVATE)
        val enabled = prefs.getBoolean(WakeBoot.ENABLED, false) || prefs.getBoolean(WakeBoot.START_ON_BOOT, false)
        if (!enabled) {
            return
        }
        val service = Intent(context, WakeForegroundService::class.java)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            context.startForegroundService(service)
        } else {
            context.startService(service)
        }
    }
}
