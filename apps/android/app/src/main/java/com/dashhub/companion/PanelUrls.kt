package com.dashhub.companion

import java.net.URI
import java.util.Locale

internal const val PANEL_URL = "dashhub_url"
internal const val COMPANION_TICKET = "dashhub_companion_ticket"

internal fun parseHttp(value: String): URI? {
    if (value.length > 1024) return null
    val uri = runCatching { URI(value.trim()) }.getOrNull() ?: return null
    return uri.takeIf {
        it.scheme?.lowercase(Locale.ROOT) in setOf("http", "https") &&
            it.host != null && it.rawUserInfo == null && it.rawFragment == null &&
            (it.port == -1 || it.port in 1..65535)
    }
}

internal fun isLoopback(uri: URI): Boolean {
    val host = uri.host?.lowercase(Locale.ROOT) ?: return false
    return host.trimEnd('.') == "localhost" || host.startsWith("127.") || host == "[::1]" ||
        host == "0.0.0.0" || host.startsWith("[::ffff:")
}

internal fun lanScreenUrl(value: String): String? {
    val uri = parseHttp(value) ?: return null
    if (isLoopback(uri) || uri.rawQuery != null || uri.rawPath !in setOf("", "/")) return null
    return "${uri.scheme.lowercase(Locale.ROOT)}://${uri.rawAuthority}/"
}

internal fun usbScreenUrl(value: String): String? {
    val uri = parseHttp(value) ?: return null
    if (uri.scheme != "http" || uri.host != "127.0.0.1" || uri.port !in 1024..65535 ||
        uri.rawPath != "/" || !Regex("usb=[A-Za-z0-9_-]{20,128}(&profile=[A-Za-z0-9._~%+-]{1,384})?").matches(uri.rawQuery.orEmpty())) return null
    return uri.toASCIIString()
}

/** The PC accepts requests made to its address only, so a name of any kind is looked up here. Null when it has no address. */
internal fun resolvePc(named: URI): URI? {
    val host = named.host
    if (named.scheme != "http" || host.startsWith("[") || host.matches(Regex("[0-9.]+"))) return named
    val ip = runCatching { java.net.InetAddress.getAllByName(host).firstOrNull { it is java.net.Inet4Address }?.hostAddress }.getOrNull()
        ?: return null
    return URI("http://$ip${if (named.port == -1) "" else ":${named.port}"}/")
}

internal fun dashboardUrl(address: URI): String {
    val profile = address.rawQuery.orEmpty().split('&').firstOrNull { it.startsWith("profile=") }
    return "${address.scheme}://${address.rawAuthority}/" + if (profile == null) "" else "?$profile"
}

internal fun sameOrigin(first: URI, second: URI): Boolean {
    fun port(uri: URI) = if (uri.port != -1) uri.port else if (uri.scheme.equals("https", true)) 443 else 80
    return first.scheme.equals(second.scheme, true) && first.host.equals(second.host, true) && port(first) == port(second)
}

/** [bluetooth] is the address of the PC's radio, in a code made for a phone that cannot reach the PC through the network. */
internal data class PairingLink(val origin: String, val ticket: String, val bluetooth: String? = null)

internal fun pairingLink(value: String): PairingLink? {
    val uri = parseHttp(value) ?: return null
    if (uri.rawPath != "/") return null
    val (token, radio) = Regex("^companion_pair=([A-Za-z0-9_-]{20,128})(?:&bt=([0-9A-F]{12}))?$")
        .matchEntire(uri.rawQuery.orEmpty())?.destructured ?: return null
    val origin = lanScreenUrl("${uri.scheme}://${uri.rawAuthority}/") ?: return null
    return PairingLink(origin, token, radio.chunked(2).joinToString(":").ifEmpty { null })
}

/** The code of the PC's "Get the app" step, scanned with the app itself. */
internal fun isDownloadLink(value: String): Boolean {
    val uri = parseHttp(value) ?: return false
    return uri.host.equals("github.com", true) && uri.rawPath.orEmpty().startsWith("/alexistb2904/DashHub/releases", true)
}

internal fun companionDashboardUrl(address: URI, home: Boolean = false): String =
    dashboardUrl(address).let { it + (if ('?' in it) "&" else "?") + "companion=1" + if (home) "&home=1" else "" }


internal const val RESTORE_USB = "resume_current_usb"
