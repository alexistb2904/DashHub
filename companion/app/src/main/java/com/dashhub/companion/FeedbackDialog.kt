package com.dashhub.companion

import android.content.ActivityNotFoundException
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.text.InputFilter
import android.text.InputType
import android.text.TextUtils
import android.util.Base64
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.annotation.AttrRes
import androidx.annotation.DrawableRes
import androidx.annotation.StyleRes
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.widget.TextViewCompat
import androidx.core.widget.doAfterTextChanged
import com.google.android.material.button.MaterialButton
import com.google.android.material.card.MaterialCardView
import com.google.android.material.color.MaterialColors
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.textfield.TextInputEditText
import com.google.android.material.textfield.TextInputLayout
import java.text.DateFormat
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone
import java.util.concurrent.Executor
import com.google.android.material.R as M

private const val DISCORD = "https://discord.gg/M5Wr5Np6JK"
private const val REDDIT = "https://www.reddit.com/r/DashHubApp"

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
        // The reply field is added later, and a dialog that opens without one keeps the keyboard away.
        dialog?.window?.clearFlags(WindowManager.LayoutParams.FLAG_ALT_FOCUSABLE_IM)
        dialog?.window?.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE)
        showList()
    }

    private fun showList() {
        dialog?.setTitle(R.string.feedback_inbox)
        load({ SuggestionClient.inbox(context) }, ::showList) { tickets ->
            refreshed(tickets.count { it.unread })
            if (tickets.isEmpty()) paragraph(activity.getString(R.string.feedback_empty))
            tickets.forEachIndexed { i, ticket -> card(ticket, tickets.size - i) }
        }
    }

    private fun showThread(id: Int, number: Int) {
        dialog?.setTitle(activity.getString(R.string.feedback_number, number))
        load({
            SuggestionClient.thread(context, id)?.let { thread ->
                thread to thread.replies.map { reply -> reply.images.mapNotNull(::decodeImage) }
            }
        }, { showThread(id, number) }) { result ->
            button(activity.getString(R.string.feedback_back), R.drawable.ic_back, click = ::showList)
            if (result == null) {
                paragraph(activity.getString(R.string.feedback_missing))
                return@load
            }
            val (thread, images) = result
            box(M.attr.colorSurfaceContainerHighest).let { mine ->
                paragraph(activity.getString(R.string.feedback_yours), strong = true, into = mine)
                paragraph(thread.text, into = mine)
            }
            if (thread.available) paragraph(activity.getString(R.string.feedback_available))
            for ((i, reply) in thread.replies.withIndex()) {
                val answer = box(if (reply.mine) M.attr.colorSurfaceContainerHighest else M.attr.colorSecondaryContainer)
                paragraph(activity.getString(if (reply.mine) R.string.feedback_yours else R.string.feedback_replied), strong = true, into = answer)
                if (reply.text.isNotBlank()) paragraph(reply.text, into = answer)
                reply.links.forEach { link -> button(link, into = answer) { openLink(link) } }
                images[i].forEach { bitmap ->
                    answer.addView(ImageView(activity).apply {
                        adjustViewBounds = true
                        maxHeight = dp(500)
                        scaleType = ImageView.ScaleType.FIT_CENTER
                        setImageBitmap(bitmap)
                        contentDescription = activity.getString(R.string.feedback_image)
                    }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
                        topMargin = dp(8)
                        bottomMargin = dp(8)
                    })
                }
            }
            when {
                !thread.open -> paragraph(activity.getString(R.string.feedback_closed_hint))
                thread.waiting -> paragraph(activity.getString(R.string.feedback_waiting))
                else -> closingDay(thread.closesAt)?.let { paragraph(activity.getString(R.string.feedback_closes, it)) }
            }
            if (thread.open) replyForm(id, number)
            if (thread.replies.isNotEmpty()) talk()
            worker.execute {
                runCatching { SuggestionClient.markSeen(context, id, thread.replies.count { !it.mine }) }
                runCatching { SuggestionClient.inbox(context).count { it.unread } }.onSuccess { unread ->
                    activity.runOnUiThread { if (!activity.isDestroyed) refreshed(unread) }
                }
            }
        }
    }

    private fun card(ticket: FeedbackProtocol.Summary, number: Int) {
        val state = when {
            ticket.unread -> R.string.feedback_unread
            !ticket.open -> R.string.feedback_closed
            ticket.waiting -> R.string.feedback_waiting
            else -> R.string.feedback_replied
        }
        val date = DateFormat.getDateInstance(DateFormat.MEDIUM).format(Date(ticket.sent))
        val rows = LinearLayout(activity).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(16), dp(14), dp(16), dp(14))
            addView(label(activity.getString(R.string.feedback_number, number), M.style.TextAppearance_Material3_TitleMedium, M.attr.colorOnSurface))
            addView(label(
                "$date · ${activity.getString(state)}",
                M.style.TextAppearance_Material3_BodySmall,
                if (ticket.unread) androidx.appcompat.R.attr.colorPrimary else M.attr.colorOnSurfaceVariant,
            ))
            addView(label(ticket.text.replace(Regex("\\s+"), " "), M.style.TextAppearance_Material3_BodyMedium, M.attr.colorOnSurface).apply {
                maxLines = 3
                ellipsize = TextUtils.TruncateAt.END
                setPadding(0, dp(8), 0, 0)
            })
        }
        content.addView(MaterialCardView(activity).apply {
            radius = dp(16).toFloat()
            cardElevation = 0f
            strokeWidth = 0
            setCardBackgroundColor(MaterialColors.getColor(content, M.attr.colorSurfaceContainerHighest))
            addView(rows)
            setOnClickListener { showThread(ticket.id, number) }
        }, spaced())
    }

    private fun replyForm(id: Int, number: Int) {
        val field = TextInputLayout(activity, null, M.attr.textInputOutlinedStyle).apply {
            hint = activity.getString(R.string.feedback_reply_label)
            isCounterEnabled = true
            counterMaxLength = SuggestionClient.MAX_LENGTH
        }
        val input = TextInputEditText(field.context).apply {
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
            minLines = 3
            gravity = Gravity.TOP or Gravity.START
            filters = arrayOf(InputFilter.LengthFilter(SuggestionClient.MAX_LENGTH))
        }
        field.addView(input)
        content.addView(field, spaced())
        val send = button(activity.getString(R.string.feedback_reply_send)) {}
        send.isEnabled = false
        input.doAfterTextChanged {
            send.isEnabled = !it.isNullOrBlank()
            field.error = null
        }
        send.setOnClickListener {
            val text = input.text.toString()
            val key = request
            send.isEnabled = false
            input.isEnabled = false
            worker.execute {
                val status = runCatching { SuggestionClient.reply(context, id, text) }.getOrDefault(0)
                activity.runOnUiThread {
                    if (activity.isDestroyed || dialog?.isShowing != true || request != key) return@runOnUiThread
                    if (status == 200) return@runOnUiThread showThread(id, number)
                    input.isEnabled = true
                    send.isEnabled = true
                    field.error = activity.getString(when (status) {
                        409 -> R.string.feedback_closed_hint
                        429 -> R.string.feedback_too_many_replies
                        else -> R.string.feedback_reply_not_sent
                    })
                }
            }
        }
    }

    private fun closingDay(value: String) = runCatching {
        val day = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss", Locale.ROOT).apply { timeZone = TimeZone.getTimeZone("UTC") }.parse(value)
        DateFormat.getDateInstance(DateFormat.MEDIUM).format(day!!)
    }.getOrNull()

    private fun label(value: String, @StyleRes style: Int, @AttrRes tint: Int) = TextView(activity).apply {
        text = value
        TextViewCompat.setTextAppearance(this, style)
        setTextColor(MaterialColors.getColor(content, tint))
    }

    private fun box(@AttrRes fill: Int) = LinearLayout(activity).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(dp(16), dp(14), dp(16), dp(4))
        background = GradientDrawable().apply {
            cornerRadius = dp(16).toFloat()
            setColor(MaterialColors.getColor(content, fill))
        }
        content.addView(this, spaced())
    }

    private fun spaced() = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
        bottomMargin = dp(12)
    }

    private fun talk() {
        content.addView(TextView(activity).apply {
            setText(R.string.feedback_talk)
            TextViewCompat.setTextAppearance(this, M.style.TextAppearance_Material3_BodyMedium)
            setTextColor(MaterialColors.getColor(content, M.attr.colorOnSurfaceVariant))
        }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
            topMargin = dp(16)
            bottomMargin = dp(8)
        })
        button(activity.getString(R.string.discord), R.drawable.ic_discord) { openLink(DISCORD) }
        button(activity.getString(R.string.reddit), R.drawable.ic_reddit) { openLink(REDDIT) }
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
                    button(activity.getString(R.string.feedback_retry), click = retry)
                    button(activity.getString(R.string.feedback_back), R.drawable.ic_back, click = ::showList)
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

    private fun paragraph(value: String, strong: Boolean = false, into: LinearLayout = content) {
        val view = TextView(activity).apply {
            text = value
            TextViewCompat.setTextAppearance(this, if (strong) M.style.TextAppearance_Material3_TitleSmall else M.style.TextAppearance_Material3_BodyMedium)
            accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
            setTextIsSelectable(true)
        }
        into.addView(view, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
            bottomMargin = dp(10)
        })
    }

    private fun button(title: String, @DrawableRes icon: Int = 0, into: LinearLayout = content, click: () -> Unit): MaterialButton {
        val view = MaterialButton(activity, null, androidx.appcompat.R.attr.borderlessButtonStyle).apply {
            text = title
            isAllCaps = false
            gravity = Gravity.START or Gravity.CENTER_VERTICAL
            setPadding(0, paddingTop, 0, paddingBottom)
            if (icon != 0) {
                setIconResource(icon)
                iconGravity = MaterialButton.ICON_GRAVITY_TEXT_START
            }
            setOnClickListener { click() }
        }
        into.addView(view, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        return view
    }

    private fun dp(value: Int) = (value * activity.resources.displayMetrics.density + 0.5f).toInt()
}
