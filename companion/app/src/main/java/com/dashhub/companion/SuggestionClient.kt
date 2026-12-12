package com.dashhub.companion

import android.content.Context
import android.os.Build
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

/** Same rate-limited marketplace endpoint and private Discord delivery as the desktop. */
internal object SuggestionClient {
    const val MAX_LENGTH = 1000

    fun send(context: Context, text: String): Int {
        val message = text.trim()
        require(message.isNotEmpty() && message.length <= MAX_LENGTH)
        val version = context.packageManager.getPackageInfo(context.packageName, 0).versionName.orEmpty()
        val body = JSONObject().put("text", message)
            .put("version", version)
            .put("os", "android")
            .put("lang", context.resources.configuration.locales[0].language)
            .put("system", "Android " + Build.VERSION.RELEASE)
            .toString().toByteArray(Charsets.UTF_8)
        val connection = URL("https://dashhub.alexistb.com/api/v1/feedback").openConnection() as HttpURLConnection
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
            return connection.responseCode
        } finally {
            connection.disconnect()
        }
    }
}
