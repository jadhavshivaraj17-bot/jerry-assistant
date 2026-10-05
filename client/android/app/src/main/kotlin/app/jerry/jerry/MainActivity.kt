package app.jerry.jerry

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.provider.AlarmClock
import android.provider.CalendarContract
import android.provider.Settings
import android.telephony.SmsManager
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {
    private var calendarResult: MethodChannel.Result? = null

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "jerry/device").setMethodCallHandler { call, result ->
            when (call.method) {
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

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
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
    }
}
