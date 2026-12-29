package com.dashhub.companion

import android.content.Context
import android.content.res.Configuration
import android.os.Build
import androidx.appcompat.app.AppCompatDelegate
import androidx.core.os.LocaleListCompat
import java.util.Locale

internal const val APP_PREFS = "dashhub_app"

internal val LANGUAGES = listOf("en", "de", "es", "fr", "id", "it", "ja", "ko", "nb", "nl", "pl", "pt", "ru", "tr", "uk", "zh")

internal fun Context.appLanguage() = getSharedPreferences(APP_PREFS, Context.MODE_PRIVATE).getString("language", "").orEmpty()

internal fun Context.setAppLanguage(tag: String) {
    getSharedPreferences(APP_PREFS, Context.MODE_PRIVATE).edit().putString("language", tag).apply()
    AppCompatDelegate.setApplicationLocales(if (tag.isEmpty()) LocaleListCompat.getEmptyLocaleList() else LocaleListCompat.forLanguageTags(tag))
}

// Before Android 13 AppCompat only localizes its own activities, so the plain ones apply the choice here.
internal fun Context.withAppLanguage(): Context {
    val tag = appLanguage()
    if (tag.isEmpty() || Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) return this
    return createConfigurationContext(Configuration(resources.configuration).apply { setLocale(Locale.forLanguageTag(tag)) })
}

internal fun languageName(tag: String) = Locale.forLanguageTag(tag).let { it.getDisplayName(it).replaceFirstChar { c -> c.titlecase(it) } }
