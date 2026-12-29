package com.dashhub.companion

import androidx.core.content.ContextCompat
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Intent
import android.content.pm.ServiceInfo
import android.net.wifi.WifiManager
import android.os.Build
import android.os.PowerManager
import androidx.core.app.NotificationCompat
import kotlin.concurrent.thread

/** For a dedicated screen on power whose display went dark: waits for the PC to come back, then turns the display on. */
class PcWatchService : Service() {
    private var watcher: Thread? = null

    override fun onBind(intent: Intent?) = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val named = intent?.getStringExtra(PANEL_URL)?.let(::parseHttp)
        if (Build.VERSION.SDK_INT >= 26) getSystemService(NotificationManager::class.java).createNotificationChannel(
            NotificationChannel(CHANNEL, getString(R.string.connection), NotificationManager.IMPORTANCE_MIN))
        val notice = NotificationCompat.Builder(this, CHANNEL).setSmallIcon(R.drawable.ic_link)
            .setPriority(NotificationCompat.PRIORITY_MIN)
            .setContentTitle(getString(R.string.waiting_for_pc)).setOngoing(true).build()
        if (Build.VERSION.SDK_INT >= 29) startForeground(1, notice, ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE)
        else startForeground(1, notice)
        if (named == null) stopSelf()
        else if (watcher == null) watcher = thread(name = "pc-watch") { watch(named) }
        return START_NOT_STICKY
    }

    private fun watch(start: java.net.URI) {
        var named = start
        val storage = PanelPreferences(this)
        val power = ContextCompat.getSystemService(this, PowerManager::class.java)!!
        val cpu = power.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "dashhub:watch").apply { acquire(24 * 3_600_000L) }
        val wifi = ContextCompat.getSystemService(applicationContext, WifiManager::class.java)
            ?.createWifiLock(WifiManager.WIFI_MODE_FULL_HIGH_PERF, "dashhub:watch")?.apply { acquire() }
        try {
            var down = false
            // Off power the watch ends, so a battery is never drained by it.
            while (!power.isInteractive && BatteryHealth.get(this).read().plugged == true) {
                if (pcAnswers(resolvePc(named)?.let { CompanionClient.ping(it) } ?: 0) || BluetoothTunnel.origin(storage.session()) != null) {
                    if (down) {
                        @Suppress("DEPRECATION")
                        power.newWakeLock(PowerManager.SCREEN_BRIGHT_WAKE_LOCK or PowerManager.ACQUIRE_CAUSES_WAKEUP, "dashhub:wake").acquire(10_000)
                        break
                    }
                } else {
                    down = true
                    storage.session()?.takeIf { parseHttp(it.origin)?.let { saved -> sameOrigin(named, saved) } == true }?.let { session ->
                        BluetoothTunnel.connect(this, session)
                        PcFinder.find(this, session)?.takeIf { storage.move(session, it) }?.let { named = java.net.URI(it) }
                    }
                }
                Thread.sleep(10_000)
            }
        } catch (_: InterruptedException) {
        } finally {
            wifi?.release()
            if (cpu.isHeld) cpu.release()
            stopSelf()
        }
    }

    override fun onDestroy() {
        watcher?.interrupt()
        super.onDestroy()
    }

    private companion object { const val CHANNEL = "watch" }
}

/** A refusal still comes from DashHub: the PC is on. */
internal fun pcAnswers(status: Int) = status in 200..299 || status == 403
