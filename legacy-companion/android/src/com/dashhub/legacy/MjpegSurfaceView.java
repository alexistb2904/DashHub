package com.dashhub.legacy;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.PixelFormat;
import android.graphics.Rect;
import android.os.Handler;
import android.view.MotionEvent;
import android.view.SurfaceHolder;
import android.view.SurfaceView;
import android.view.ViewConfiguration;

/**
 * SurfaceView that paints decoded MJPEG frames straight onto its surface without going through the UI
 * view hierarchy. Also recognizes long-press (settings) and forwards taps/drags to the PC renderer.
 */
public class MjpegSurfaceView extends SurfaceView implements SurfaceHolder.Callback {
    public interface Listener {
        void onFirstFrame();
        void onLongPress();
        void onTouchEvent(String action, float x, float y);
    }

    private final SurfaceHolder holder;
    private final Paint paint = new Paint(Paint.FILTER_BITMAP_FLAG | Paint.DITHER_FLAG);
    private final Paint black = new Paint();
    private final Rect dst = new Rect();
    private final Handler handler = new Handler();
    private final int touchSlop;
    private Listener listener;
    private volatile boolean surfaceReady;
    private volatile boolean hadFrame;
    private boolean enabled = false;
    private boolean longPressed = false;
    private boolean dragging = false;
    private boolean pointerDown = false;
    private float downX;
    private float downY;

    private final Runnable longPressRunnable = new Runnable() {
        @Override
        public void run() {
            if (!pointerDown || dragging) return;
            longPressed = true;
            if (listener != null) listener.onLongPress();
        }
    };

    public MjpegSurfaceView(Context context) {
        super(context);
        holder = getHolder();
        holder.addCallback(this);
        holder.setFormat(PixelFormat.RGB_565);
        setFocusable(true);
        setKeepScreenOn(true);
        black.setColor(Color.BLACK);
        touchSlop = Math.max(12, ViewConfiguration.get(context).getScaledTouchSlop() * 2);
    }

    public void setListener(Listener listener) {
        this.listener = listener;
    }

    public void setTouchForwardingEnabled(boolean enabled) {
        this.enabled = enabled;
    }

    @Override
    public void surfaceCreated(SurfaceHolder holder) {
        surfaceReady = true;
    }

    @Override
    public void surfaceChanged(SurfaceHolder holder, int format, int width, int height) {
        surfaceReady = true;
    }

    @Override
    public void surfaceDestroyed(SurfaceHolder holder) {
        surfaceReady = false;
    }

    /** Called from the stream thread with a freshly decoded frame; ownership of the bitmap is transferred. */
    public void drawFrame(Bitmap bitmap) {
        if (bitmap == null) return;
        boolean first = !hadFrame;
        Canvas canvas = null;
        synchronized (this) {
            if (!surfaceReady) {
                bitmap.recycle();
                return;
            }
            try {
                canvas = holder.lockCanvas();
                if (canvas != null) {
                    int w = canvas.getWidth();
                    int h = canvas.getHeight();
                    canvas.drawRect(0, 0, w, h, black);
                    dst.set(0, 0, w, h);
                    canvas.drawBitmap(bitmap, null, dst, paint);
                }
            } catch (Exception ignored) {
                // Surface went away mid-frame; next frame will paint.
            } finally {
                if (canvas != null) {
                    try {
                        holder.unlockCanvasAndPost(canvas);
                    } catch (Exception ignored) {
                    }
                }
                bitmap.recycle();
            }
        }
        if (first && canvas != null) {
            hadFrame = true;
            if (listener != null) listener.onFirstFrame();
        }
    }

    @Override
    public boolean onTouchEvent(MotionEvent event) {
        int action = event.getActionMasked();
        float x = event.getX();
        float y = event.getY();
        switch (action) {
            case MotionEvent.ACTION_DOWN:
                pointerDown = true;
                longPressed = false;
                dragging = false;
                downX = x;
                downY = y;
                handler.removeCallbacks(longPressRunnable);
                handler.postDelayed(longPressRunnable, 650);
                return true;
            case MotionEvent.ACTION_MOVE:
                if (!pointerDown || longPressed) return true;
                float dx = x - downX;
                float dy = y - downY;
                if (!dragging && Math.sqrt(dx * dx + dy * dy) > touchSlop) {
                    handler.removeCallbacks(longPressRunnable);
                    dragging = true;
                    if (enabled && listener != null) listener.onTouchEvent(TouchSender.ACTION_DOWN, downX, downY);
                }
                if (dragging && enabled && listener != null) {
                    listener.onTouchEvent(TouchSender.ACTION_MOVE, x, y);
                }
                return true;
            case MotionEvent.ACTION_UP:
                pointerDown = false;
                handler.removeCallbacks(longPressRunnable);
                if (!longPressed && enabled && listener != null) {
                    if (dragging) listener.onTouchEvent(TouchSender.ACTION_UP, x, y);
                    else listener.onTouchEvent(TouchSender.ACTION_TAP, x, y);
                }
                dragging = false;
                longPressed = false;
                return true;
            case MotionEvent.ACTION_CANCEL:
                pointerDown = false;
                handler.removeCallbacks(longPressRunnable);
                if (dragging && enabled && listener != null) listener.onTouchEvent(TouchSender.ACTION_UP, x, y);
                dragging = false;
                longPressed = false;
                return true;
            default:
                return super.onTouchEvent(event);
        }
    }
}
