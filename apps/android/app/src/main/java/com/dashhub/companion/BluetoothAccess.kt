package com.dashhub.companion

import android.bluetooth.BluetoothAdapter
import android.content.Intent
import android.net.Uri
import android.provider.Settings
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.ComponentActivity

/** Asks for what the Bluetooth link needs: Android's permission, then Bluetooth itself. Made with its activity, as Android wants. */
internal class BluetoothAccess(private val activity: ComponentActivity, private val done: (Boolean) -> Unit) {
    private val permission = activity.registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (granted) return@registerForActivityResult ask()
        // Refused for good, Android no longer shows its question: only the app's own page can change it.
        if (!activity.shouldShow(BluetoothTunnel.permission()!!)) runCatching {
            activity.startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", activity.packageName, null)))
        }
        done(false)
    }
    private val switch = activity.registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { done(BluetoothTunnel.missing(activity).isEmpty()) }

    private fun ComponentActivity.shouldShow(name: String) = androidx.core.app.ActivityCompat.shouldShowRequestPermissionRationale(this, name)

    fun ask() {
        when (BluetoothTunnel.missing(activity)) {
            "" -> done(true)
            "permission" -> permission.launch(BluetoothTunnel.permission()!!)
            "off" -> runCatching { switch.launch(Intent(BluetoothAdapter.ACTION_REQUEST_ENABLE)) }.onFailure { done(false) }
            else -> done(false)
        }
    }
}
