package com.asgardian.friday;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.util.Log;

import java.io.InputStream;

/** Test build only: plays a recording to her ears, as if someone said it. */
public class TestEars extends BroadcastReceiver {
    @Override public void onReceive(Context c, Intent intent) {
        if (intent.getBooleanExtra("found", false)) {
            new android.os.Handler(android.os.Looper.getMainLooper()).post(() -> {
                if (Listen.live != null) Listen.live.found();
            });
            return;
        }
        String name = intent.getStringExtra("file");
        PendingResult later = goAsync();
        new Thread(() -> {
            try (InputStream sound = c.getAssets().open("heard/" + name)) {
                if (Listen.live == null || !Listen.live.ready()) Log.i("FridayTest", name + ": not listening");
                else { Log.i("FridayTest", "playing " + name); Listen.live.hearFile(sound); }
            } catch (Exception e) {
                Log.e("FridayTest", name, e);
            }
            later.finish();
        }).start();
    }
}
