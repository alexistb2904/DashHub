package com.dashhub.companion

import org.json.JSONArray
import org.json.JSONObject

internal data class DrawerFolder(val id: String, val name: String, val apps: List<String>)

internal data class DrawerLayout(
    val pinned: List<String> = emptyList(),
    val order: List<String> = emptyList(),
    val folders: List<DrawerFolder> = emptyList(),
) {
    fun toJson(): JSONObject = JSONObject()
        .put("pinned", JSONArray(pinned))
        .put("order", JSONArray(order))
        .put("folders", JSONArray(folders.map {
            JSONObject().put("id", it.id).put("name", it.name).put("apps", JSONArray(it.apps))
        }))

    companion object {
        const val MAX_NAME = 40
        private const val MAX_KEYS = 2_000
        private val folderId = Regex("[A-Za-z0-9_-]{1,40}")

        fun fromJson(value: String?): DrawerLayout = runCatching {
            val json = JSONObject(value ?: return DrawerLayout())
            fun keys(array: JSONArray?) = (0 until minOf(array?.length() ?: 0, MAX_KEYS))
                .mapNotNull { array!!.optString(it).takeIf(::validKey) }.distinct()
            val folders = json.optJSONArray("folders")?.let { array ->
                (0 until minOf(array.length(), 200)).mapNotNull { index ->
                    val folder = array.optJSONObject(index) ?: return@mapNotNull null
                    val id = folder.optString("id").takeIf { it.matches(folderId) } ?: return@mapNotNull null
                    DrawerFolder(id, cleanName(folder.optString("name")) ?: return@mapNotNull null, keys(folder.optJSONArray("apps")))
                }.distinctBy { it.id }
            }.orEmpty()
            DrawerLayout(keys(json.optJSONArray("pinned")), keys(json.optJSONArray("order")), folders)
        }.getOrDefault(DrawerLayout())

        fun cleanName(value: String): String? =
            value.replace(Regex("\\s+"), " ").trim().take(MAX_NAME).trim().takeIf { it.isNotEmpty() }

        fun folderKey(id: String) = "$FOLDER_PREFIX$id"

        private fun validKey(key: String) = key.length in 3..400 && (key.startsWith(FOLDER_PREFIX) || '/' in key)
    }
}

internal const val FOLDER_PREFIX = "folder:"

internal class AppDrawerModel(private val installed: List<String>, val layout: DrawerLayout) {
    private val present = installed.toSet()
    val pinned: List<String> = layout.pinned.filter { it in present }.distinct()
    val folders: Map<String, DrawerFolder> = layout.folders
        .map { folder -> folder.copy(apps = folder.apps.filter { it in present && it !in pinned }.distinct()) }
        .filter { it.apps.isNotEmpty() }
        .associateBy { it.id }
    val items: List<String>

    init {
        val placed = pinned.toSet() + folders.values.flatMap { it.apps }
        val loose = installed.filter { it !in placed }
        val valid = loose.toSet() + folders.keys.map(DrawerLayout::folderKey)
        val ordered = layout.order.filter { it in valid }.distinct()
        items = ordered + natural(loose).filter { it !in ordered }
    }

    private fun natural(loose: List<String>) = loose + layout.folders.map { it.id }.filter { it in folders }.map(DrawerLayout::folderKey)

    fun folderOf(app: String) = folders.values.firstOrNull { app in it.apps }

    fun pin(app: String) = rebuild(
        pinned = pinned + app,
        items = items - app,
        folders = withoutApp(app),
    )

    fun unpin(app: String) = rebuild(pinned = pinned - app, items = custom(items + app))

    fun movePinned(from: Int, to: Int) = rebuild(pinned = move(pinned, from, to))

    fun moveItem(from: Int, to: Int) = rebuild(items = move(items, from, to))

    fun moveInFolder(id: String, from: Int, to: Int): DrawerLayout {
        val folder = folders[id] ?: return layout
        return rebuild(folders = replace(id) { stored -> stored.copy(apps = move(folder.apps, from, to) + stored.apps.filter { it !in folder.apps }) })
    }

    fun createFolder(app: String, id: String, name: String): DrawerLayout {
        val clean = DrawerLayout.cleanName(name) ?: return layout
        val key = DrawerLayout.folderKey(id)
        val at = items.indexOf(app)
        val nextItems = if (at >= 0) items.toMutableList().apply { set(at, key) } else items + key
        return rebuild(
            pinned = pinned - app,
            items = nextItems,
            folders = withoutApp(app) + DrawerFolder(id, clean, listOf(app)),
        )
    }

    fun addToFolder(app: String, id: String): DrawerLayout {
        if (layout.folders.none { it.id == id }) return layout
        return rebuild(
            pinned = pinned - app,
            items = items - app,
            folders = withoutApp(app).map { if (it.id == id) it.copy(apps = it.apps + app) else it },
        )
    }

    fun removeFromFolder(app: String): DrawerLayout {
        val folder = folderOf(app) ?: return layout
        val key = DrawerLayout.folderKey(folder.id)
        val at = items.indexOf(key)
        val empty = folder.apps.size == 1
        val nextItems = items.toMutableList().apply {
            if (empty) set(at, app) else add(at + 1, app)
        }
        return rebuild(items = custom(nextItems), folders = withoutApp(app).filter { !empty || it.id != folder.id })
    }

    fun renameFolder(id: String, name: String): DrawerLayout {
        val clean = DrawerLayout.cleanName(name) ?: return layout
        return rebuild(folders = replace(id) { it.copy(name = clean) })
    }

    fun ungroup(id: String): DrawerLayout {
        val folder = folders[id]
        val key = DrawerLayout.folderKey(id)
        val nextItems = items.flatMap { if (it == key) folder?.apps.orEmpty() else listOf(it) }
        return rebuild(items = custom(nextItems), folders = layout.folders.filter { it.id != id })
    }

    // Without a custom order yet, an app coming back to the list takes its alphabetical place.
    private fun custom(next: List<String>) = if (layout.order.isEmpty()) null else next

    private fun withoutApp(app: String) = layout.folders.map { it.copy(apps = it.apps - app) }

    private fun replace(id: String, change: (DrawerFolder) -> DrawerFolder) =
        layout.folders.map { if (it.id == id) change(it) else it }

    // Keeps the alphabetical default until the user actually moves something, so new apps still land in place.
    private fun rebuild(
        pinned: List<String> = this.pinned,
        items: List<String>? = this.items,
        folders: List<DrawerFolder> = layout.folders,
    ): DrawerLayout {
        val hiddenPins = layout.pinned.filter { it !in present && it !in pinned }
        val draft = DrawerLayout(pinned.distinct() + hiddenPins, emptyList(), folders.filter { it.apps.isNotEmpty() })
        if (items == null) return draft
        val natural = AppDrawerModel(installed, draft).items
        val shown = items.distinct()
        val hidden = layout.order.filter { key ->
            key !in shown && if (key.startsWith(FOLDER_PREFIX)) draft.folders.any { DrawerLayout.folderKey(it.id) == key }
            else key !in present && key !in draft.pinned && draft.folders.none { key in it.apps }
        }
        if (hidden.isEmpty()) return draft.copy(order = if (shown == natural) emptyList() else shown)
        val merged = shown.toMutableList()
        hidden.forEach { key ->
            val before = layout.order.subList(0, layout.order.indexOf(key)).lastOrNull { it in merged }
            merged.add(if (before == null) 0 else merged.indexOf(before) + 1, key)
        }
        return draft.copy(order = merged)
    }

    companion object {
        fun <T> move(list: List<T>, from: Int, to: Int): List<T> {
            if (from !in list.indices || to !in list.indices || from == to) return list
            return list.toMutableList().apply { add(to, removeAt(from)) }
        }
    }
}
