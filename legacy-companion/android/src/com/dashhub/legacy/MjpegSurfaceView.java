package com.dashhub.legacy;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.PixelFormat;
import android.graphics.Rect;
import android.view.MotionEvent;
import android.view.SurfaceHolder;
import android.view.SurfaceView;

/** Paints the pictures straight onto its surface and reports touches as fractions of the screen. */
public class MjpegSurfaceView extends SurfaceView implements SurfaceHolder.Callback {
    public interface Listener {
        void onSize(int width, int height);
        void onTouch(String kind, float x, float y);
    }

    private final Paint paint = new Paint(Paint.FILTER_BITMAP_FLAG);
    private final Rect target = new Rect();
    private final Listener listener;
    private boolean ready;

    public MjpegSurfaceView(Context context, Listener listener) {
        super(context);
        this.listener = listener;
        getHolder().addCallback(this);
        getHolder().setFormat(PixelFormat.RGB_565);
        setKeepScreenOn(true);
    }

    @Override
    public void surfaceCreated(SurfaceHolder holder) {
        synchronized (this) {
            ready = true;
        }
    }

    @Override
    public void surfaceChanged(SurfaceHolder holder, int format, int width, int height) {
        listener.onSize(width, height);
    }

    @Override
    public void surfaceDestroyed(SurfaceHolder holder) {
        synchronized (this) {
            ready = false;
        }
    }

    /** Called from the stream thread. The bitmap is recycled here. */
    public synchronized void draw(Bitmap bitmap) {
        Canvas canvas = ready ? getHolder().lockCanvas() : null;
        if (canvas != null) {
            try {
                canvas.drawColor(Color.BLACK);
                target.set(0, 0, canvas.getWidth(), canvas.getHeight());
                canvas.drawBitmap(bitmap, null, target, paint);
            } finally {
                getHolder().unlockCanvasAndPost(canvas);
            }
        }
        bitmap.recycle();
    }

    @Override
    public boolean onTouchEvent(MotionEvent event) {
        String kind;
        switch (event.getAction() & MotionEvent.ACTION_MASK) {
            case MotionEvent.ACTION_DOWN: kind = "down"; break;
            case MotionEvent.ACTION_MOVE: kind = "move"; break;
            case MotionEvent.ACTION_UP: kind = "up"; break;
            case MotionEvent.ACTION_CANCEL: kind = "cancel"; break;
            default: return true;
        }
        listener.onTouch(kind, event.getX() / Math.max(1, getWidth()), event.getY() / Math.max(1, getHeight()));
        return true;
    }
}
