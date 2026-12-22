package com.asgardian.friday;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Android won't let her start the microphone by herself after a restart, so she asks. */
public class Boot extends BroadcastReceiver {
    @Override public void onReceive(Context c, Intent intent) {
        if (!Intent.ACTION_BOOT_COMPLETED.equals(intent.getAction()) || !Listen.wanted(c)) return;
        NotificationManager notes = c.getSystemService(NotificationManager.class);
        notes.createNotificationChannel(new NotificationChannel("boot", "After a restart",
                NotificationManager.IMPORTANCE_DEFAULT));
        notes.notify(8, new Notification.Builder(c, "boot")
                .setSmallIcon(android.R.drawable.ic_btn_speak_now)
                .setContentTitle("F.R.I.D.A.Y")
                .setContentText("Tap so I can listen for my name again")
                .setAutoCancel(true)
                .setContentIntent(PendingIntent.getActivity(c, 0, new Intent(c, MainActivity.class),
                        PendingIntent.FLAG_IMMUTABLE))
                .build());
    }
}
