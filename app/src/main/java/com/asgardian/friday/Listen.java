package com.asgardian.friday;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;
import android.util.Log;

import org.vosk.LibVosk;
import org.vosk.LogLevel;
import org.vosk.Model;
import org.vosk.android.StorageService;

import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaRecorder;
import android.os.SystemClock;

import java.io.InputStream;

/**
 * Listens for her name while she's closed. Everything here stays on the phone: a small
 * word listener that only knows "Friday" and the find-me phrases. Nothing is sent anywhere.
 */
public class Listen extends Service {
    static final String OFF = "off", FOUND = "found", PREFS = "friday";
    private static final int NOTE = 7;
    static Listen live;
    private static boolean held;  // her own page is using the microphone

    private final Handler main = new Handler(Looper.getMainLooper());
    private Model model;
    private Thread ears;
    private volatile boolean running, paused;
    private PowerManager.WakeLock awake;
    private Finder finder;
    private final BroadcastReceiver screenOn = new BroadcastReceiver() {
        @Override public void onReceive(Context c, Intent i) {
            if (finder != null) finder.stop();  // picked up: she can stop
        }
    };

    static boolean wanted(Context c) {
        return c.getSharedPreferences(PREFS, MODE_PRIVATE).getBoolean("listen", false);
    }

    static void want(Context c, boolean yes) {
        c.getSharedPreferences(PREFS, MODE_PRIVATE).edit().putBoolean("listen", yes).apply();
        if (yes) c.startForegroundService(new Intent(c, Listen.class));
        else c.stopService(new Intent(c, Listen.class));
    }

    /** Her page has the microphone: step aside until it's done. */
    static void hold(boolean yes) {
        held = yes;
        if (live != null) live.main.post(live::pauseIfNeeded);
    }

    @Override public void onCreate() {
        super.onCreate();
        live = this;
        finder = new Finder(this, this::pauseIfNeeded);
        show("Listening for \"Friday\"", false);
        awake = getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "friday:ears");
        awake.acquire();
        registerReceiver(screenOn, new IntentFilter(Intent.ACTION_SCREEN_ON));
        LibVosk.setLogLevel(LogLevel.WARNINGS);
        StorageService.unpack(this, "model", "model", m -> {
            model = m;
            startEars();
        }, e -> {
            Log.e("Friday", "couldn't load the word listener", e);
            show("Couldn't start listening. Turn it off and on in Friday.", false);
        });
    }

    private void startEars() {
        running = true;
        ears = new Thread(this::listen, "friday-ears");
        ears.start();
    }

    /** The microphone, a tenth of a second at a time. Let go while her page has it. */
    private void listen() {
        Ear ear;
        try {
            ear = new Ear(model, this::heard);
        } catch (Exception e) {
            Log.e("Friday", "couldn't start the word listener", e);
            return;
        }
        byte[] piece = new byte[3200];
        AudioRecord mic = null;
        while (running) {
            if (paused && !ear.busy()) {
                if (mic != null) { mic.stop(); mic.release(); mic = null; ear.reset(); }
                SystemClock.sleep(300);
                continue;
            }
            if (mic == null) {
                try {
                    mic = new AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, 16000,
                            AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT,
                            Math.max(AudioRecord.getMinBufferSize(16000, AudioFormat.CHANNEL_IN_MONO,
                                    AudioFormat.ENCODING_PCM_16BIT), 16000));
                    mic.startRecording();
                    Log.i("Friday", "listening for her name");
                } catch (Exception e) {
                    Log.e("Friday", "couldn't open the microphone", e);
                    if (mic != null) mic.release();
                    mic = null;
                    SystemClock.sleep(3000);
                    continue;
                }
            }
            int n = mic.read(piece, 0, piece.length);
            if (n > 0) ear.feed(piece, n, SystemClock.elapsedRealtime());
            else SystemClock.sleep(100);
        }
        if (mic != null) { mic.stop(); mic.release(); }
        ear.close();
    }

    private void pauseIfNeeded() {
        if (live != this) return;
        paused = held || finder.ringing();
        if (!finder.ringing()) show("Listening for \"Friday\"", false);
    }

    @Override public int onStartCommand(Intent intent, int flags, int id) {
        String what = intent == null ? null : intent.getAction();
        if (OFF.equals(what)) {
            want(this, false);
        } else if (FOUND.equals(what)) {
            finder.stop();
        }
        return START_STICKY;
    }

    /** What happens when she hears something that means her. */
    void heard(Words.Meaning meaning, byte[] sound, String result) {
        Log.i("Friday", "heard " + result.replaceAll("\\s+", " ") + " -> " + meaning);
        main.post(() -> act(meaning, sound));
    }

    private void act(Words.Meaning meaning, byte[] sound) {
        if (meaning == Words.Meaning.FIND) {
            finder.start();
            pauseIfNeeded();
            show("Here I am! Tap when you've found me", true);
        } else if (meaning == Words.Meaning.PROMPT) {
            Heard.keep(sound);
            if (!AssistantService.open()) {
                try {
                    startActivity(new Intent(this, PanelActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
                } catch (Exception ignored) { }
            }
        }
    }

    /** For the virtual-phone test: hear a recording instead of the microphone. */
    void hearFile(InputStream sound) throws Exception {
        java.io.ByteArrayOutputStream all = new java.io.ByteArrayOutputStream();
        byte[] block = new byte[8192];
        int n;
        while ((n = sound.read(block)) > 0) all.write(block, 0, n);
        byte[] wav = all.toByteArray();
        int at = 12;  // past the "RIFF....WAVE" header, to the "data" part
        while (at + 8 < wav.length && !new String(wav, at, 4, "US-ASCII").equals("data")) {
            at += 8 + ((wav[at + 4] & 255) | (wav[at + 5] & 255) << 8 | (wav[at + 6] & 255) << 16);
        }
        at += 8;
        byte[] pcm = java.util.Arrays.copyOfRange(wav, at, wav.length);
        byte[] quiet = new byte[16000 * 2 * 2];  // two seconds of silence after
        byte[] both = java.util.Arrays.copyOf(pcm, pcm.length + quiet.length);
        Ear ear = new Ear(model, this::heard);
        long clock = 0;
        for (int i = 0; i < both.length; i += 3200) {
            int len = Math.min(3200, both.length - i);
            ear.feed(java.util.Arrays.copyOfRange(both, i, i + len), len, clock);
            clock += 100;
        }
        ear.finish(clock);
        ear.close();
    }

    void found() {
        finder.stop();
    }

    boolean ready() {
        return model != null;
    }

    private void show(String text, boolean ringing) {
        NotificationManager notes = getSystemService(NotificationManager.class);
        notes.createNotificationChannel(new NotificationChannel("ears", "Listening for Friday",
                NotificationManager.IMPORTANCE_LOW));
        PendingIntent open = PendingIntent.getActivity(this, 0, new Intent(this, MainActivity.class),
                PendingIntent.FLAG_IMMUTABLE);
        String act = ringing ? FOUND : OFF;
        PendingIntent button = PendingIntent.getService(this, ringing ? 2 : 1,
                new Intent(this, Listen.class).setAction(act), PendingIntent.FLAG_IMMUTABLE);
        Notification note = new Notification.Builder(this, "ears")
                .setSmallIcon(android.R.drawable.ic_btn_speak_now)
                .setContentTitle("F.R.I.D.A.Y")
                .setContentText(text)
                .setContentIntent(ringing ? button : open)
                .setOngoing(true)
                .addAction(new Notification.Action.Builder(null, ringing ? "Found it" : "Turn off", button).build())
                .build();
        try {
            if (Build.VERSION.SDK_INT >= 30) {
                startForeground(NOTE, note, ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE);
            } else {
                startForeground(NOTE, note);
            }
        } catch (RuntimeException notNow) {
            // Android restarted her in the background, where it won't allow the microphone.
            Log.w("Friday", "can't listen from the background", notNow);
            new Boot().onReceive(this, new Intent(Intent.ACTION_BOOT_COMPLETED));
            stopSelf();
        }
    }

    @Override public void onDestroy() {
        live = null;
        try { unregisterReceiver(screenOn); } catch (Exception ignored) { }
        finder.stop();
        running = false;
        if (awake.isHeld()) awake.release();
        super.onDestroy();
    }

    @Override public IBinder onBind(Intent intent) { return null; }
}
