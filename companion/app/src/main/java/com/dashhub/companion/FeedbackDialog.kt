package com.dashhub.companion

import android.content.ActivityNotFoundException
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import android.util.Base64
import android.view.View
import android.view.ViewGroup
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.widget.TextViewCompat
import com.google.android.material.button.MaterialButton
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import java.text.DateFormat
import java.util.Date
import java.util.concurrent.Executor
import com.google.android.material.R as M

internal class FeedbackDialog(
    private val activity: AppCompatActivity,
    private val worker: Executor,
    private val refreshed: (Int) -> Unit,
) {
    private val context = activity.applicationContext
    private val content = LinearLayout(activity).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(dp(24), dp(12), dp(24), dp(12))
    }
    private var dialog: AlertDialog? = null
    private var request = 0

    fun show() {
        dialog = MaterialAlertDialogBuilder(activity)
            .setTitle(R.string.feedback_inbox)
            .setView(ScrollView(activity).apply { addView(content) })
            .setPositiveButton(R.string.close, null)
            .show()
        dialog?.setOnDismissListener { request++ }
        showList()
    }

    private fun showList() {
        load({ SuggestionClient.inbox(context) }, ::showList) { tickets ->
            refreshed(tickets.count { it.unread })
            if (tickets.isEmpty()) paragraph(activity.getString(R.string.feedback_empty))
            for (ticket in tickets) {
                val date = DateFormat.getDateInstance(DateFormat.MEDIUM).format(Date(ticket.sent))
                val state = when {
                    ticket.unread -> R.string.feedback_unread
                    ticket.count > 0 -> R.string.feedback_replied
                    else -> R.string.feedback_waiting
                }
                val excerpt = ticket.text.replace(Regex("\\s+"), " ").take(150)
                button("$excerpt\n$date · ${activity.getString(state)}") { showThread(ticket.id) }
            }
        }
    }

    private fun showThread(id: Int) {
        load({
            SuggestionClient.thread(context, id)?.let { thread ->
                thread to thread.replies.map { reply -> reply.images.mapNotNull(::decodeImage) }
            }
        }, { showThread(id) }) { result ->
            button(activity.getString(R.string.feedback_back), ::showList)
            if (result == null) {
                paragraph(activity.getString(R.string.feedback_missing))
                return@load
            }
            val (thread, images) = result
            paragraph(thread.text)
            if (thread.available) paragraph(activity.getString(R.string.feedback_available))
            if (thread.replies.isEmpty()) paragraph(activity.getString(R.string.feedback_waiting))
            for ((i, reply) in thread.replies.withIndex()) {
                paragraph(activity.getString(R.string.feedback_replied), strong = true)
                if (reply.text.isNotBlank()) paragraph(reply.text)
                reply.links.forEach { link -> button(link) { openLink(link) } }
                images[i].forEach { bitmap ->
                    content.addView(ImageView(activity).apply {
                        adjustViewBounds = true
                        maxHeight = dp(500)
                        scaleType = ImageView.ScaleType.FIT_CENTER
                        setImageBitmap(bitmap)
                        contentDescription = activity.getString(R.string.feedback_image)
                    }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
                        topMargin = dp(8)
                    })
                }
            }
            worker.execute {
                runCatching { SuggestionClient.markSeen(context, id, thread.replies.size) }
                runCatching { SuggestionClient.inbox(context).count { it.unread } }.onSuccess { unread ->
                    activity.runOnUiThread { if (!activity.isDestroyed) refreshed(unread) }
                }
            }
        }
    }

    private fun <T> load(work: () -> T, retry: () -> Unit, render: (T) -> Unit) {
        val key = ++request
        content.removeAllViews()
        paragraph(activity.getString(R.string.feedback_loading))
        worker.execute {
            val result = runCatching(work)
            activity.runOnUiThread {
                if (activity.isDestroyed || dialog?.isShowing != true || request != key) return@runOnUiThread
                content.removeAllViews()
                result.onSuccess(render).onFailure {
                    paragraph(activity.getString(R.string.feedback_error))
                    button(activity.getString(R.string.feedback_retry), retry)
                    button(activity.getString(R.string.feedback_back), ::showList)
                }
            }
        }
    }

    private fun decodeImage(encoded: String): Bitmap? = runCatching {
        val bytes = Base64.decode(encoded, Base64.NO_WRAP)
        if (bytes.size < 12 || String(bytes, 0, 4, Charsets.US_ASCII) != "RIFF" ||
            String(bytes, 8, 4, Charsets.US_ASCII) != "WEBP") return null
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeByteArray(bytes, 0, bytes.size, bounds)
        if (bounds.outWidth !in 1..1600 || bounds.outHeight !in 1..1600) return null
        BitmapFactory.decodeByteArray(bytes, 0, bytes.size, BitmapFactory.Options().apply {
            inSampleSize = if (maxOf(bounds.outWidth, bounds.outHeight) > 720) 2 else 1
        })
    }.getOrNull()

    private fun openLink(value: String) {
        val url = FeedbackProtocol.safeLink(value) ?: return
        try {
            activity.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)).addCategory(Intent.CATEGORY_BROWSABLE))
        } catch (_: ActivityNotFoundException) {
            paragraph(activity.getString(R.string.feedback_error))
        }
    }

    private fun paragraph(value: String, strong: Boolean = false) {
        val view = TextView(activity).apply {
            text = value
            TextViewCompat.setTextAppearance(this, if (strong) M.style.TextAppearance_Material3_TitleSmall else M.style.TextAppearance_Material3_BodyMedium)
            accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
            setTextIsSelectable(true)
        }
        content.addView(view, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
            bottomMargin = dp(10)
        })
    }

    private fun button(title: String, click: () -> Unit) {
        val view = MaterialButton(activity, null, androidx.appcompat.R.attr.borderlessButtonStyle).apply {
            text = title
            isAllCaps = false
            maxLines = 4
            setOnClickListener { click() }
        }
        content.addView(view, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
    }

    private fun dp(value: Int) = (value * activity.resources.displayMetrics.density + 0.5f).toInt()
}
