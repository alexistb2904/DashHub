package com.dashhub.legacy;

import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.BufferedInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.ArrayList;
import java.util.List;

/** Receives the pictures DashHub draws for this tablet and sends the touches back. */
public class LegacyClient {
    public interface Listener {
        void onStatus(int message);
        void onFrame(Bitmap bitmap);
    }

    private static final String TAG = "DashHubLegacy";
    private static final int MAX_FRAME = 8 * 1024 * 1024;

    private final String address;
    private final String size;
    private final Listener listener;
    private final List<JSONArray> touches = new ArrayList<JSONArray>();
    private volatile boolean running;
    private volatile String view;
    private volatile HttpURLConnection connection;
    private byte[] frame = new byte[0];

    public LegacyClient(String address, int width, int height, float density, Listener listener) {
        this.address = address;
        this.size = "?w=" + width + "&h=" + height + "&density=" + density;
        this.listener = listener;
    }

    public void start() {
        running = true;
        run("dashhub-stream", new Runnable() {
            @Override
            public void run() {
                streamLoop();
            }
        });
        run("dashhub-touch", new Runnable() {
            @Override
            public void run() {
                touchLoop();
            }
        });
    }

    private static void run(String name, Runnable work) {
        Thread thread = new Thread(work, name);
        thread.setDaemon(true);
        thread.start();
    }

    /** Never call the network from here: Android forbids it on the main thread. */
    public void stop() {
        running = false;
        synchronized (touches) {
            touches.notifyAll();
        }
        final HttpURLConnection open = connection;
        if (open != null) {
            run("dashhub-close", new Runnable() {
                @Override
                public void run() {
                    open.disconnect();
                }
            });
        }
    }

    public void touch(String kind, float x, float y) {
        if (!running || view == null) return;
        JSONArray event = new JSONArray();
        try {
            event.put(kind).put(clamp(x)).put(clamp(y));
        } catch (JSONException e) {
            return;
        }
        synchronized (touches) {
            int last = touches.size() - 1;
            // Only the last position matters when the finger moves faster than the network.
            if (last >= 0 && "move".equals(kind) && "move".equals(touches.get(last).optString(0))) touches.set(last, event);
            else touches.add(event);
            touches.notifyAll();
        }
    }

    private static double clamp(float value) {
        return Math.max(0, Math.min(1, value));
    }

    private void touchLoop() {
        while (running) {
            JSONArray batch = new JSONArray();
            synchronized (touches) {
                while (running && touches.isEmpty()) {
                    try {
                        touches.wait();
                    } catch (InterruptedException e) {
                        return;
                    }
                }
                for (JSONArray event : touches) batch.put(event);
                touches.clear();
            }
            String target = view;
            if (!running || target == null) continue;
            try {
                HttpURLConnection c = open("/api/old-tablet/touch?view=" + target, 3000);
                c.setRequestMethod("POST");
                c.setDoOutput(true);
                c.setRequestProperty("Content-Type", "application/json");
                byte[] body = new JSONObject().put("events", batch).toString().getBytes("UTF-8");
                c.setFixedLengthStreamingMode(body.length);
                OutputStream out = c.getOutputStream();
                out.write(body);
                out.close();
                if (c.getResponseCode() == 200) {
                    // Read to the end, so the next touch reuses the connection.
                    InputStream in = c.getInputStream();
                    while (in.read() != -1) continue;
                    in.close();
                } else {
                    Log.w(TAG, "touch refused: " + c.getResponseCode());
                    c.disconnect();
                }
            } catch (Exception e) {
                Log.w(TAG, "touch failed: " + e);
                // The lost batch may have held the end of a touch.
                touch("cancel", 0, 0);
            }
        }
    }

    private HttpURLConnection open(String path, int timeout) throws IOException {
        HttpURLConnection c = (HttpURLConnection) new URL("http://" + address + path).openConnection();
        c.setConnectTimeout(5000);
        c.setReadTimeout(timeout);
        c.setUseCaches(false);
        return c;
    }

    private void streamLoop() {
        while (running) {
            HttpURLConnection c = null;
            int problem = R.string.not_reachable;
            try {
                c = open("/api/old-tablet/stream" + size, 30000);
                connection = c;
                int code = c.getResponseCode();
                if (code == 200) {
                    view = c.getHeaderField("X-DashHub-View");
                    problem = R.string.reconnecting;
                    readFrames(new BufferedInputStream(c.getInputStream(), 65536));
                } else if (code == 403) problem = R.string.not_allowed;
                else if (code == 429) problem = R.string.too_many;
                else if (code == 409) problem = R.string.turned_off;
                else if (code == 503) problem = R.string.no_browser;
                else problem = R.string.not_dashhub;
            } catch (Exception e) {
                if (running) Log.w(TAG, "stream: " + e);
            } finally {
                view = null;
                connection = null;
                if (c != null) c.disconnect();
            }
            if (!running) return;
            listener.onStatus(problem);
            try {
                Thread.sleep(2000);
            } catch (InterruptedException e) {
                return;
            }
        }
    }

    private void readFrames(InputStream in) throws IOException {
        int length = -1;
        while (running) {
            String line = readLine(in);
            if (line == null) return;
            if (line.toLowerCase(java.util.Locale.US).startsWith("content-length:")) {
                try {
                    length = Integer.parseInt(line.substring(15).trim());
                } catch (NumberFormatException e) {
                    throw new IOException("bad frame");
                }
            }
            if (line.length() > 0 || length < 0) continue;
            if (length > MAX_FRAME) throw new IOException("frame too large");
            if (frame.length < length) frame = new byte[length];
            for (int at = 0; at < length; ) {
                int read = in.read(frame, at, length - at);
                if (read < 0) return;
                at += read;
            }
            show(length);
            length = -1;
        }
    }

    private void show(int length) {
        BitmapFactory.Options options = new BitmapFactory.Options();
        options.inPreferredConfig = Bitmap.Config.RGB_565;
        try {
            Bitmap bitmap = BitmapFactory.decodeByteArray(frame, 0, length, options);
            if (bitmap != null && running) listener.onFrame(bitmap);
        } catch (OutOfMemoryError e) {
            Log.w(TAG, "not enough memory for a frame");
        }
    }

    private static String readLine(InputStream in) throws IOException {
        StringBuilder line = new StringBuilder();
        int b;
        while ((b = in.read()) != -1) {
            if (b == '\n') return line.toString();
            if (b != '\r') line.append((char) b);
            if (line.length() > 1024) throw new IOException("bad frame");
        }
        return null;
    }
}
