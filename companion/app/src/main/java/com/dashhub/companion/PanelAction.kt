package com.dashhub.companion

internal const val OPEN_COMPANION_SETTINGS = "open_companion_settings"
internal const val OPEN_ANDROID_SETTINGS = "open_android_settings"

internal data class PanelAction(val id: String, val kind: String)
internal data class PanelActionAck(val id: String, val result: String)

internal fun panelAction(id: String, kind: String): PanelAction? {
    if (!id.matches(Regex("[A-Za-z0-9_-]{1,128}"))) return null
    if (kind !in setOf(OPEN_COMPANION_SETTINGS, OPEN_ANDROID_SETTINGS)) return null
    return PanelAction(id, kind)
}

internal class ActionReceipts {
    private var current: PanelActionAck? = null

    fun pending() = current
    fun alreadyHandled(action: PanelAction) = current?.id == action.id

    fun record(action: PanelAction, opened: Boolean): PanelActionAck =
        PanelActionAck(action.id, if (opened) "opened" else "blocked").also { current = it }

    fun restore(ack: PanelActionAck) {
        current = ack
    }

    fun clear() { current = null }
}
