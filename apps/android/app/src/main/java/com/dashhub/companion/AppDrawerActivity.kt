package com.dashhub.companion

import androidx.core.content.ContextCompat
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.drawable.Drawable
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.LayerDrawable
import android.graphics.drawable.RippleDrawable
import android.graphics.drawable.StateListDrawable
import android.os.Bundle
import android.text.InputFilter
import android.text.InputType
import android.text.TextUtils
import android.view.Gravity
import android.view.HapticFeedbackConstants
import android.view.Menu
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputMethodManager
import android.widget.FrameLayout
import android.widget.ImageButton
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import androidx.activity.OnBackPressedCallback
import androidx.activity.SystemBarStyle
import androidx.activity.enableEdgeToEdge
import androidx.annotation.AttrRes
import androidx.annotation.StringRes
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.widget.PopupMenu
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.widget.TextViewCompat
import androidx.core.widget.doAfterTextChanged
import androidx.recyclerview.widget.GridLayoutManager
import androidx.recyclerview.widget.ItemTouchHelper
import androidx.recyclerview.widget.RecyclerView
import com.google.android.material.button.MaterialButton
import com.google.android.material.card.MaterialCardView
import com.google.android.material.color.MaterialColors
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import com.google.android.material.textfield.TextInputEditText
import com.google.android.material.textfield.TextInputLayout
import java.text.Collator
import java.text.Normalizer
import java.util.concurrent.Executors
import com.google.android.material.R as M
import androidx.appcompat.R as A

class AppDrawerActivity : AppCompatActivity() {
    private class App(val label: String, val search: String, val component: ComponentName, val icon: Drawable) {
        val key: String = component.flattenToString()
    }

    private enum class Section { PINNED, ITEMS, FOLDER, SEARCH }

    private sealed class Row(val id: String) {
        class Header(val title: String) : Row("header:$title")
        class FolderBar(val folder: DrawerFolder) : Row("bar")
        class AppCell(val app: App, val section: Section) : Row("app:${section.name}:${app.key}")
        class FolderCell(val folder: DrawerFolder, val apps: List<App>) : Row(DrawerLayout.folderKey(folder.id))
    }

    private class Holder(view: View) : RecyclerView.ViewHolder(view) {
        var actions = emptyList<Int>()
    }

    private val worker = Executors.newSingleThreadExecutor()
    private val store by lazy { getSharedPreferences("dashhub_drawer", Context.MODE_PRIVATE) }
    private var apps = listOf<App>()
    private var byKey = mapOf<String, App>()
    private var layout = DrawerLayout()
    private var model = AppDrawerModel(emptyList(), layout)
    private var rows = mutableListOf<Row>()
    private var query = ""
    private var openFolder: String? = null
    private var editing = false
    private var dragged: String? = null
    private val stableIds = HashMap<String, Long>()
    private var spans = 4
    private lateinit var list: RecyclerView
    private lateinit var none: TextView
    private lateinit var editBar: View
    private lateinit var searchInput: TextInputEditText

    // Back leaves the open folder first, then rearranging, then the drawer itself.
    private val back = object : OnBackPressedCallback(false) {
        override fun handleOnBackPressed() {
            if (openFolder != null) openFolder = null else editing = false
            refresh()
        }
    }

    private val adapter = object : RecyclerView.Adapter<Holder>() {
        init { setHasStableIds(true) }
        override fun getItemCount() = rows.size
        override fun getItemId(position: Int) = stableIds.getOrPut(rows[position].id) { stableIds.size.toLong() }
        override fun getItemViewType(position: Int) = when (rows[position]) {
            is Row.Header -> HEADER
            is Row.FolderBar -> BAR
            is Row.AppCell -> APP
            is Row.FolderCell -> FOLDER
        }

        override fun onCreateViewHolder(parent: ViewGroup, viewType: Int) = Holder(when (viewType) {
            HEADER -> header()
            BAR -> folderBar()
            else -> cell(viewType == FOLDER)
        })

        override fun onBindViewHolder(holder: Holder, position: Int) {
            when (val row = rows[position]) {
                is Row.Header -> (holder.itemView as TextView).text = row.title
                is Row.FolderBar -> ((holder.itemView as ViewGroup).getChildAt(1) as TextView).text = row.folder.name
                is Row.AppCell, is Row.FolderCell -> bindCell(holder, row)
            }
        }
    }

    private val drag = ItemTouchHelper(object : ItemTouchHelper.Callback() {
        override fun isLongPressDragEnabled() = editing
        override fun isItemViewSwipeEnabled() = false
        override fun onSwiped(viewHolder: RecyclerView.ViewHolder, direction: Int) = Unit

        override fun getMovementFlags(recyclerView: RecyclerView, viewHolder: RecyclerView.ViewHolder): Int {
            val section = section(viewHolder.bindingAdapterPosition)
            val movable = editing && section != null && section != Section.SEARCH
            val directions = ItemTouchHelper.UP or ItemTouchHelper.DOWN or ItemTouchHelper.START or ItemTouchHelper.END
            return makeMovementFlags(if (movable) directions else 0, 0)
        }

        override fun canDropOver(recyclerView: RecyclerView, current: RecyclerView.ViewHolder, target: RecyclerView.ViewHolder) =
            section(target.bindingAdapterPosition) == section(current.bindingAdapterPosition)

        override fun onMove(recyclerView: RecyclerView, viewHolder: RecyclerView.ViewHolder, target: RecyclerView.ViewHolder): Boolean {
            val from = viewHolder.bindingAdapterPosition
            val to = target.bindingAdapterPosition
            if (from < 0 || to < 0 || section(from) != section(to)) return false
            rows.add(to, rows.removeAt(from))
            adapter.notifyItemMoved(from, to)
            return true
        }

        override fun onSelectedChanged(viewHolder: RecyclerView.ViewHolder?, actionState: Int) {
            super.onSelectedChanged(viewHolder, actionState)
            if (actionState != ItemTouchHelper.ACTION_STATE_DRAG || viewHolder == null) return
            dragged = key(rows.getOrNull(viewHolder.bindingAdapterPosition))
            viewHolder.itemView.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS)
            viewHolder.itemView.animate().scaleX(1.08f).scaleY(1.08f).setDuration(120).start()
        }

        override fun clearView(recyclerView: RecyclerView, viewHolder: RecyclerView.ViewHolder) {
            super.clearView(recyclerView, viewHolder)
            viewHolder.itemView.animate().scaleX(1f).scaleY(1f).setDuration(160).start()
            val moved = dragged ?: return
            dragged = null
            val section = section(rows.indexOfFirst { key(it) == moved }) ?: return refresh()
            val shown = rows.indices.filter { section(it) == section }.mapNotNull { key(rows[it]) }
            moveTo(section, moved, shown.indexOf(moved))
        }
    })

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge(SystemBarStyle.dark(Color.TRANSPARENT), SystemBarStyle.dark(Color.TRANSPARENT))
        super.onCreate(savedInstanceState)
        onBackPressedDispatcher.addCallback(this, back)
        layout = DrawerLayout.fromJson(store.getString(LAYOUT_KEY, null))
        openFolder = savedInstanceState?.getString(FOLDER_STATE)
        val short = resources.configuration.screenHeightDp < 480
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(color(M.attr.colorSurface))
            // Takes the first focus so the keyboard stays closed until someone taps the search field.
            isFocusableInTouchMode = true
        }
        val top = LinearLayout(this).apply {
            orientation = if (short) LinearLayout.HORIZONTAL else LinearLayout.VERTICAL
            setPadding(dp(16), dp(12), dp(16), dp(8))
        }
        top.addView(search(), if (short) LinearLayout.LayoutParams(0, -2, 3f) else LinearLayout.LayoutParams(-1, -2))
        top.addView(settingsBar(), if (short) LinearLayout.LayoutParams(0, -2, 2f).apply { marginStart = dp(12) }
            else LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(12) })
        root.addView(top, LinearLayout.LayoutParams(-1, -2))
        editBar = editBar()
        root.addView(editBar, LinearLayout.LayoutParams(-1, -2))
        none = TextView(this).apply {
            TextViewCompat.setTextAppearance(this, M.style.TextAppearance_Material3_BodyLarge)
            setTextColor(color(M.attr.colorOnSurfaceVariant))
            setText(R.string.apps_none)
            gravity = Gravity.CENTER_HORIZONTAL
            setPadding(dp(24), dp(32), dp(24), 0)
            visibility = View.GONE
        }
        root.addView(none, LinearLayout.LayoutParams(-1, -2))
        spans = ((resources.configuration.screenWidthDp - 16) / 88).coerceAtLeast(3)
        list = RecyclerView(this).apply {
            layoutManager = GridLayoutManager(context, spans).apply {
                spanSizeLookup = object : GridLayoutManager.SpanSizeLookup() {
                    override fun getSpanSize(position: Int) = when (rows.getOrNull(position)) {
                        is Row.Header, is Row.FolderBar -> spans
                        else -> 1
                    }
                }
            }
            adapter = this@AppDrawerActivity.adapter
            clipToPadding = false
        }
        drag.attachToRecyclerView(list)
        root.addView(list, LinearLayout.LayoutParams(-1, 0, 1f))
        ViewCompat.setOnApplyWindowInsetsListener(root) { view, insets ->
            val safe = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout() or WindowInsetsCompat.Type.ime())
            view.setPadding(safe.left, safe.top, safe.right, 0)
            list.setPadding(dp(8), dp(4), dp(8), safe.bottom + dp(16))
            insets
        }
        setContentView(root)
        root.requestFocus()
    }

    override fun onSaveInstanceState(outState: Bundle) {
        outState.putString(FOLDER_STATE, openFolder)
        super.onSaveInstanceState(outState)
    }

    override fun onResume() {
        super.onResume()
        val manager = packageManager
        worker.execute {
            val collator = Collator.getInstance()
            val found = manager.queryIntentActivities(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0)
                .filter { it.activityInfo.packageName != packageName }
                .map {
                    val label = it.loadLabel(manager).toString()
                    App(label, fold(label), ComponentName(it.activityInfo.packageName, it.activityInfo.name), it.loadIcon(manager))
                }
                .distinctBy { it.key }
                .sortedWith { a, b -> collator.compare(a.label, b.label) }
            runOnUiThread {
                if (isDestroyed || dragged != null) return@runOnUiThread
                apps = found
                byKey = found.associateBy { it.key }
                refresh()
            }
        }
    }

    override fun onDestroy() {
        worker.shutdownNow()
        super.onDestroy()
    }

    // From state to screen

    private fun refresh() {
        model = AppDrawerModel(apps.map { it.key }, layout)
        if (apps.isNotEmpty() && openFolder != null && openFolder !in model.folders) openFolder = null
        val wanted = fold(query.trim())
        val folder = openFolder?.let { model.folders[it] }
        val next = mutableListOf<Row>()
        when {
            wanted.isNotEmpty() -> apps.filter { wanted in it.search }.mapTo(next) { Row.AppCell(it, Section.SEARCH) }
            folder != null -> {
                next += Row.FolderBar(folder)
                folder.apps.mapNotNullTo(next) { key -> byKey[key]?.let { Row.AppCell(it, Section.FOLDER) } }
            }
            else -> {
                if (model.pinned.isNotEmpty()) {
                    next += Row.Header(getString(R.string.apps_pinned))
                    model.pinned.mapNotNullTo(next) { key -> byKey[key]?.let { Row.AppCell(it, Section.PINNED) } }
                    next += Row.Header(getString(R.string.apps_all))
                }
                model.items.mapNotNullTo(next) { key ->
                    val inFolder = model.folders[key.removePrefix(FOLDER_PREFIX)]?.takeIf { key.startsWith(FOLDER_PREFIX) }
                    if (inFolder != null) Row.FolderCell(inFolder, inFolder.apps.mapNotNull(byKey::get))
                    else byKey[key]?.let { Row.AppCell(it, Section.ITEMS) }
                }
            }
        }
        rows = next
        adapter.notifyDataSetChanged()
        none.visibility = if (wanted.isNotEmpty() && rows.isEmpty() && apps.isNotEmpty()) View.VISIBLE else View.GONE
        editBar.visibility = if (editing) View.VISIBLE else View.GONE
        back.isEnabled = openFolder != null || editing
    }

    private fun save(next: DrawerLayout) {
        if (next != layout) {
            layout = next
            store.edit().putString(LAYOUT_KEY, next.toJson().toString()).apply()
        }
        refresh()
    }

    private fun key(row: Row?) = when (row) {
        is Row.AppCell -> row.app.key
        is Row.FolderCell -> DrawerLayout.folderKey(row.folder.id)
        else -> null
    }

    private fun section(position: Int) = when (val row = rows.getOrNull(position)) {
        is Row.AppCell -> row.section
        is Row.FolderCell -> Section.ITEMS
        else -> null
    }

    private fun keysOf(section: Section) = when (section) {
        Section.PINNED -> model.pinned
        Section.ITEMS -> model.items
        Section.FOLDER -> openFolder?.let { model.folders[it]?.apps }.orEmpty()
        Section.SEARCH -> emptyList()
    }

    private fun moveTo(section: Section, key: String, to: Int) {
        val from = keysOf(section).indexOf(key)
        if (from < 0) return refresh()
        save(when (section) {
            Section.PINNED -> model.movePinned(from, to)
            Section.FOLDER -> model.moveInFolder(openFolder ?: return refresh(), from, to)
            Section.ITEMS -> model.moveItem(from, to)
            Section.SEARCH -> layout
        })
    }

    // Actions

    private fun open(row: Row) {
        when (row) {
            is Row.AppCell -> launch(row.app)
            is Row.FolderCell -> {
                openFolder = row.folder.id
                refresh()
                list.scrollToPosition(0)
            }
            else -> Unit
        }
    }

    private fun launch(app: App) {
        val intent = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER).setComponent(app.component)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED)
        if (runCatching { startActivity(intent) }.isSuccess) finish()
    }

    private fun startEditing() {
        editing = true
        query = ""
        searchInput.setText("")
        searchInput.clearFocus()
        ContextCompat.getSystemService(this, InputMethodManager::class.java)?.hideSoftInputFromWindow(searchInput.windowToken, 0)
        refresh()
    }

    private fun showMenu(anchor: View, row: Row) {
        val menu = PopupMenu(this, anchor)
        when (row) {
            is Row.AppCell -> {
                val app = row.app.key
                if (app in model.pinned) menu.add(R.string.apps_unpin) { save(model.unpin(app)) }
                else menu.add(R.string.apps_pin) { save(model.pin(app)) }
                if (model.folderOf(app) != null) menu.add(R.string.apps_remove_from_folder) { save(model.removeFromFolder(app)) }
                else menu.add(R.string.apps_add_to_folder) { pickFolder(anchor, app) }
                if (!editing && row.section != Section.SEARCH) menu.add(R.string.apps_rearrange) { startEditing() }
            }
            is Row.FolderCell -> {
                menu.add(R.string.apps_rename_folder) { askFolderName(row.folder.name) { save(model.renameFolder(row.folder.id, it)) } }
                menu.add(R.string.apps_ungroup_folder) { save(model.ungroup(row.folder.id)) }
                if (!editing) menu.add(R.string.apps_rearrange) { startEditing() }
            }
            else -> return
        }
        menu.show()
    }

    private fun pickFolder(anchor: View, app: String) {
        val collator = Collator.getInstance()
        val folders = model.folders.values.sortedWith { a, b -> collator.compare(a.name, b.name) }
        if (folders.isEmpty()) return askNewFolder(app)
        val menu = PopupMenu(this, anchor)
        folders.forEach { folder ->
            menu.menu.add(folder.name).setOnMenuItemClickListener { save(model.addToFolder(app, folder.id)); true }
        }
        menu.add(R.string.apps_new_folder) { askNewFolder(app) }
        menu.show()
    }

    private fun askNewFolder(app: String) = askFolderName(null) { name ->
        save(model.createFolder(app, "f" + System.currentTimeMillis().toString(36), name))
    }

    private fun askFolderName(current: String?, done: (String) -> Unit) {
        val input = TextInputEditText(this).apply {
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_CAP_WORDS
            isSingleLine = true
            imeOptions = EditorInfo.IME_ACTION_DONE
            filters = arrayOf(InputFilter.LengthFilter(DrawerLayout.MAX_NAME))
            setText(current)
            setSelection(text?.length ?: 0)
        }
        val field = TextInputLayout(this, null, M.attr.textInputOutlinedStyle).apply {
            hint = getString(R.string.apps_folder_name)
            addView(input)
        }
        val frame = FrameLayout(this).apply {
            setPadding(dp(24), dp(8), dp(24), 0)
            addView(field)
        }
        val dialog = MaterialAlertDialogBuilder(this)
            .setTitle(if (current == null) R.string.apps_new_folder else R.string.apps_rename_folder)
            .setView(frame)
            .setNegativeButton(android.R.string.cancel, null)
            .setPositiveButton(if (current == null) R.string.apps_folder_create else R.string.apps_folder_save) { _, _ ->
                DrawerLayout.cleanName(input.text.toString())?.let(done)
            }
            .create()
        dialog.setOnShowListener {
            val positive = dialog.getButton(AlertDialog.BUTTON_POSITIVE)
            positive.isEnabled = DrawerLayout.cleanName(input.text.toString()) != null
            input.doAfterTextChanged { positive.isEnabled = DrawerLayout.cleanName(it.toString()) != null }
            input.setOnEditorActionListener { _, action, _ ->
                if (action != EditorInfo.IME_ACTION_DONE || !positive.isEnabled) return@setOnEditorActionListener false
                positive.performClick()
                true
            }
            input.requestFocus()
        }
        dialog.window?.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_VISIBLE)
        dialog.show()
    }

    private fun PopupMenu.add(@StringRes title: Int, action: () -> Unit) {
        menu.add(Menu.NONE, Menu.NONE, menu.size(), title).setOnMenuItemClickListener { action(); true }
    }

    // Views

    private fun search() = TextInputLayout(this, null, M.attr.textInputOutlinedStyle).apply {
        isHintEnabled = false
        startIconDrawable = getDrawable(R.drawable.ic_search)
        endIconMode = TextInputLayout.END_ICON_CLEAR_TEXT
        val corner = dp(28).toFloat()
        setBoxCornerRadii(corner, corner, corner, corner)
        boxBackgroundColor = color(M.attr.colorSurfaceContainerHigh)
        boxStrokeColor = color(A.attr.colorPrimary)
        searchInput = TextInputEditText(context).apply {
            id = android.R.id.input
            setHint(R.string.apps_search)
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
            imeOptions = EditorInfo.IME_ACTION_SEARCH
            isSingleLine = true
            minHeight = dp(56)
            doAfterTextChanged {
                val next = it?.toString().orEmpty()
                if (next == query) return@doAfterTextChanged
                query = next
                if (query.isNotBlank()) editing = false
                refresh()
            }
            setOnEditorActionListener { view, action, _ ->
                if (action != EditorInfo.IME_ACTION_SEARCH) return@setOnEditorActionListener false
                ContextCompat.getSystemService(this@AppDrawerActivity, InputMethodManager::class.java)?.hideSoftInputFromWindow(view.windowToken, 0)
                true
            }
        }
        addView(searchInput)
    }

    private fun settingsBar() = MaterialCardView(this).apply {
        radius = dp(24).toFloat()
        cardElevation = 0f
        strokeWidth = 0
        setCardBackgroundColor(color(M.attr.colorSurfaceContainer))
        isClickable = true
        isFocusable = true
        contentDescription = getString(R.string.apps_settings)
        setOnClickListener {
            startActivity(Intent(this@AppDrawerActivity, MainActivity::class.java).setAction(SETTINGS_ACTION))
            finish()
        }
        addView(LinearLayout(context).apply {
            gravity = Gravity.CENTER_VERTICAL
            minimumHeight = dp(56)
            setPadding(dp(12), dp(8), dp(12), dp(8))
            importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS
            addView(ImageView(context).apply { setImageResource(R.drawable.logo) }, LinearLayout.LayoutParams(dp(32), dp(32)))
            addView(TextView(context).apply {
                TextViewCompat.setTextAppearance(this, M.style.TextAppearance_Material3_TitleMedium)
                setTextColor(color(M.attr.colorOnSurface))
                setText(R.string.apps_settings)
                maxLines = 2
                ellipsize = TextUtils.TruncateAt.END
            }, LinearLayout.LayoutParams(0, -2, 1f).apply { marginStart = dp(14); marginEnd = dp(12) })
            addView(ImageView(context).apply {
                setImageResource(R.drawable.ic_chevron)
                imageTintList = ColorStateList.valueOf(color(M.attr.colorOnSurfaceVariant))
            }, LinearLayout.LayoutParams(dp(24), dp(24)))
        })
    }

    private fun editBar() = LinearLayout(this).apply {
        gravity = Gravity.CENTER_VERTICAL
        setPadding(dp(20), dp(4), dp(16), dp(8))
        visibility = View.GONE
        addView(TextView(context).apply {
            TextViewCompat.setTextAppearance(this, M.style.TextAppearance_Material3_BodyMedium)
            setTextColor(color(M.attr.colorOnSurfaceVariant))
            setText(R.string.apps_edit_hint)
            accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
        }, LinearLayout.LayoutParams(0, -2, 1f).apply { marginEnd = dp(12) })
        addView(MaterialButton(context, null, M.attr.materialButtonTonalStyle).apply {
            setText(R.string.apps_done)
            setOnClickListener {
                editing = false
                refresh()
            }
        })
    }

    private fun header() = TextView(this).apply {
        TextViewCompat.setTextAppearance(this, M.style.TextAppearance_Material3_LabelLarge)
        setTextColor(color(A.attr.colorPrimary))
        setPadding(dp(12), dp(20), dp(12), dp(8))
        ViewCompat.setAccessibilityHeading(this, true)
        layoutParams = RecyclerView.LayoutParams(-1, -2)
    }

    private fun folderBar() = LinearLayout(this).apply {
        gravity = Gravity.CENTER_VERTICAL
        setPadding(0, dp(4), dp(12), dp(8))
        layoutParams = RecyclerView.LayoutParams(-1, -2)
        addView(ImageButton(context).apply {
            setImageResource(R.drawable.ic_chevron)
            // The chevron points forward; flipped, it points back in either reading direction.
            scaleX = if (layoutDirection == View.LAYOUT_DIRECTION_RTL) 1f else -1f
            imageTintList = ColorStateList.valueOf(color(M.attr.colorOnSurface))
            background = selectorDrawable(dp(24).toFloat())
            contentDescription = getString(R.string.apps_close_folder)
            setOnClickListener {
                openFolder = null
                refresh()
            }
        }, LinearLayout.LayoutParams(dp(48), dp(48)))
        addView(TextView(context).apply {
            TextViewCompat.setTextAppearance(this, M.style.TextAppearance_Material3_TitleLarge)
            setTextColor(color(M.attr.colorOnSurface))
            maxLines = 1
            ellipsize = TextUtils.TruncateAt.END
            ViewCompat.setAccessibilityHeading(this, true)
        }, LinearLayout.LayoutParams(0, -2, 1f).apply { marginStart = dp(4) })
    }

    private fun cell(folder: Boolean) = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        gravity = Gravity.CENTER_HORIZONTAL
        minimumHeight = dp(104)
        setPadding(dp(6), dp(14), dp(6), dp(10))
        isFocusable = true
        layoutParams = RecyclerView.LayoutParams(-1, -2).apply { bottomMargin = dp(4) }
        val slot = FrameLayout(context).apply { importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS }
        if (folder) {
            slot.background = GradientDrawable().apply {
                cornerRadius = dp(16).toFloat()
                setColor(color(M.attr.colorSurfaceContainerHigh))
            }
            for (index in 0 until 4) slot.addView(ImageView(context), FrameLayout.LayoutParams(dp(18), dp(18)).apply {
                leftMargin = dp(if (index % 2 == 0) 5 else 25)
                topMargin = dp(if (index < 2) 5 else 25)
            })
        } else slot.addView(ImageView(context), FrameLayout.LayoutParams(-1, -1))
        addView(slot, LinearLayout.LayoutParams(dp(48), dp(48)))
        addView(TextView(context).apply {
            TextViewCompat.setTextAppearance(this, M.style.TextAppearance_Material3_BodyMedium)
            setTextColor(color(M.attr.colorOnSurface))
            gravity = Gravity.CENTER_HORIZONTAL
            maxLines = 2
            ellipsize = TextUtils.TruncateAt.END
        }, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(8) })
    }

    private fun bindCell(holder: Holder, row: Row) {
        val view = holder.itemView as LinearLayout
        val slot = view.getChildAt(0) as FrameLayout
        val label = view.getChildAt(1) as TextView
        when (row) {
            is Row.AppCell -> {
                (slot.getChildAt(0) as ImageView).setImageDrawable(row.app.icon)
                label.text = row.app.label
                view.contentDescription = null
            }
            is Row.FolderCell -> {
                for (index in 0 until 4) {
                    // Each preview needs its own copy: one drawable can only be drawn in one place.
                    val icon = row.apps.getOrNull(index)?.icon?.let { it.constantState?.newDrawable(resources)?.mutate() ?: it }
                    (slot.getChildAt(index) as ImageView).setImageDrawable(icon)
                }
                label.text = row.folder.name
                view.contentDescription = resources.getQuantityString(R.plurals.apps_folder_description, row.apps.size, row.folder.name, row.apps.size)
            }
            else -> return
        }
        view.background = cellBackground()
        view.setOnClickListener {
            val current = rows.getOrNull(holder.bindingAdapterPosition) ?: return@setOnClickListener
            // While rearranging, a tap on an app offers its options; folders still open so their apps can be arranged too.
            if (editing && current is Row.AppCell) showMenu(view, current) else open(current)
        }
        view.setOnLongClickListener {
            val current = rows.getOrNull(holder.bindingAdapterPosition) ?: return@setOnLongClickListener false
            if (editing) return@setOnLongClickListener false
            view.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS)
            showMenu(view, current)
            true
        }
        bindMoveActions(holder, row)
    }

    // Dragging has a spoken equivalent: while rearranging, TalkBack offers moving a cell one place earlier or later.
    private fun bindMoveActions(holder: Holder, row: Row) {
        val view = holder.itemView
        holder.actions.forEach { ViewCompat.removeAccessibilityAction(view, it) }
        holder.actions = emptyList()
        val section = (row as? Row.AppCell)?.section ?: Section.ITEMS
        val key = key(row) ?: return
        if (!editing || section == Section.SEARCH) return
        holder.actions = listOf(R.string.apps_move_earlier to -1, R.string.apps_move_later to 1).map { (title, step) ->
            ViewCompat.addAccessibilityAction(view, getString(title)) { _, _ ->
                val keys = keysOf(section)
                val index = keys.indexOf(key)
                if (index < 0 || index + step !in keys.indices) return@addAccessibilityAction false
                moveTo(section, key, index + step)
                true
            }
        }
    }

    private fun cellBackground(): Drawable {
        val corner = dp(16).toFloat()
        if (!editing) return selectorDrawable(corner)
        val tile = GradientDrawable().apply {
            cornerRadius = corner
            setColor(color(M.attr.colorSurfaceContainer))
            setStroke(dp(1), color(M.attr.colorOutlineVariant))
        }
        return LayerDrawable(arrayOf(tile, selectorDrawable(corner)))
    }

    // One look for every cell: a ripple for touch and a ring that shows where keyboard focus is.
    private fun selectorDrawable(corner: Float): Drawable {
        val mask = GradientDrawable().apply { setColor(Color.WHITE); cornerRadius = corner }
        val ring = StateListDrawable().apply {
            addState(intArrayOf(android.R.attr.state_focused), GradientDrawable().apply {
                cornerRadius = corner
                setStroke(dp(2), color(A.attr.colorPrimary))
            })
        }
        return LayerDrawable(arrayOf<Drawable>(RippleDrawable(ColorStateList.valueOf(color(A.attr.colorControlHighlight)), null, mask), ring))
    }

    private fun fold(value: String) = Normalizer.normalize(value, Normalizer.Form.NFD).replace(Regex("\\p{Mn}+"), "").lowercase()

    private fun color(@AttrRes attr: Int) = MaterialColors.getColor(this, attr, Color.MAGENTA)

    private fun dp(value: Int) = (value * resources.displayMetrics.density + 0.5f).toInt()

    private companion object {
        const val HEADER = 0
        const val BAR = 1
        const val APP = 2
        const val FOLDER = 3
        const val LAYOUT_KEY = "layout"
        const val FOLDER_STATE = "folder"
    }
}
