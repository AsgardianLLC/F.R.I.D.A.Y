package com.asgardian.friday;

import android.app.Activity;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInstaller;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.widget.TextView;

import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;

/**
 * Looks for a newer Friday on her GitHub, and installs it when you tap the bar. Android only
 * accepts it if it's signed with the same key as this one, so nobody else's app can slip in.
 */
final class Updates {
    private static final Handler main = new Handler(Looper.getMainLooper());
    private static int newest;
    private static boolean busy;

    private Updates() { }

    private static String where(Context c) {
        return c.getString(R.string.updates);
    }

    private static int mine(Context c) {
        try {
            return c.getPackageManager().getPackageInfo(c.getPackageName(), 0).versionCode;
        } catch (Exception e) {
            return Integer.MAX_VALUE;
        }
    }

    /** Shows the bar if there's a newer version. */
    static void check(Activity a, TextView bar) {
        if (busy || bar.getVisibility() == android.view.View.VISIBLE) return;
        new Thread(() -> {
            try {
                HttpURLConnection get = (HttpURLConnection) new URL(where(a) + "version.txt?t="
                        + System.currentTimeMillis() / 60000).openConnection();
                get.setConnectTimeout(8000);
                get.setReadTimeout(8000);
                String text;
                try (InputStream in = get.getInputStream()) {
                    text = new String(in.readAllBytes(), "UTF-8").trim();
                }
                newest = Integer.parseInt(text.split("\\s+")[0]);
                if (newest > mine(a)) main.post(() -> {
                    bar.setText("NEW VERSION OF FRIDAY READY  \u00b7  TAP TO UPDATE");
                    bar.setVisibility(android.view.View.VISIBLE);
                });
            } catch (Exception ignored) { }  // no internet: try again next time
        }).start();
    }

    static void install(Activity a, TextView bar) {
        if (busy) return;
        if (!a.getPackageManager().canRequestPackageInstalls()) {
            bar.setText("ALLOW \"INSTALL UNKNOWN APPS\" FOR FRIDAY, THEN COME BACK AND TAP HERE");
            a.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                    Uri.parse("package:" + a.getPackageName())));
            return;
        }
        busy = true;
        bar.setText("DOWNLOADING THE UPDATE...");
        new Thread(() -> {
            try {
                HttpURLConnection get = (HttpURLConnection) new URL(where(a) + "Friday.apk?v=" + newest)
                        .openConnection();
                get.setConnectTimeout(10000);
                get.setReadTimeout(30000);
                long size = get.getContentLengthLong();
                PackageInstaller installer = a.getPackageManager().getPackageInstaller();
                PackageInstaller.SessionParams params = new PackageInstaller.SessionParams(
                        PackageInstaller.SessionParams.MODE_FULL_INSTALL);
                params.setAppPackageName(a.getPackageName());
                int id = installer.createSession(params);
                try (PackageInstaller.Session session = installer.openSession(id)) {
                    try (InputStream in = get.getInputStream();
                         OutputStream out = session.openWrite("friday.apk", 0, size)) {
                        byte[] block = new byte[65536];
                        long done = 0;
                        int n, shown = -1;
                        while ((n = in.read(block)) > 0) {
                            out.write(block, 0, n);
                            done += n;
                            int pct = size > 0 ? (int) (done * 100 / size) : 0;
                            if (pct != shown) {
                                shown = pct;
                                main.post(() -> bar.setText("DOWNLOADING THE UPDATE... " + pct + "%"));
                            }
                        }
                        session.fsync(out);
                    }
                    Intent back = new Intent(a, Installed.class).setPackage(a.getPackageName());
                    session.commit(PendingIntent.getBroadcast(a, id, back,
                            PendingIntent.FLAG_MUTABLE | PendingIntent.FLAG_UPDATE_CURRENT).getIntentSender());
                }
                main.post(() -> bar.setText("INSTALLING... TAP UPDATE WHEN ANDROID ASKS"));
            } catch (Exception e) {
                main.post(() -> bar.setText("THE UPDATE DIDN'T DOWNLOAD. TAP TO TRY AGAIN"));
            } finally {
                busy = false;
            }
        }).start();
    }

    /** Android's answer: usually "ask the user first", which shows its Update screen. */
    public static class Installed extends BroadcastReceiver {
        @Override public void onReceive(Context c, Intent intent) {
            int status = intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
            if (status == PackageInstaller.STATUS_PENDING_USER_ACTION) {
                Intent ask = intent.getParcelableExtra(Intent.EXTRA_INTENT);
                if (ask != null) c.startActivity(ask.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            } else if (status != PackageInstaller.STATUS_SUCCESS) {
                android.widget.Toast.makeText(c, "Friday's update didn't install: "
                        + intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE),
                        android.widget.Toast.LENGTH_LONG).show();
            }
        }
    }
}
