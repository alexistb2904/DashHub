package com.dashhub.companion

import android.content.Context
import android.os.Build
import android.util.AtomicFile
import androidx.core.os.ConfigurationCompat
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import javax.net.ssl.HttpsURLConnection

/** Uses the desktop's private-ticket API. No account or pairing with a PC is required. */
internal object SuggestionClient {
    const val MAX_LENGTH = 1000
    private const val ENDPOINT = "https://getdashhub.app/api/v1/feedback"
    private const val LIMIT = 4 * 1024 * 1024
    private val lock = Any()

    data class Sent(val status: Int, val ticket: Boolean = false)

    fun send(context: Context, text: String): Sent {
        val message = text.trim()
        require(message.isNotEmpty() && message.length <= MAX_LENGTH)
        val version = context.packageManager.getPackageInfo(context.packageName, 0).versionName.orEmpty()
        val body = JSONObject().put("text", message)
            .put("version", version)
            .put("os", "android")
            .put("lang", ConfigurationCompat.getLocales(context.resources.configuration)[0]?.language)
            .put("system", "Android " + Build.VERSION.RELEASE)
            .put("receipt", true)
        val (status, data) = request(context, "", body)
        val ticket = data?.optJSONObject("ticket") ?: return Sent(status)
        val id = ticket.optInt("id")
        val key = ticket.optString("token")
        if (status != 200 || id <= 0 || !FeedbackProtocol.validToken(key)) return Sent(status)
        val saved = runCatching {
            synchronized(lock) {
                val rows = local(context)
                if (rows.none { it.id == id })
                    save(context, listOf(FeedbackProtocol.Ticket(id, key, message, System.currentTimeMillis())) + rows)
            }
        }.isSuccess
        return Sent(status, saved)
    }

    fun inbox(context: Context): List<FeedbackProtocol.Summary> {
        val rows = synchronized(lock) { local(context) }
        return if (rows.isEmpty()) emptyList() else FeedbackProtocol.summaries(rows, inboxRequest(context, rows, detail = false))
    }

    fun thread(context: Context, id: Int): FeedbackProtocol.Thread? {
        val row = synchronized(lock) { local(context).firstOrNull { it.id == id } } ?: return null
        return FeedbackProtocol.thread(row, inboxRequest(context, listOf(row), detail = true))
    }

    fun reply(context: Context, id: Int, text: String): Int {
        val message = text.trim()
        require(message.isNotEmpty() && message.length <= MAX_LENGTH)
        val row = synchronized(lock) { local(context).firstOrNull { it.id == id } } ?: return 409
        return request(context, "/reply", JSONObject().put("receipt", row.token).put("text", message)).first
    }

    fun markSeen(context: Context, id: Int, count: Int) = synchronized(lock) {
        val rows = local(context)
        if (rows.any { it.id == id && it.seen < count })
            save(context, rows.map { if (it.id == id) it.copy(seen = count) else it })
    }

    private fun inboxRequest(context: Context, rows: List<FeedbackProtocol.Ticket>, detail: Boolean): JSONObject {
        val payload = JSONObject().put("receipts", JSONArray(rows.map { it.token })).put("detail", detail).put("conversation", true)
        val (status, data) = request(context, "/inbox", payload)
        if (status != 200 || data == null || data.optJSONArray("tickets") == null)
            throw IOException("Feedback unavailable")
        return data
    }

    // Private to this installation. Android backups must not carry the receipt to another device.
    private fun file(context: Context) = AtomicFile(File(context.noBackupFilesDir, "feedback-inbox.json"))

    private fun local(context: Context): List<FeedbackProtocol.Ticket> {
        val rows = runCatching { JSONArray(file(context).readFully().toString(Charsets.UTF_8)) }.getOrNull()
        return FeedbackProtocol.local(rows, System.currentTimeMillis())
    }

    private fun save(context: Context, rows: List<FeedbackProtocol.Ticket>) {
        val content = JSONArray()
        rows.take(FeedbackProtocol.KEEP).forEach {
            content.put(JSONObject().put("id", it.id).put("token", it.token).put("text", it.text)
                .put("sent", it.sent).put("seen", it.seen))
        }
        val output = file(context)
        val writer = output.startWrite()
        try {
            writer.write(content.toString().toByteArray(Charsets.UTF_8))
            output.finishWrite(writer)
        } catch (e: IOException) {
            output.failWrite(writer)
            throw e
        }
    }

    private fun request(context: Context, path: String, data: JSONObject): Pair<Int, JSONObject?> {
        val body = data.toString().toByteArray(Charsets.UTF_8)
        val connection = URL(ENDPOINT + path).openConnection() as HttpURLConnection
        if (connection is HttpsURLConnection) legacyTlsFactory(context)?.let { connection.sslSocketFactory = it }
        try {
            connection.requestMethod = "POST"
            connection.instanceFollowRedirects = false
            connection.connectTimeout = 10_000
            connection.readTimeout = 10_000
            connection.doOutput = true
            connection.useCaches = false
            connection.setRequestProperty("Content-Type", "application/json")
            connection.setFixedLengthStreamingMode(body.size)
            connection.outputStream.use { it.write(body) }
            val status = connection.responseCode
            if (status != 200) return status to null
            val output = ByteArrayOutputStream()
            connection.inputStream.use { input ->
                val buffer = ByteArray(8192)
                while (true) {
                    val count = input.read(buffer)
                    if (count < 0) break
                    if (output.size() + count > LIMIT) throw IOException("Feedback response too large")
                    output.write(buffer, 0, count)
                }
            }
            return status to runCatching { JSONObject(output.toString("UTF-8")) }.getOrNull()
        } finally {
            connection.disconnect()
        }
    }
}
