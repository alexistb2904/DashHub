package com.dashhub.companion

import android.content.Context
import android.content.Intent
import android.content.pm.PackageInfo
import android.content.pm.PackageManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import androidx.core.content.FileProvider
import androidx.core.content.pm.PackageInfoCompat
import org.json.JSONObject
import java.io.File
import java.io.InputStream
import java.net.HttpURLConnection
import java.net.URL
import java.security.DigestInputStream
import java.security.MessageDigest
import java.util.concurrent.Executors

internal data class CompanionRelease(
    val versionCode: Long,
    val versionName: String,
    val url: URL,
    val sha256: String,
    val size: Long,
)

private const val MAX_APK_SIZE = 100L * 1024 * 1024
private const val MAX_FEED_SIZE = 64 * 1024
private const val CHECK_INTERVAL = 6 * 60 * 60_000L
private const val RETRY_INTERVAL = 15 * 60_000L
private val releaseHosts = setOf("github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com")

internal fun companionRelease(manifest: JSONObject, installedCode: Long, repo: String): CompanionRelease? {
    val apk = manifest.optJSONObject("android") ?: return null
    val code = apk.getLong("versionCode")
    require(code in 1..Int.MAX_VALUE)
    if (code <= installedCode) return null
    val version = apk.getString("versionName").also { require(it.isNotBlank() && it.length <= 48) }
    val url = apk.getString("url")
    require(url.matches(Regex("https://github\\.com/${Regex.escape(repo)}/releases/download/v[0-9]+\\.[0-9]+\\.[0-9]+/DashHub-Companion\\.apk")))
    val sha256 = apk.getString("sha256").also { require(it.matches(Regex("[0-9a-f]{64}"))) }
    val size = apk.getLong("size").also { require(it in 1..MAX_APK_SIZE) }
    return CompanionRelease(code, version, URL(url), sha256, size)
}

/** Network and APK inspection run on one worker. State and callbacks belong to the UI thread. */
internal class CompanionUpdates private constructor(private val app: Context) {
    private val worker = Executors.newSingleThreadExecutor()
    private val main = Handler(Looper.getMainLooper())
    private val checked = mutableListOf<() -> Unit>()
    private var nextCheck = 0L
    private val packages = app.packageManager
    private val repo = BuildConfig.RELEASES_REPO
    private val directory = File(app.cacheDir, "updates")
    private val apkFile = File(directory, "companion.apk")
    var result: Result<CompanionRelease?>? = null
        private set
    val checking get() = checked.isNotEmpty()
    var downloading = false
        private set

    fun check(manual: Boolean = false, callback: () -> Unit) {
        if (checking) {
            checked.add(callback)
            return
        }
        if (!manual && SystemClock.elapsedRealtime() < nextCheck) {
            callback()
            return
        }
        checked.add(callback)
        worker.execute {
            val found = runCatching {
                val url = URL("https://github.com/$repo/releases/latest/download/latest.json")
                val feed = read(url) { input ->
                    val bytes = input.readNBytesCompat(MAX_FEED_SIZE + 1)
                    check(bytes.size <= MAX_FEED_SIZE)
                    JSONObject(bytes.toString(Charsets.UTF_8))
                }
                companionRelease(feed, installedCode(), repo)
            }
            main.post {
                result = found
                nextCheck = SystemClock.elapsedRealtime() + if (found.isSuccess) CHECK_INTERVAL else RETRY_INTERVAL
                val callbacks = checked.toList()
                checked.clear()
                callbacks.forEach { it() }
            }
        }
    }

    fun download(release: CompanionRelease, callback: (Result<File>) -> Unit) {
        if (downloading) return
        downloading = true
        worker.execute {
            val downloaded = runCatching {
                check(release.versionCode > installedCode())
                if (!matches(apkFile, release)) {
                    check(directory.isDirectory || directory.mkdirs())
                    val partial = File(directory, "partial.apk")
                    try {
                        read(release.url) { input ->
                            partial.outputStream().use { output ->
                                val buffer = ByteArray(32 * 1024)
                                var size = 0L
                                while (true) {
                                    val count = input.read(buffer)
                                    if (count < 0) break
                                    size += count
                                    check(size <= release.size)
                                    output.write(buffer, 0, count)
                                }
                            }
                        }
                        check(matches(partial, release))
                        verifyPackage(partial, release)
                        check((!apkFile.exists() || apkFile.delete()) && partial.renameTo(apkFile))
                    } finally {
                        partial.delete()
                    }
                } else {
                    verifyPackage(apkFile, release)
                }
                apkFile
            }
            main.post {
                downloading = false
                callback(downloaded)
            }
        }
    }

    fun installer(file: File): Intent {
        val uri = FileProvider.getUriForFile(app, "${app.packageName}.updates", file)
        return Intent(Intent.ACTION_VIEW).setDataAndType(uri, "application/vnd.android.package-archive")
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
    }

    @Suppress("DEPRECATION")
    private fun installedCode() = PackageInfoCompat.getLongVersionCode(packages.getPackageInfo(app.packageName, 0))

    @Suppress("DEPRECATION")
    private fun verifyPackage(file: File, release: CompanionRelease) {
        val flags = if (Build.VERSION.SDK_INT >= 28) PackageManager.GET_SIGNING_CERTIFICATES else PackageManager.GET_SIGNATURES
        val installed = packages.getPackageInfo(app.packageName, flags)
        val candidate = checkNotNull(packages.getPackageArchiveInfo(file.absolutePath, flags))
        check(candidate.packageName == installed.packageName)
        check(PackageInfoCompat.getLongVersionCode(candidate) == release.versionCode)
        fun signers(info: PackageInfo) =
            (if (Build.VERSION.SDK_INT >= 28) info.signingInfo?.apkContentsSigners else info.signatures)?.toSet().orEmpty()
        val current = signers(installed)
        check(current.isNotEmpty() && signers(candidate) == current)
    }

    private fun matches(file: File, release: CompanionRelease): Boolean {
        if (!file.isFile || file.length() != release.size) return false
        val digest = MessageDigest.getInstance("SHA-256")
        DigestInputStream(file.inputStream(), digest).use { input ->
            val buffer = ByteArray(32 * 1024)
            while (input.read(buffer) != -1) { /* Digest the complete APK. */ }
        }
        return digest.digest().joinToString("") { "%02x".format(it) } == release.sha256
    }

    private fun InputStream.readNBytesCompat(limit: Int): ByteArray {
        val bytes = ByteArray(limit)
        var size = 0
        while (size < limit) {
            val count = read(bytes, size, limit - size)
            if (count < 0) break
            size += count
        }
        return bytes.copyOf(size)
    }

    private fun <T> read(source: URL, consume: (InputStream) -> T): T {
        var url = source
        repeat(5) {
            check(url.protocol == "https" && url.host in releaseHosts && url.userInfo == null && url.port in listOf(-1, 443))
            val connection = url.openConnection() as HttpURLConnection
            try {
                connection.instanceFollowRedirects = false
                connection.connectTimeout = 10_000
                connection.readTimeout = 15_000
                when (val status = connection.responseCode) {
                    200 -> return connection.inputStream.use(consume)
                    301, 302, 303, 307, 308 -> url = URL(url, checkNotNull(connection.getHeaderField("Location")))
                    else -> error("GitHub returned HTTP $status")
                }
            } finally {
                connection.disconnect()
            }
        }
        error("Too many GitHub redirects")
    }

    companion object {
        private var instance: CompanionUpdates? = null
        fun get(context: Context): CompanionUpdates =
            instance ?: CompanionUpdates(context.applicationContext).also { instance = it }
    }
}
