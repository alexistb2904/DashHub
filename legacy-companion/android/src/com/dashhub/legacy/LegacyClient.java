package com.dashhub.legacy;

import android.util.Log;

import org.json.JSONObject;

import java.io.BufferedInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** MJPEG client + pairing + optional touch forwarding for legacy Android (API 19). */
public class LegacyClient {
    public interface Listener {
        void onStatus(String message);
        void onFrame(android.graphics.Bitmap bitmap);
        void onToken(String token);
    }

    private static final String TAG = "DashHubLegacy";

    private final String host;
    private final int port;
    private final String pairingCode;
    private final Listener listener;
    private final ExecutorService touchExecutor = Executors.newSingleThreadExecutor();
    private volatile boolean running = false;
    private volatile String token;
    private volatile HttpURLConnection activeConnection;
    private Thread thread;
    private byte[] frameBuffer = new byte[0];

    public LegacyClient(String host, int port, String pairingCode, String token, Listener listener) {
        this.host = host;
        this.port = port;
        this.pairingCode = pairingCode;
        this.token = token;
        this.listener = listener;
    }

    public void start() {
        if (running) return;
        running = true;
        thread = new Thread(new Runnable() {
            @Override
            public void run() {
                streamLoop();
            }
        }, "dashhub-mjpeg");
        thread.setDaemon(true);
        thread.start();
    }

    public void stop() {
        running = false;
        HttpURLConnection c = activeConnection;
        if (c != null) {
            try {
                c.disconnect();
            } catch (Exception ignored) {
            }
        }
        if (thread != null) thread.interrupt();
        touchExecutor.shutdownNow();
    }

    public String getToken() {
        return token;
    }

    public void sendTouch(String action, float x, float y) {
        final String activeToken = token;
        if (!running || activeToken == null || activeToken.length() == 0) return;
        final int px = Math.max(0, Math.min(1023, Math.round(x)));
        final int py = Math.max(0, Math.min(599, Math.round(y)));
        touchExecutor.execute(new Runnable() {
            @Override
            public void run() {
                HttpURLConnection c = null;
                try {
                    URL url = new URL("http://" + host + ":" + port + "/api/touch?token=" + enc(activeToken));
                    c = (HttpURLConnection) url.openConnection();
                    c.setConnectTimeout(2500);
                    c.setReadTimeout(2500);
                    c.setUseCaches(false);
                    c.setRequestMethod("POST");
                    c.setDoOutput(true);
                    c.setRequestProperty("Content-Type", "application/json");
                    JSONObject body = new JSONObject();
                    body.put("action", action);
                    body.put("x", px);
                    body.put("y", py);
                    byte[] payload = body.toString().getBytes("UTF-8");
                    c.setFixedLengthStreamingMode(payload.length);
                    OutputStream out = c.getOutputStream();
                    out.write(payload);
                    out.close();
                    int status = c.getResponseCode();
                    if (status != 200) Log.w(TAG, "touch HTTP " + status);
                } catch (Exception e) {
                    Log.w(TAG, "touch failed: " + e.getMessage());
                } finally {
                    if (c != null) c.disconnect();
                }
            }
        });
    }

    private void streamLoop() {
        StringBuilder lastError = new StringBuilder();
        while (running) {
            HttpURLConnection c = null;
            try {
                String activeToken = token;
                if (activeToken == null || activeToken.length() == 0) {
                    status("Pairing with PC...");
                    activeToken = pair();
                    token = activeToken;
                    listener.onToken(activeToken);
                    status("Starting stream...");
                }
                URL url = new URL("http://" + host + ":" + port + "/stream?token=" + enc(activeToken));
                c = (HttpURLConnection) url.openConnection();
                activeConnection = c;
                c.setConnectTimeout(5000);
                c.setReadTimeout(15000);
                c.setUseCaches(false);
                c.setRequestProperty("Accept", "multipart/x-mixed-replace");
                int code = c.getResponseCode();
                if (code == 401 || code == 403) {
                    token = null;
                    listener.onToken(null);
                    throw new IOException("Not paired (HTTP " + code + ")");
                }
                if (code != 200) throw new IOException("HTTP " + code);
                lastError.setLength(0);
                InputStream in = new BufferedInputStream(c.getInputStream(), 131072);
                streamFrames(in);
            } catch (Exception e) {
                if (!running) break;
                String message;
                if (e instanceof java.net.SocketTimeoutException) message = "PC not responding";
                else if (e instanceof java.net.ConnectException) message = "PC not reachable";
                else {
                    message = e.getMessage();
                    if (message == null || message.length() == 0) message = e.getClass().getSimpleName();
                }
                status("Reconnecting: " + message);
                sleepQuietly(1200);
            } finally {
                activeConnection = null;
                if (c != null) {
                    try {
                        c.disconnect();
                    } catch (Exception ignored) {
                    }
                }
            }
        }
    }

    private void streamFrames(InputStream in) throws IOException {
        while (running) {
            String line = readLine(in);
            if (line == null) return;
            if (!line.startsWith("--")) continue;
            int contentLength = -1;
            boolean endOfHeaders = false;
            while (!endOfHeaders) {
                String header = readLine(in);
                if (header == null) return;
                if (header.length() == 0) {
                    endOfHeaders = true;
                } else if (header.toLowerCase().startsWith("content-length:")) {
                    try {
                        contentLength = Integer.parseInt(header.substring(15).trim());
                    } catch (NumberFormatException ignored) {
                    }
                }
            }
            if (contentLength <= 0 || contentLength > 4 * 1024 * 1024) continue;
            if (frameBuffer.length < contentLength) frameBuffer = new byte[contentLength];
            if (!readFully(in, frameBuffer, contentLength)) return;
            try {
                android.graphics.BitmapFactory.Options opts = new android.graphics.BitmapFactory.Options();
                opts.inPreferredConfig = android.graphics.Bitmap.Config.RGB_565;
                android.graphics.Bitmap bitmap = android.graphics.BitmapFactory.decodeByteArray(frameBuffer, 0, contentLength, opts);
                if (bitmap != null) listener.onFrame(bitmap);
            } catch (OutOfMemoryError oom) {
                Log.w(TAG, "JPEG decode OOM; skipping frame");
            }
        }
    }

    private String pair() throws IOException {
        HttpURLConnection c = null;
        try {
            URL url = new URL("http://" + host + ":" + port + "/api/pair");
            c = (HttpURLConnection) url.openConnection();
            c.setConnectTimeout(5000);
            c.setReadTimeout(5000);
            c.setUseCaches(false);
            c.setRequestMethod("POST");
            c.setDoOutput(true);
            c.setRequestProperty("Content-Type", "application/json");
            JSONObject body = new JSONObject();
            body.put("code", pairingCode);
            body.put("name", android.os.Build.MODEL == null ? "Android tablet" : android.os.Build.MODEL);
            byte[] payload = body.toString().getBytes("UTF-8");
            c.setFixedLengthStreamingMode(payload.length);
            OutputStream out = c.getOutputStream();
            out.write(payload);
            out.close();
            int status = c.getResponseCode();
            if (status != 200) throw new IOException("pairing failed (HTTP " + status + ")");
            String text = readAll(c.getInputStream());
            JSONObject response = new JSONObject(text);
            String newToken = response.getString("token");
            if (newToken == null || newToken.length() < 20) throw new IOException("invalid pairing response");
            return newToken;
        } catch (org.json.JSONException e) {
            throw new IOException("invalid pairing response");
        } finally {
            if (c != null) c.disconnect();
        }
    }

    private void status(final String message) {
        listener.onStatus(message);
    }

    private static String readLine(InputStream in) throws IOException {
        StringBuilder sb = new StringBuilder();
        int b;
        while ((b = in.read()) != -1) {
            if (b == '\n') return sb.toString();
            if (b != '\r') sb.append((char) b);
            if (sb.length() > 1024) return sb.toString();
        }
        return sb.length() == 0 ? null : sb.toString();
    }

    private static boolean readFully(InputStream in, byte[] buffer, int length) throws IOException {
        int offset = 0;
        while (offset < length) {
            int read = in.read(buffer, offset, length - offset);
            if (read < 0) return false;
            offset += read;
        }
        return true;
    }

    private static String readAll(InputStream in) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buffer = new byte[4096];
        int read;
        while ((read = in.read(buffer)) != -1) out.write(buffer, 0, read);
        return out.toString("UTF-8");
    }

    private static String enc(String value) {
        try {
            return URLEncoder.encode(value, "UTF-8");
        } catch (Exception e) {
            return value;
        }
    }

    private static void sleepQuietly(long ms) {
        try {
            Thread.sleep(ms);
        } catch (InterruptedException ignored) {
            Thread.currentThread().interrupt();
        }
    }
}
