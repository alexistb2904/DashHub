package com.dashhub.legacy;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.DialogInterface;
import android.content.SharedPreferences;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.os.Bundle;
import android.os.PowerManager;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;

/** Fullscreen MJPEG viewer for DashHub Legacy Companion. */
public class MainActivity extends Activity implements MjpegSurfaceView.Listener, LegacyClient.Listener {
    private static final String PREFS = "dashhub_legacy";
    private static final String K_HOST = "host";
    private static final String K_PORT = "port";
    private static final String K_CODE = "pairing_code";
    private static final String K_TOKEN = "token";
    private static final String K_TOUCH = "touch_enabled";
    private static final String K_PREFS_VERSION = "prefs_version";
    private static final int PREFS_VERSION = 2;

    private SharedPreferences prefs;
    private MjpegSurfaceView surface;
    private TextView status;
    private LegacyClient client;
    private PowerManager.WakeLock wakeLock;
    private final android.os.Handler uiHandler = new android.os.Handler();
    private final Runnable immersiveTicker = new Runnable() {
        @Override
        public void run() {
            applyImmersive();
            uiHandler.postDelayed(this, 1500);
        }
    };
    private String host;
    private int port;
    private String pairingCode;
    private String token;
    private boolean touchEnabled;
    private volatile boolean statusVisible = false;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        requestWindowFeature(android.view.Window.FEATURE_NO_TITLE);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_FULLSCREEN
                | WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON
                | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN);
        setRequestedOrientation(android.content.pm.ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE);

        prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        if (prefs.getInt(K_PREFS_VERSION, 1) < PREFS_VERSION) {
            // v1 shipped with touch forwarding off; enable it for existing installs once.
            prefs.edit().putInt(K_PREFS_VERSION, PREFS_VERSION).putBoolean(K_TOUCH, true).commit();
        }
        PowerManager pm = (PowerManager) getSystemService(POWER_SERVICE);
        if (pm != null) {
            wakeLock = pm.newWakeLock(PowerManager.SCREEN_BRIGHT_WAKE_LOCK
                    | PowerManager.ACQUIRE_CAUSES_WAKEUP, "DashHubLegacy:screen");
            wakeLock.setReferenceCounted(false);
        }
        host = prefs.getString(K_HOST, BuildDefaults.HOST);
        port = prefs.getInt(K_PORT, BuildDefaults.PORT);
        pairingCode = prefs.getString(K_CODE, BuildDefaults.PAIRING_CODE);
        token = prefs.getString(K_TOKEN, "");
        touchEnabled = prefs.getBoolean(K_TOUCH, BuildDefaults.TOUCH_ENABLED);

        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.BLACK);
        root.setKeepScreenOn(true);
        surface = new MjpegSurfaceView(this);
        surface.setListener(this);
        surface.setTouchForwardingEnabled(touchEnabled);
        root.addView(surface, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        status = new TextView(this);
        status.setBackgroundColor(Color.TRANSPARENT);
        status.setTextColor(Color.rgb(235, 240, 255));
        status.setGravity(Gravity.CENTER);
        status.setTextSize(15);
        status.setShadowLayer(4f, 0f, 1f, Color.BLACK);
        int padH = dp(16);
        int padV = dp(10);
        status.setPadding(padH, padV, padH, padV);
        status.setClickable(false);
        status.setFocusable(false);
        FrameLayout.LayoutParams statusParams = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.CENTER);
        root.addView(status, statusParams);

        setContentView(root);
        applyImmersive();
        startClient();
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private void applyImmersive() {
        View decor = getWindow().getDecorView();
        decor.setSystemUiVisibility(View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                | View.SYSTEM_UI_FLAG_FULLSCREEN
                | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY);
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) {
            acquireScreenWakeLock();
            applyImmersive();
        }
    }

    private void acquireScreenWakeLock() {
        if (wakeLock != null && !wakeLock.isHeld()) {
            try {
                wakeLock.acquire();
            } catch (Exception ignored) {
            }
        }
    }

    private void releaseScreenWakeLock() {
        if (wakeLock != null && wakeLock.isHeld()) {
            try {
                wakeLock.release();
            } catch (Exception ignored) {
            }
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        acquireScreenWakeLock();
        applyImmersive();
        uiHandler.removeCallbacks(immersiveTicker);
        uiHandler.post(immersiveTicker);
    }

    @Override
    protected void onPause() {
        super.onPause();
        uiHandler.removeCallbacks(immersiveTicker);
        releaseScreenWakeLock();
    }

    private void startClient() {
        stopClient();
        client = new LegacyClient(host, port, pairingCode, token, this);
        client.start();
        showStatus("Connecting to " + host + ":" + port + "...\nLong-press the screen for settings.");
    }

    private void stopClient() {
        if (client != null) {
            client.stop();
            client = null;
        }
    }

    private void restartClient() {
        token = prefs.getString(K_TOKEN, "");
        touchEnabled = prefs.getBoolean(K_TOUCH, BuildDefaults.TOUCH_ENABLED);
        host = prefs.getString(K_HOST, BuildDefaults.HOST);
        port = prefs.getInt(K_PORT, BuildDefaults.PORT);
        pairingCode = prefs.getString(K_CODE, BuildDefaults.PAIRING_CODE);
        if (surface != null) surface.setTouchForwardingEnabled(touchEnabled);
        startClient();
    }

    @Override
    protected void onDestroy() {
        uiHandler.removeCallbacks(immersiveTicker);
        stopClient();
        releaseScreenWakeLock();
        super.onDestroy();
    }

    private void showStatus(final String message) {
        statusVisible = true;
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                if (status == null) return;
                status.setText(message);
                status.setVisibility(View.VISIBLE);
            }
        });
    }

    private void hideStatus() {
        if (!statusVisible) return;
        statusVisible = false;
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                if (status != null) status.setVisibility(View.GONE);
            }
        });
    }

    @Override
    public void onStatus(final String message) {
        statusVisible = true;
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                if (status == null) return;
                status.setText(message + "\nLong-press for settings.");
                status.setVisibility(View.VISIBLE);
            }
        });
    }

    @Override
    public void onFrame(final Bitmap bitmap) {
        if (surface != null) surface.drawFrame(bitmap);
        hideStatus();
    }

    @Override
    public void onToken(final String newToken) {
        token = newToken == null ? "" : newToken;
        prefs.edit().putString(K_TOKEN, token).commit();
    }

    @Override
    public void onFirstFrame() {
        hideStatus();
    }

    @Override
    public void onLongPress() {
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                showSettings();
            }
        });
    }

    @Override
    public void onTouchEvent(String action, float x, float y) {
        if (!touchEnabled || client == null || surface == null) return;
        int w = Math.max(1, surface.getWidth());
        int h = Math.max(1, surface.getHeight());
        float sx = x * 1024f / w;
        float sy = y * 600f / h;
        client.sendTouch(action == TouchSender.ACTION_TAP ? TouchSender.ACTION_TAP
                : action == TouchSender.ACTION_DOWN ? TouchSender.ACTION_DOWN
                : action == TouchSender.ACTION_MOVE ? TouchSender.ACTION_MOVE
                : TouchSender.ACTION_UP, sx, sy);
    }

    private void showSettings() {
        final LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        int pad = dp(20);
        box.setPadding(pad, pad / 2, pad, 0);

        final EditText hostField = new EditText(this);
        hostField.setHint("PC address (e.g. 192.168.1.10)");
        hostField.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        hostField.setText(host);
        box.addView(hostField);

        final EditText portField = new EditText(this);
        portField.setHint("Port (41080)");
        portField.setInputType(InputType.TYPE_CLASS_NUMBER);
        portField.setText(String.valueOf(port));
        box.addView(portField);

        final EditText codeField = new EditText(this);
        codeField.setHint("Pairing code (6 digits)");
        codeField.setInputType(InputType.TYPE_CLASS_NUMBER);
        codeField.setText(pairingCode);
        box.addView(codeField);

        final CheckBox touchBox = new CheckBox(this);
        touchBox.setText("Send touches to the PC (experimental)");
        touchBox.setChecked(touchEnabled);
        box.addView(touchBox);

        TextView hint = new TextView(this);
        hint.setText("The pairing code is shown by the renderer service on the PC.");
        hint.setTextSize(12);
        hint.setPadding(0, dp(4), 0, 0);
        box.addView(hint);

        new AlertDialog.Builder(this)
                .setTitle("DashHub Legacy settings")
                .setView(box)
                .setPositiveButton("Save", new DialogInterface.OnClickListener() {
                    @Override
                    public void onClick(DialogInterface dialog, int which) {
                        String newHost = hostField.getText().toString().trim();
                        if (newHost.length() == 0) newHost = BuildDefaults.HOST;
                        int newPort;
                        try {
                            newPort = Integer.parseInt(portField.getText().toString().trim());
                        } catch (NumberFormatException e) {
                            newPort = BuildDefaults.PORT;
                        }
                        if (newPort < 1 || newPort > 65535) newPort = BuildDefaults.PORT;
                        String newCode = codeField.getText().toString().trim();
                        if (newCode.length() == 0) newCode = BuildDefaults.PAIRING_CODE;
                        boolean oldChanged = !newHost.equals(host) || newPort != port || !newCode.equals(pairingCode);
                        prefs.edit()
                                .putString(K_HOST, newHost)
                                .putInt(K_PORT, newPort)
                                .putString(K_CODE, newCode)
                                .putBoolean(K_TOUCH, touchBox.isChecked())
                                .putString(K_TOKEN, oldChanged ? "" : token)
                                .commit();
                        restartClient();
                        applyImmersive();
                    }
                })
                .setNegativeButton("Cancel", new DialogInterface.OnClickListener() {
                    @Override
                    public void onClick(DialogInterface dialog, int which) {
                        applyImmersive();
                    }
                })
                .setOnDismissListener(new DialogInterface.OnDismissListener() {
                    @Override
                    public void onDismiss(DialogInterface dialog) {
                        applyImmersive();
                    }
                })
                .show();
    }
}
