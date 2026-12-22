package com.asgardian.friday;

import android.util.Base64;

/** What you said after "Friday" while she was closed, handed to her page once. Memory only. */
final class Heard {
    private static String sound;
    private static long at;

    private Heard() { }

    static synchronized void keep(byte[] pcm) {
        sound = Base64.encodeToString(pcm, Base64.NO_WRAP);
        at = System.currentTimeMillis();
    }

    static synchronized String take() {
        String fresh = System.currentTimeMillis() - at < 30_000 ? sound : null;
        sound = null;
        return fresh;
    }
}
