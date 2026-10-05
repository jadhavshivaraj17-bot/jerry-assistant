package app.jerry.jerry

import android.app.Notification
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification

/**
 * Reads messaging notifications only after the person opts in inside JERRY.
 * Other notifications are ignored. The text is data, not an instruction.
 */
class MessagingNotificationListener : NotificationListenerService() {
    override fun onNotificationPosted(sbn: StatusBarNotification) {
        val allowed = getSharedPreferences("jerry.messages", MODE_PRIVATE).getBoolean("notification_access", false)
        if (!allowed) {
            return
        }
        val notification = sbn.notification ?: return
        if (notification.category != Notification.CATEGORY_MESSAGE) {
            return
        }
        val extras = notification.extras ?: return
        val title = extras.getCharSequence(Notification.EXTRA_TITLE)?.toString() ?: return
        val text = extras.getCharSequence(Notification.EXTRA_TEXT)?.toString() ?: return
        recent.add(mapOf("sender" to title, "body" to text, "package" to sbn.packageName))
        if (recent.size > 20) {
            recent.removeAt(0)
        }
    }

    companion object {
        val recent: MutableList<Map<String, String>> = mutableListOf()
    }
}
