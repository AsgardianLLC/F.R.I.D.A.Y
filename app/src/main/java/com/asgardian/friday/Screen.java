package com.asgardian.friday;

import android.graphics.Bitmap;
import android.os.Handler;
import android.os.Looper;
import android.util.Base64;

import java.io.ByteArrayOutputStream;

/** The last picture of the screen. Kept in memory only, and handed over once. */
final class Screen {
    private static String picture;
    private static long at;
    private static Runnable waiting;

    private Screen() { }

    static synchronized void keep(Bitmap full) {
        Bitmap plain = full.getConfig() == Bitmap.Config.HARDWARE
                ? full.copy(Bitmap.Config.ARGB_8888, false) : full;
        float scale = Math.min(1f, 1800f / Math.max(plain.getWidth(), plain.getHeight()));
        Bitmap small = Bitmap.createScaledBitmap(plain, Math.round(plain.getWidth() * scale),
                Math.round(plain.getHeight() * scale), true);
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        small.compress(Bitmap.CompressFormat.JPEG, 85, out);
        picture = Base64.encodeToString(out.toByteArray(), Base64.NO_WRAP);
        at = System.currentTimeMillis();
        if (waiting != null) new Handler(Looper.getMainLooper()).post(waiting);
    }

    static synchronized void arrived(Runnable then) {
        waiting = then;
    }

    static synchronized void forget() {
        picture = null;
    }

    static synchronized String take() {
        String fresh = System.currentTimeMillis() - at < 60_000 ? picture : null;
        picture = null;
        return fresh;
    }
}
