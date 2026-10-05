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
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            registerReceiver(micFlag, filter, RECEIVER_NOT_EXPORTED)
        } else {
            registerReceiver(micFlag, filter)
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
        if (Build.VERSION.SDK_INT >= 34) {
            startForeground(NOTIFICATION_ID, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE)
        } else {
            startForeground(NOTIFICATION_ID, notification)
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
        return builder
            .setContentTitle("JERRY is listening")
            .setContentText("The wake phrase stays on while this notification is here. Turn it off in the app.")
            .setSmallIcon(android.R.drawable.ic_btn_speak_now)
            .setContentIntent(pending)
            .setOngoing(true)
            .build()
    }

    private fun startRecognizer() {
        if (listening || WakeBoot.flutterOwnsMic || !SpeechRecognizer.isRecognitionAvailable(this)) {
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
            speak("Yes?")
            return
        }
        if (needsUnlock(command)) {
            speak("Unlock to confirm that. I won't do it until you do.")
            return
        }
        if (!MainActivity.deliver(command)) {
            prefs.edit().putString(WakeBoot.PENDING, command).apply()
            speak("Yes?")
            val launch = packageManager.getLaunchIntentForPackage(packageName)
            if (launch != null) {
                launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
                launch.putExtra(WakeBoot.EXTRA, true)
                try {
                    startActivity(launch)
                } catch (_: Exception) {
                }
            }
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
        val voiceId = getSharedPreferences(WakeBoot.PREFS, MODE_PRIVATE).getString(WakeBoot.VOICE, "")
        if (voiceId != "male") {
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

        fun commandAfter(heard: String, phrase: String): String? {
            val spoken = heard.trim().lowercase().replace(Regex("[.!?]+$"), "")
            val wake = phrase.trim().lowercase()
            if (wake.isEmpty() || spoken.isEmpty()) {
                return null
            }
            if (spoken == wake) {
                return ""
            }
            if (spoken.startsWith("$wake ")) {
                return heard.trim().substring(phrase.trim().length).trim()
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
    const val PHRASE = "phrase"
    const val VOICE = "voice_id"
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
        val enabled = context.getSharedPreferences(WakeBoot.PREFS, Context.MODE_PRIVATE)
            .getBoolean(WakeBoot.ENABLED, false)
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
