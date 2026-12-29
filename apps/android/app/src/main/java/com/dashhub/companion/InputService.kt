package com.dashhub.companion

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat

/** Android ends the Bluetooth keyboard of an app that is out of sight. This keeps it there. */
class InputService : Service() {
    private val changed: () -> Unit = {
        notice()?.let { runCatching { ContextCompat.getSystemService(this, NotificationManager::class.java)?.notify(NOTICE, it) } }
        HardwareLink.poke(this)
    }

    override fun onBind(intent: Intent?) = null

    override fun onCreate() {
        super.onCreate()
        BluetoothKeyboard.watchers += changed
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (Build.VERSION.SDK_INT >= 26) getSystemService(NotificationManager::class.java).createNotificationChannel(
            NotificationChannel(CHANNEL, getString(R.string.input_title), NotificationManager.IMPORTANCE_LOW))
        val shown = runCatching {
            if (Build.VERSION.SDK_INT >= 29) startForeground(NOTICE, notice()!!, ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE)
            else startForeground(NOTICE, notice())
        }.isSuccess
        if (!shown || intent?.action == STOP) {
            InputPreferences(this).on = false
            stopSelf()
            return START_NOT_STICKY
        }
        BluetoothKeyboard.start(this)
        HardwareLink.hold(this, this)
        return START_NOT_STICKY
    }

    private fun notice() = NotificationCompat.Builder(this, CHANNEL).setSmallIcon(R.drawable.ic_keyboard)
        .setPriority(NotificationCompat.PRIORITY_LOW).setOngoing(true).setSilent(true)
        .setContentTitle(getString(R.string.input_title))
        .setContentText(BluetoothKeyboard.status.host?.let { getString(R.string.input_connected, it.name) } ?: getString(R.string.input_no_host))
        .setContentIntent(PendingIntent.getActivity(this, 0, Intent(this, InputActivity::class.java), PendingIntent.FLAG_IMMUTABLE))
        .addAction(0, getString(R.string.input_turn_off), PendingIntent.getService(this, 1, Intent(this, InputService::class.java).setAction(STOP), PendingIntent.FLAG_IMMUTABLE))
        .build()

    override fun onDestroy() {
        BluetoothKeyboard.watchers -= changed
        BluetoothKeyboard.stop()
        HardwareLink.release(this, this)
        super.onDestroy()
    }

    companion object {
        private const val CHANNEL = "input"
        private const val NOTICE = 2
        private const val STOP = "stop"

        fun start(context: Context) {
            InputPreferences(context).on = true
            runCatching { ContextCompat.startForegroundService(context, Intent(context, InputService::class.java)) }
        }

        fun stop(context: Context) {
            InputPreferences(context).on = false
            context.stopService(Intent(context, InputService::class.java))
        }

        /** After a restart, opening the dashboard brings the keyboard its buttons use back. */
        fun resume(context: Context) {
            val prefs = InputPreferences(context)
            if (prefs.on && prefs.stay && BluetoothKeyboard.missing(context).isEmpty()) start(context)
        }
    }
}
