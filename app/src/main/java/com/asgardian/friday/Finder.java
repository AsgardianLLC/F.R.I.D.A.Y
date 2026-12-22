package com.asgardian.friday;

import android.content.Context;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraManager;
import android.media.AudioAttributes;
import android.media.AudioManager;
import android.media.MediaPlayer;
import android.media.ToneGenerator;
import android.os.Handler;
import android.os.Looper;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.util.Log;

/** "I'm over here, boss!" at full volume, with the light flashing, until the phone is found. */
final class Finder {
    private static final long FOR = 45_000;
    private final Context context;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final AudioManager audio;
    private MediaPlayer player;
    private ToneGenerator beep;
    private String torch;
    private boolean lit, on;
    private int before = -1;
    private long until;
    private final Runnable done;

    Finder(Context context, Runnable done) {
        this.context = context.getApplicationContext();
        this.done = done;
        audio = (AudioManager) context.getSystemService(Context.AUDIO_SERVICE);
    }

    boolean ringing() {
        return on;
    }

    void start() {
        if (on) {
            until = System.currentTimeMillis() + FOR;
            return;
        }
        on = true;
        until = System.currentTimeMillis() + FOR;
        Log.i("Friday", "ringing to be found");
        try {
            before = audio.getStreamVolume(AudioManager.STREAM_ALARM);
            audio.setStreamVolume(AudioManager.STREAM_ALARM, audio.getStreamMaxVolume(AudioManager.STREAM_ALARM), 0);
        } catch (Exception ignored) { }  // Do Not Disturb can refuse; she still rings
        try {
            beep = new ToneGenerator(AudioManager.STREAM_ALARM, 100);
        } catch (Exception ignored) { }
        try {
            CameraManager cams = (CameraManager) context.getSystemService(Context.CAMERA_SERVICE);
            for (String id : cams.getCameraIdList()) {
                Boolean flash = cams.getCameraCharacteristics(id).get(CameraCharacteristics.FLASH_INFO_AVAILABLE);
                if (Boolean.TRUE.equals(flash)) { torch = id; break; }
            }
        } catch (Exception ignored) { }
        say();
        blink();
    }

    private void say() {
        if (!on) return;
        if (System.currentTimeMillis() > until) { stop(); return; }
        try {
            Vibrator buzz = context.getSystemService(Vibrator.class);
            if (buzz != null) buzz.vibrate(VibrationEffect.createWaveform(new long[]{0, 400, 150, 400}, -1));
        } catch (Exception ignored) { }
        try {
            player = MediaPlayer.create(context, R.raw.over_here, new AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_ALARM)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build(),
                    audio.generateAudioSessionId());
            player.setOnCompletionListener(p -> {
                p.release();
                if (player == p) player = null;
                if (beep != null) beep.startTone(ToneGenerator.TONE_PROP_BEEP2, 500);
                handler.postDelayed(this::say, 1300);
            });
            player.start();
        } catch (Exception e) {
            if (beep != null) beep.startTone(ToneGenerator.TONE_CDMA_ALERT_CALL_GUARD, 900);
            handler.postDelayed(this::say, 1500);
        }
    }

    private void blink() {
        if (!on) return;
        lit = !lit;
        light(lit);
        handler.postDelayed(this::blink, 350);
    }

    private void light(boolean shine) {
        if (torch == null) return;
        try {
            ((CameraManager) context.getSystemService(Context.CAMERA_SERVICE)).setTorchMode(torch, shine);
        } catch (Exception ignored) { }
    }

    void stop() {
        if (!on) return;
        on = false;
        Log.i("Friday", "found");
        handler.removeCallbacksAndMessages(null);
        if (player != null) { try { player.stop(); player.release(); } catch (Exception ignored) { } player = null; }
        if (beep != null) { beep.release(); beep = null; }
        light(false);
        if (before >= 0) {
            try { audio.setStreamVolume(AudioManager.STREAM_ALARM, before, 0); } catch (Exception ignored) { }
        }
        done.run();
    }
}
