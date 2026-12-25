package com.dashhub.legacy;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.DialogInterface;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.TextView;

/** Shows the DashHub dashboard full screen on a tablet whose browser is too old for it. */
public class MainActivity extends Activity implements MjpegSurfaceView.Listener, LegacyClient.Listener {
    private static final String ADDRESS = "address";

    private SharedPreferences prefs;
    private MjpegSurfaceView surface;
    private TextView status;
    private LegacyClient client;
    private AlertDialog dialog;
    private boolean visible;
    private int width;
    private int height;
    private volatile boolean statusShown = true;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        prefs = getSharedPreferences("dashhub_legacy", MODE_PRIVATE);

        FrameLayout root = new FrameLayout(this);
        surface = new MjpegSurfaceView(this, this);
        root.addView(surface, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        status = new TextView(this);
        status.setBackgroundColor(Color.BLACK);
        status.setTextColor(Color.rgb(216, 208, 205));
        status.setGravity(Gravity.CENTER);
        status.setTextSize(18);
        int pad = Math.round(24 * getResources().getDisplayMetrics().density);
        status.setPadding(pad, pad, pad, pad);
        status.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                showSettings();
            }
        });
        root.addView(status, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        setContentView(root);
        hideBars();
        // Reopened from the recent apps, the old link must not replace an address typed since.
        if (state == null && (getIntent().getFlags() & Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY) == 0) readLink(getIntent());
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        readLink(intent);
    }

    /** The page the tablet downloads this app from opens it with the address already filled in. */
    private void readLink(Intent intent) {
        Uri link = intent == null ? null : intent.getData();
        String address = link == null ? null : clean(link.getAuthority());
        if (address != null && address.length() > 0) prefs.edit().putString(ADDRESS, address).commit();
    }

    private static String clean(String text) {
        if (text == null) return "";
        String address = text.trim().replaceFirst("^[a-zA-Z-]+://", "");
        int end = address.indexOf('/');
        return end < 0 ? address : address.substring(0, end);
    }

    /** The bars come back after a dialog, so this runs again each time the window gets the focus. */
    private void hideBars() {
        if (Build.VERSION.SDK_INT < 19) return;
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY);
    }

    @Override
    public void onWindowFocusChanged(boolean focused) {
        super.onWindowFocusChanged(focused);
        if (focused) hideBars();
    }

    @Override
    protected void onResume() {
        super.onResume();
        visible = true;
        connect();
    }

    @Override
    protected void onPause() {
        visible = false;
        disconnect();
        super.onPause();
    }

    private void disconnect() {
        if (client != null) client.stop();
        client = null;
    }

    private void connect() {
        disconnect();
        String address = prefs.getString(ADDRESS, "");
        if (address.length() == 0) {
            showStatus(getString(R.string.welcome));
            return;
        }
        if (!visible || width == 0) return;
        showStatus(getString(R.string.connecting, address));
        client = new LegacyClient(address, width, height, getResources().getDisplayMetrics().density, this);
        client.start();
    }

    @Override
    public void onSize(int w, int h) {
        if (w == width && h == height) return;
        width = w;
        height = h;
        connect();
    }

    @Override
    public void onTouch(String kind, float x, float y) {
        if (client != null) client.touch(kind, x, y);
    }

    @Override
    public void onStatus(final int message) {
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                if (visible) showStatus(getString(message, prefs.getString(ADDRESS, "")));
            }
        });
    }

    @Override
    public void onFrame(Bitmap bitmap) {
        surface.draw(bitmap);
        if (!statusShown) return;
        statusShown = false;
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                if (!statusShown) status.setVisibility(View.GONE);
            }
        });
    }

    private void showStatus(String message) {
        statusShown = true;
        status.setText(message + "\n\n" + getString(R.string.tap_for_settings));
        status.setVisibility(View.VISIBLE);
    }

    @Override
    public void onBackPressed() {
        showSettings();
    }

    private void showSettings() {
        if (dialog != null && dialog.isShowing()) return;
        final EditText field = new EditText(this);
        field.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        field.setHint("192.168.1.10:47615");
        field.setText(prefs.getString(ADDRESS, ""));
        dialog = new AlertDialog.Builder(this)
                .setTitle(R.string.address)
                .setView(field)
                .setPositiveButton(R.string.connect, new DialogInterface.OnClickListener() {
                    @Override
                    public void onClick(DialogInterface d, int which) {
                        prefs.edit().putString(ADDRESS, clean(field.getText().toString())).commit();
                        connect();
                    }
                })
                .setNeutralButton(R.string.quit, new DialogInterface.OnClickListener() {
                    @Override
                    public void onClick(DialogInterface d, int which) {
                        finish();
                    }
                })
                .setNegativeButton(android.R.string.cancel, null)
                .show();
    }
}
