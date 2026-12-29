package com.dashhub.companion

import org.json.JSONArray
import org.json.JSONObject
import java.net.URI

/** Dashboard feedback is plain text, HTTPS links and validated inline images, never HTML. */
internal object FeedbackProtocol {
    const val KEEP = 60
    const val RETENTION = 90L * 24 * 60 * 60 * 1000
    private const val MAX_REPLIES = 20
    private val token = Regex("[A-Za-z0-9_-]{43}")
    private val webp = Regex("UklGR[A-Za-z0-9+/]+={0,2}")
    private val inline = Regex("https://[^\\s<>\"']+", RegexOption.IGNORE_CASE)

    data class Ticket(val id: Int, val token: String, val text: String, val sent: Long, val seen: Int = 0)
    data class Summary(val id: Int, val text: String, val sent: Long, val waiting: Boolean, val open: Boolean, val unread: Boolean)
    data class Reply(val mine: Boolean, val text: String, val links: List<String>, val images: List<String>)
    data class Thread(
        val text: String, val available: Boolean, val waiting: Boolean, val open: Boolean, val closesAt: String, val replies: List<Reply>,
    )

    fun validToken(value: String) = token.matches(value)

    fun safeLink(value: String): String? {
        if (value.length > 600) return null
        val parsed = runCatching { URI(value) }.getOrNull() ?: return null
        return value.takeIf { parsed.scheme.equals("https", ignoreCase = true) && parsed.host != null && parsed.userInfo == null }
    }

    fun local(rows: JSONArray?, now: Long) = rows.objects(KEEP).mapNotNull { item ->
        val id = item.optInt("id")
        val key = item.optString("token")
        val sent = item.optLong("sent")
        if (id <= 0 || !validToken(key) || sent <= 0 || now - sent > RETENTION) null
        else Ticket(id, key, item.optString("text").take(1000), sent, item.optInt("seen").coerceIn(0, MAX_REPLIES))
    }

    fun summaries(local: List<Ticket>, data: JSONObject): List<Summary> {
        val remote = data.optJSONArray("tickets").objects(KEEP).associateBy { it.optInt("id") }
        return local.mapNotNull { item ->
            val ticket = remote[item.id] ?: return@mapNotNull null
            val count = ticket.optInt("count", -1)
            if (count !in 0..MAX_REPLIES) null
            else Summary(item.id, item.text, item.sent, waiting(ticket), ticket.optBoolean("open"), count > item.seen)
        }
    }

    fun thread(ticket: Ticket, data: JSONObject): Thread? {
        val summary = data.optJSONArray("tickets")?.optJSONObject(0) ?: return null
        if (summary.optInt("id") != ticket.id) return null
        val replies = data.optJSONArray("replies").objects(MAX_REPLIES * 2).map { reply ->
            val text = reply.optString("text").take(4000)
            val links = (reply.optJSONArray("links").strings(8) +
                inline.findAll(text).take(16).map { it.value.trimEnd('.', ',', ';', '!', ')', ']', '}') })
                .mapNotNull(::safeLink).distinct().take(16)
            val images = reply.optJSONArray("images").strings(2).filter { it.length <= 220_000 && webp.matches(it) }
            Reply(reply.optBoolean("mine"), text, links, images)
        }
        return Thread(
            ticket.text, summary.optString("status") == "already_available", waiting(summary), summary.optBoolean("open"),
            summary.optString("closesAt"), replies,
        )
    }

    private fun waiting(ticket: JSONObject) = ticket.optString("status") == "open"

    private fun JSONArray?.objects(max: Int): List<JSONObject> =
        if (this == null) emptyList() else (0 until minOf(length(), max)).mapNotNull { optJSONObject(it) }

    private fun JSONArray?.strings(max: Int): List<String> =
        if (this == null) emptyList() else (0 until minOf(length(), max)).mapNotNull { opt(it) as? String }
}
