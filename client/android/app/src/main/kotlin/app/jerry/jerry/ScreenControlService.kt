package app.jerry.jerry

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.GestureDescription
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Intent
import android.graphics.Path
import android.graphics.PixelFormat
import android.graphics.Rect
import android.os.Bundle
import android.view.Gravity
import android.view.WindowManager
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import android.graphics.drawable.GradientDrawable
import android.view.View

/**
 * Opt-in screen control. It reads the accessibility tree only while the
 * in-app switch is on, draws a stop bar, and does not keep screenshots.
 */
class ScreenControlService : AccessibilityService() {
    private var bar: View? = null
    private var ring: View? = null

    override fun onServiceConnected() {
        instance = this
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        // Events are not stored. A snapshot is taken only when a request asks.
    }

    override fun onInterrupt() {}

    override fun onDestroy() {
        hideIndicator()
        if (instance === this) {
            instance = null
        }
    }

    fun enabled(): Boolean {
        return getSharedPreferences(PREFS, MODE_PRIVATE).getBoolean(ENABLED, false)
    }

    fun snapshot(): Map<String, Any?> {
        if (!enabled()) {
            return mapOf(
                "packageName" to "",
                "appLabel" to "",
                "width" to 0,
                "height" to 0,
                "nodes" to emptyList<Map<String, Any?>>(),
            )
        }
        val metrics = resources.displayMetrics
        val root = rootInActiveWindow
        val nodes = mutableListOf<Map<String, Any?>>()
        if (root != null) {
            walk(root, nodes, 0)
        }
        val packageName = root?.packageName?.toString() ?: ""
        val label = appLabel(packageName)
        return mapOf(
            "packageName" to packageName,
            "appLabel" to label,
            "width" to metrics.widthPixels,
            "height" to metrics.heightPixels,
            "windowOnly" to true,
            "nodes" to nodes,
        )
    }

    fun perform(kind: String, nodeId: String, text: String, x: Float, y: Float): Boolean {
        if (!enabled()) {
            return false
        }
        return when (kind) {
            "highlight" -> {
                showRing(x, y)
                true
            }
            "clear" -> {
                hideRing()
                hideIndicator()
                true
            }
            "tap" -> tap(x, y)
            "scroll" -> scroll(text != "up")
            "type" -> typeInto(nodeId, text)
            "open_app", "switch_app" -> launch(text)
            else -> false
        }
    }

    fun showIndicator(label: String) {
        if (!enabled() || label.isBlank()) {
            hideIndicator()
            return
        }
        val windowManager = getSystemService(WINDOW_SERVICE) as WindowManager
        if (bar == null) {
            val row = LinearLayout(this).apply {
                orientation = LinearLayout.HORIZONTAL
                setPadding(32, 24, 16, 24)
                background = GradientDrawable().apply {
                    cornerRadius = 28f
                    setColor(0xFF0B1218.toInt())
                    setStroke(2, 0xFF3DF0FF.toInt())
                }
                val title = TextView(this@ScreenControlService).apply {
                    setTextColor(0xFF3DF0FF.toInt())
                    textSize = 16f
                    layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
                }
                val stop = Button(this@ScreenControlService).apply {
                    this.text = "Stop"
                    setOnClickListener {
                        hideIndicator()
                        hideRing()
                        MainActivity.deliverScreenStop()
                    }
                }
                addView(title)
                addView(stop)
                tag = title
            }
            val params = WindowManager.LayoutParams(
                WindowManager.LayoutParams.MATCH_PARENT,
                WindowManager.LayoutParams.WRAP_CONTENT,
                WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE,
                PixelFormat.TRANSLUCENT,
            ).apply {
                gravity = Gravity.TOP
            }
            windowManager.addView(row, params)
            bar = row
        }
        (bar?.tag as? TextView)?.text = label
    }

    fun hideIndicator() {
        val view = bar ?: return
        val windowManager = getSystemService(WINDOW_SERVICE) as WindowManager
        try {
            windowManager.removeView(view)
        } catch (_: Exception) {
        }
        bar = null
    }

    private fun showRing(x: Float, y: Float) {
        val windowManager = getSystemService(WINDOW_SERVICE) as WindowManager
        hideRing()
        val dot = View(this).apply {
            background = GradientDrawable().apply {
                shape = GradientDrawable.OVAL
                setColor(0x223DF0FF)
                setStroke(6, 0xFF3DF0FF.toInt())
            }
        }
        val size = (72 * resources.displayMetrics.density).toInt()
        val params = WindowManager.LayoutParams(
            size,
            size,
            WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE,
            PixelFormat.TRANSLUCENT,
        ).apply {
            gravity = Gravity.TOP or Gravity.START
            this.x = (x - size / 2).toInt()
            this.y = (y - size / 2).toInt()
        }
        windowManager.addView(dot, params)
        ring = dot
    }

    private fun hideRing() {
        val view = ring ?: return
        val windowManager = getSystemService(WINDOW_SERVICE) as WindowManager
        try {
            windowManager.removeView(view)
        } catch (_: Exception) {
        }
        ring = null
    }

    private fun tap(x: Float, y: Float): Boolean {
        if (android.os.Build.VERSION.SDK_INT < 24) {
            return false
        }
        val path = Path().apply { moveTo(x, y) }
        val gesture = GestureDescription.Builder()
            .addStroke(GestureDescription.StrokeDescription(path, 0, 50))
            .build()
        return dispatchGesture(gesture, null, null)
    }

    private fun scroll(down: Boolean): Boolean {
        if (android.os.Build.VERSION.SDK_INT < 24) {
            return false
        }
        val metrics = resources.displayMetrics
        val x = metrics.widthPixels / 2f
        val start = if (down) metrics.heightPixels * 0.7f else metrics.heightPixels * 0.3f
        val end = if (down) metrics.heightPixels * 0.3f else metrics.heightPixels * 0.7f
        val path = Path().apply {
            moveTo(x, start)
            lineTo(x, end)
        }
        val gesture = GestureDescription.Builder()
            .addStroke(GestureDescription.StrokeDescription(path, 0, 280))
            .build()
        return dispatchGesture(gesture, null, null)
    }

    private fun typeInto(nodeId: String, text: String): Boolean {
        val root = rootInActiveWindow ?: return false
        val node = find(root, nodeId)
        if (node == null) {
            root.recycle()
            return false
        }
        val args = Bundle().apply {
            putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, text)
        }
        node.performAction(AccessibilityNodeInfo.ACTION_CLICK)
        node.performAction(AccessibilityNodeInfo.ACTION_FOCUS)
        var typed = node.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, args)
        if (!typed) {
            val clipboard = getSystemService(CLIPBOARD_SERVICE) as ClipboardManager
            clipboard.setPrimaryClip(ClipData.newPlainText("jerry", text))
            typed = node.performAction(AccessibilityNodeInfo.ACTION_PASTE)
        }
        if (node !== root) {
            node.recycle()
        }
        root.recycle()
        return typed
    }

    private fun find(node: AccessibilityNodeInfo, nodeId: String): AccessibilityNodeInfo? {
        val bounds = Rect()
        node.getBoundsInScreen(bounds)
        val id = "${bounds.left},${bounds.top},${bounds.right},${bounds.bottom}"
        if (id == nodeId) {
            return node
        }
        for (index in 0 until node.childCount) {
            val child = node.getChild(index) ?: continue
            val match = find(child, nodeId)
            if (match != null) {
                if (match !== child) {
                    child.recycle()
                }
                return match
            }
            child.recycle()
        }
        return null
    }

    private fun launch(label: String): Boolean {
        if (label.isBlank()) {
            return false
        }
        val query = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
        val matches = packageManager.queryIntentActivities(query, 0)
        val named = matches.firstOrNull {
            it.loadLabel(packageManager).toString().equals(label, ignoreCase = true)
        } ?: matches.firstOrNull { it.activityInfo.packageName.equals(label, ignoreCase = true) }
        val launch = named?.activityInfo?.packageName?.let { packageManager.getLaunchIntentForPackage(it) }
            ?: packageManager.getLaunchIntentForPackage(label)
            ?: return false
        launch.addFlags(
            Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_REORDER_TO_FRONT,
        )
        return try {
            startActivity(launch)
            true
        } catch (_: Exception) {
            false
        }
    }

    private fun appLabel(packageName: String): String {
        if (packageName.isBlank()) {
            return ""
        }
        return try {
            val info = packageManager.getApplicationInfo(packageName, 0)
            packageManager.getApplicationLabel(info).toString()
        } catch (_: Exception) {
            ""
        }
    }

    private fun walk(node: AccessibilityNodeInfo, out: MutableList<Map<String, Any?>>, depth: Int) {
        if (out.size >= 48 || depth > 8) {
            node.recycle()
            return
        }
        val password = node.isPassword
        val text = if (password) "" else listOfNotNull(node.text, node.contentDescription).joinToString(" ").trim()
        if (text.isNotEmpty() || node.isClickable || node.isEditable || node.isScrollable || password) {
            val bounds = Rect()
            node.getBoundsInScreen(bounds)
            out.add(
                mapOf(
                    "id" to "${bounds.left},${bounds.top},${bounds.right},${bounds.bottom}",
                    "text" to text.take(180),
                    "left" to bounds.left,
                    "top" to bounds.top,
                    "right" to bounds.right,
                    "bottom" to bounds.bottom,
                    "clickable" to node.isClickable,
                    "editable" to node.isEditable,
                    "scrollable" to node.isScrollable,
                    "password" to password,
                ),
            )
        }
        for (index in 0 until node.childCount) {
            val child = node.getChild(index) ?: continue
            walk(child, out, depth + 1)
        }
        node.recycle()
    }

    companion object {
        const val PREFS = "jerry.screen"
        const val ENABLED = "enabled"
        var instance: ScreenControlService? = null
    }
}
