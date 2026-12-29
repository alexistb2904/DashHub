package com.dashhub.companion

internal class PanelKeeper<T : Any>(private val ttlMs: Long, private val release: (T) -> Unit) {
    private var key: String? = null
    private var value: T? = null
    private var keptAt = 0L

    val holding get() = value != null

    fun keep(key: String, value: T, now: Long) {
        clear()
        this.key = key
        this.value = value
        keptAt = now
    }

    fun take(key: String, now: Long): T? {
        val kept = value ?: return null
        if (this.key != key || now - keptAt >= ttlMs) {
            clear()
            return null
        }
        this.value = null
        this.key = null
        return kept
    }

    fun expire(now: Long) {
        if (value != null && now - keptAt >= ttlMs) clear()
    }

    fun clear() {
        val kept = value ?: return
        value = null
        key = null
        release(kept)
    }
}
