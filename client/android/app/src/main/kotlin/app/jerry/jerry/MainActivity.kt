package app.jerry.jerry

import android.Manifest
import android.app.KeyguardManager
import android.app.NotificationManager
import android.content.Intent
import android.content.pm.PackageManager
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraManager
import android.media.AudioManager
import android.net.Uri
import android.os.Build
import android.provider.AlarmClock
import android.provider.CalendarContract
import android.provider.Settings
import android.telephony.SmsManager
import android.view.KeyEvent
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodCall
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {
    private var calendarResult: MethodChannel.Result? = null
    private var oauthRedirect: String? = null

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        val data = intent.dataString ?: return
        if (data.startsWith("app.jerry.jerry://oauth") || data.startsWith("app.jerry.jerry:/oauth")) {
            oauthRedirect = data
        }
    }

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        val channel = MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "jerry/device")
        wakeChannel = channel
        intent?.dataString?.let { data ->
            if (data.startsWith("app.jerry.jerry://oauth") || data.startsWith("app.jerry.jerry:/oauth")) {
                oauthRedirect = data
            }
        }
        channel.setMethodCallHandler { call, result ->
            when (call.method) {
                "setWakeBoot" -> {
                    val enabled = call.argument<Boolean>("enabled") ?: false
                    getSharedPreferences(WakeBoot.PREFS, MODE_PRIVATE).edit().putBoolean(WakeBoot.ENABLED, enabled).apply()
                    result.success(enabled)
                }
                "setWakePhrase" -> {
                    val phrase = call.argument<String>("phrase") ?: ""
                    val voiceId = call.argument<String>("voiceId") ?: ""
                    val greeting = call.argument<String>("greeting") ?: ""
                    getSharedPreferences(WakeBoot.PREFS, MODE_PRIVATE).edit()
                        .putString(WakeBoot.PHRASE, phrase)
                        .putString(WakeBoot.VOICE, voiceId)
                        .putString(WakeBoot.GREETING, greeting)
                        .apply()
                    result.success(true)
                }
                "requestWakePermissions" -> requestWakePermissions(result)
                "consumeWakeLaunch" -> {
                    result.success(wakeLaunch)
                    wakeLaunch = false
                }
                "openExternal" -> {
                    val url = call.argument<String>("url") ?: ""
                    openExternal(url, result)
                }
                "dial" -> {
                    val number = call.argument<String>("number") ?: ""
                    openDialer(number, result)
                }
                "composeSms" -> {
                    val recipient = call.argument<String>("recipient") ?: ""
                    val body = call.argument<String>("body") ?: ""
                    composeSms(recipient, body)
                    result.success(true)
                }
                "setFlutterListening" -> {
                    val enabled = call.argument<Boolean>("enabled") ?: false
                    WakeBoot.flutterOwnsMic = enabled
                    sendBroadcast(Intent(WakeBoot.MIC_ACTION).setPackage(packageName))
                    result.success(enabled)
                }
                "takePendingWake" -> {
                    val prefs = getSharedPreferences(WakeBoot.PREFS, MODE_PRIVATE)
                    val pending = prefs.getString(WakeBoot.PENDING, "") ?: ""
                    prefs.edit().remove(WakeBoot.PENDING).apply()
                    result.success(pending)
                }
                "isDeviceLocked" -> {
                    val locked = getSystemService(KeyguardManager::class.java).isKeyguardLocked
                    result.success(locked)
                }
                "requestUnlock" -> {
                    val manager = getSystemService(KeyguardManager::class.java)
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                        manager.requestDismissKeyguard(this, null)
                    }
                    result.success(true)
                }
                "startWakeService" -> {
                    val intent = Intent(this, WakeForegroundService::class.java)
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                        startForegroundService(intent)
                    } else {
                        startService(intent)
                    }
                    result.success(true)
                }
                "stopWakeService" -> {
                    stopService(Intent(this, WakeForegroundService::class.java))
                    result.success(true)
                }
                "setStartOnBoot" -> {
                    val enabled = call.argument<Boolean>("enabled") ?: false
                    getSharedPreferences(WakeBoot.PREFS, MODE_PRIVATE)
                        .edit()
                        .putBoolean(WakeBoot.START_ON_BOOT, enabled)
                        .apply()
                    result.success(enabled)
                }
                "setWakePaused" -> {
                    val paused = call.argument<Boolean>("paused") ?: false
                    getSharedPreferences(WakeBoot.PREFS, MODE_PRIVATE)
                        .edit()
                        .putBoolean(WakeBoot.PAUSED, paused)
                        .apply()
                    result.success(paused)
                }
                "requestBatteryExemption" -> {
                    val intent = Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS)
                        .setData(Uri.parse("package:$packageName"))
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    try {
                        startActivity(intent)
                        result.success(true)
                    } catch (error: Exception) {
                        result.success(false)
                    }
                }
                "setAlarm" -> {
                    val hour = call.argument<Int>("hour") ?: 0
                    val minute = call.argument<Int>("minute") ?: 0
                    val title = call.argument<String>("title") ?: "Alarm"
                    val intent = Intent(AlarmClock.ACTION_SET_ALARM).apply {
                        putExtra(AlarmClock.EXTRA_HOUR, hour)
                        putExtra(AlarmClock.EXTRA_MINUTES, minute)
                        putExtra(AlarmClock.EXTRA_MESSAGE, title)
                        putExtra(AlarmClock.EXTRA_SKIP_UI, true)
                        addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    }
                    try {
                        startActivity(intent)
                        result.success(true)
                    } catch (error: Exception) {
                        result.error("alarm", error.message, null)
                    }
                }
                "requestCalendar" -> requestCalendar(result)
                "listCalendar" -> result.success(listCalendar())
                "sendSms" -> {
                    val recipient = call.argument<String>("recipient") ?: ""
                    val body = call.argument<String>("body") ?: ""
                    sendSms(recipient, body, result)
                }
                "setNotificationAccess" -> {
                    val enabled = call.argument<Boolean>("enabled") ?: false
                    getSharedPreferences("jerry.messages", MODE_PRIVATE)
                        .edit()
                        .putBoolean("notification_access", enabled)
                        .apply()
                    if (enabled) {
                        startActivity(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                    }
                    result.success(enabled)
                }
                "openSettings" -> {
                    openSettings(call.argument<String>("page") ?: "general")
                    result.success(true)
                }
                "deviceControl" -> deviceControl(call, result)
                "screenPermitted" -> result.success(screenPermitted())
                "openScreenSettings" -> {
                    startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                    result.success(true)
                }
                "setScreenEnabled" -> {
                    val enabled = call.argument<Boolean>("enabled") ?: false
                    getSharedPreferences(ScreenControlService.PREFS, MODE_PRIVATE)
                        .edit()
                        .putBoolean(ScreenControlService.ENABLED, enabled)
                        .apply()
                    if (!enabled) {
                        ScreenControlService.instance?.hideIndicator()
                    }
                    result.success(enabled)
                }
                "screenCapture" -> result.success(ScreenControlService.instance?.snapshot() ?: emptyMap<String, Any?>())
                "screenFrame" -> result.success(null)
                "screenPerform" -> {
                    val service = ScreenControlService.instance
                    if (service == null) {
                        result.success(false)
                    } else {
                        val kind = call.argument<String>("kind") ?: ""
                        val nodeId = call.argument<String>("nodeId") ?: ""
                        val text = call.argument<String>("text") ?: ""
                        val x = (call.argument<Number>("x") ?: 0).toFloat()
                        val y = (call.argument<Number>("y") ?: 0).toFloat()
                        result.success(service.perform(kind, nodeId, text, x, y))
                    }
                }
                "screenIndicator" -> {
                    val label = call.argument<String>("label") ?: ""
                    ScreenControlService.instance?.showIndicator(label)
                    result.success(true)
                }
                "screenStop" -> {
                    ScreenControlService.instance?.perform("clear", "", "", 0f, 0f)
                    result.success(true)
                }
                "addCalendar" -> {
                    val title = call.argument<String>("title") ?: ""
                    val start = (call.argument<Number>("startMillis") ?: 0).toLong()
                    val intent = Intent(Intent.ACTION_INSERT).apply {
                        data = CalendarContract.Events.CONTENT_URI
                        putExtra(CalendarContract.Events.TITLE, title)
                        putExtra(CalendarContract.EXTRA_EVENT_BEGIN_TIME, start)
                        putExtra(CalendarContract.EXTRA_EVENT_END_TIME, start + 30 * 60 * 1000)
                        addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    }
                    try {
                        startActivity(intent)
                        result.success(true)
                    } catch (error: Exception) {
                        result.error("calendar", error.message, null)
                    }
                }
                "consumeOauthRedirect" -> {
                    val pending = oauthRedirect
                    oauthRedirect = null
                    result.success(pending)
                }
                else -> result.notImplemented()
            }
        }
    }

    private fun sendSms(recipient: String, body: String, result: MethodChannel.Result) {
        val granted = checkSelfPermission(Manifest.permission.SEND_SMS) == PackageManager.PERMISSION_GRANTED
        if (!granted) {
            composeSms(recipient, body)
            result.success(mapOf("mode" to "compose", "uri" to "sms:$recipient"))
            return
        }
        try {
            val manager = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                getSystemService(SmsManager::class.java)
            } else {
                @Suppress("DEPRECATION")
                SmsManager.getDefault()
            }
            manager.sendTextMessage(recipient, null, body, null, null)
            result.success(mapOf("mode" to "sent"))
        } catch (error: Exception) {
            composeSms(recipient, body)
            result.success(mapOf("mode" to "compose", "uri" to "sms:$recipient"))
        }
    }

    private fun composeSms(recipient: String, body: String) {
        val intent = Intent(Intent.ACTION_SENDTO, Uri.parse("sms:$recipient")).apply {
            putExtra("sms_body", body)
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        try {
            startActivity(intent)
        } catch (_: Exception) {
            // The review already happened. The system SMS app is the fallback when it exists.
        }
    }

    private fun screenPermitted(): Boolean {
        val enabled = Settings.Secure.getString(contentResolver, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES) ?: return false
        val flat = "$packageName/${ScreenControlService::class.java.name}"
        return enabled.split(':').any { it.equals(flat, ignoreCase = true) }
    }

    private fun openSettings(page: String) {
        val action = when (page) {
            "wifi" -> Settings.ACTION_WIFI_SETTINGS
            "bluetooth" -> Settings.ACTION_BLUETOOTH_SETTINGS
            "sound" -> Settings.ACTION_SOUND_SETTINGS
            "display" -> Settings.ACTION_DISPLAY_SETTINGS
            else -> Settings.ACTION_SETTINGS
        }
        startActivity(Intent(action).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    }

    private fun deviceControl(call: MethodCall, result: MethodChannel.Result) {
        val name = call.argument<String>("name") ?: ""
        val state = call.argument<String>("state") ?: "on"
        when (name) {
            "open_app" -> {
                val app = call.argument<String>("app") ?: ""
                if (launchApp(app)) result.success(true) else result.error("app", "No app named $app is installed.", null)
            }
            "set_volume" -> {
                val level = call.argument<String>("level")?.toIntOrNull()?.coerceIn(0, 100) ?: 50
                val audio = getSystemService(AudioManager::class.java)
                val max = audio.getStreamMaxVolume(AudioManager.STREAM_MUSIC)
                audio.setStreamVolume(AudioManager.STREAM_MUSIC, level * max / 100, 0)
                result.success(true)
            }
            "flashlight" -> {
                if (!setTorch(state == "on")) {
                    result.error("flashlight", "This phone has no flashlight JERRY can use.", null)
                } else {
                    result.success(true)
                }
            }
            "dnd" -> {
                if (Build.VERSION.SDK_INT < Build.VERSION_CODES.M) {
                    result.error("dnd", "Do Not Disturb needs Android 6 or newer.", null)
                    return
                }
                val manager = getSystemService(NotificationManager::class.java)
                if (!manager.isNotificationPolicyAccessGranted) {
                    startActivity(Intent(Settings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                    result.success(mapOf("mode" to "settings"))
                    return
                }
                manager.setInterruptionFilter(
                    if (state == "on") NotificationManager.INTERRUPTION_FILTER_NONE else NotificationManager.INTERRUPTION_FILTER_ALL,
                )
                result.success(true)
            }
            "media_play", "media_pause", "media_next" -> {
                val key = if (name == "media_next") KeyEvent.KEYCODE_MEDIA_NEXT else KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE
                val audio = getSystemService(AudioManager::class.java)
                audio.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_DOWN, key))
                audio.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_UP, key))
                result.success(true)
            }
            "open_settings" -> {
                openSettings(call.argument<String>("page") ?: "general")
                result.success(true)
            }
            else -> result.error("device", "That phone control is not available.", null)
        }
    }

    private fun launchApp(label: String): Boolean {
        val query = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
        val matches = packageManager.queryIntentActivities(query, 0)
        val named = matches.firstOrNull {
            it.loadLabel(packageManager).toString().equals(label, ignoreCase = true)
        } ?: matches.firstOrNull { it.activityInfo.packageName.equals(label, ignoreCase = true) }
        val launch = named?.activityInfo?.packageName?.let { packageManager.getLaunchIntentForPackage(it) }
            ?: packageManager.getLaunchIntentForPackage(label)
        if (launch == null) {
            return false
        }
        launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        startActivity(launch)
        return true
    }

    private fun setTorch(on: Boolean): Boolean {
        val camera = getSystemService(CameraManager::class.java) ?: return false
        val id = camera.cameraIdList.firstOrNull { candidate ->
            camera.getCameraCharacteristics(candidate).get(CameraCharacteristics.FLASH_INFO_AVAILABLE) == true
        } ?: return false
        return try {
            camera.setTorchMode(id, on)
            true
        } catch (_: Exception) {
            false
        }
    }

    private fun requestCalendar(result: MethodChannel.Result) {
        val read = checkSelfPermission(Manifest.permission.READ_CALENDAR) == PackageManager.PERMISSION_GRANTED
        val write = checkSelfPermission(Manifest.permission.WRITE_CALENDAR) == PackageManager.PERMISSION_GRANTED
        if (read && write) {
            result.success(true)
            return
        }
        calendarResult = result
        requestPermissions(arrayOf(Manifest.permission.READ_CALENDAR, Manifest.permission.WRITE_CALENDAR), CALENDAR_REQUEST)
    }

    private var wakePermissionResult: MethodChannel.Result? = null

    private fun requestWakePermissions(result: MethodChannel.Result) {
        val needed = mutableListOf<String>()
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            needed.add(Manifest.permission.RECORD_AUDIO)
        }
        if (Build.VERSION.SDK_INT >= 33 &&
            checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) {
            needed.add(Manifest.permission.POST_NOTIFICATIONS)
        }
        if (needed.isEmpty()) {
            result.success(true)
            return
        }
        wakePermissionResult = result
        requestPermissions(needed.toTypedArray(), WAKE_PERMISSION_REQUEST)
    }

    private fun openExternal(url: String, result: MethodChannel.Result) {
        if (url.isBlank() || !(url.startsWith("https://") || url.startsWith("http://"))) {
            result.success(false)
            return
        }
        try {
            startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            result.success(true)
        } catch (error: Exception) {
            result.error("open", error.message, null)
        }
    }

    private fun openDialer(number: String, result: MethodChannel.Result) {
        val cleaned = number.filter { it.isDigit() || it == '+' }
        if (cleaned.length < 6) {
            result.success(false)
            return
        }
        try {
            startActivity(Intent(Intent.ACTION_DIAL, Uri.parse("tel:$cleaned")).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            result.success(true)
        } catch (error: Exception) {
            result.error("dial", error.message, null)
        }
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == WAKE_PERMISSION_REQUEST) {
            val granted = grantResults.isNotEmpty() && grantResults.all { it == PackageManager.PERMISSION_GRANTED }
            wakePermissionResult?.success(granted)
            wakePermissionResult = null
            return
        }
        if (requestCode != CALENDAR_REQUEST) {
            return
        }
        val granted = grantResults.isNotEmpty() && grantResults.all { it == PackageManager.PERMISSION_GRANTED }
        calendarResult?.success(granted)
        calendarResult = null
    }

    private fun listCalendar(): List<Map<String, String>> {
        if (checkSelfPermission(Manifest.permission.READ_CALENDAR) != PackageManager.PERMISSION_GRANTED) {
            return emptyList()
        }
        val events = mutableListOf<Map<String, String>>()
        val cursor = contentResolver.query(
            CalendarContract.Events.CONTENT_URI,
            arrayOf(CalendarContract.Events.TITLE, CalendarContract.Events.DTSTART),
            null,
            null,
            "${CalendarContract.Events.DTSTART} ASC",
        ) ?: return events
        cursor.use {
            var count = 0
            while (it.moveToNext() && count < 20) {
                events.add(
                    mapOf(
                        "title" to (it.getString(0) ?: ""),
                        "startMillis" to it.getLong(1).toString(),
                    ),
                )
                count += 1
            }
        }
        return events
    }

    companion object {
        private const val CALENDAR_REQUEST = 41
        private const val WAKE_PERMISSION_REQUEST = 42
        var wakeChannel: MethodChannel? = null
        var wakeLaunch: Boolean = false

        fun markWakeLaunch() {
            wakeLaunch = true
        }

        fun deliver(command: String): Boolean {
            val channel = wakeChannel ?: return false
            channel.invokeMethod("wakeCommand", command)
            return true
        }

        fun deliverScreenStop() {
            wakeChannel?.invokeMethod("screenStopped", null)
        }
    }
}
