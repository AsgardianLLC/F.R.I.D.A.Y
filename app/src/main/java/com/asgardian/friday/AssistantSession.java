package com.asgardian.friday;

import android.content.Context;
import android.content.Intent;
import android.graphics.Bitmap;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.service.voice.VoiceInteractionSession;

/** Runs when the side button is held: keeps the picture of the screen, then opens her panel. */
class AssistantSession extends VoiceInteractionSession {
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Runnable open = this::open;
    private boolean opened;

    AssistantSession(Context context) {
        super(context);
    }

    @Override public void onPrepareShow(Bundle args, int flags) {
        super.onPrepareShow(args, flags);
        setUiEnabled(false);  // the panel is drawn by PanelActivity instead
    }

    @Override public void onShow(Bundle args, int flags) {
        super.onShow(args, flags);
        opened = false;
        Screen.forget();
        // Wait for the picture, but not for long: it may be turned off in Settings.
        handler.postDelayed(open, (flags & SHOW_WITH_SCREENSHOT) != 0 ? 1200 : 0);
    }

    @Override public void onHandleScreenshot(Bitmap picture) {
        if (picture != null) Screen.keep(picture);
        handler.removeCallbacks(open);
        open();
    }

    private void open() {
        if (opened) return;
        opened = true;
        startAssistantActivity(new Intent(getContext(), PanelActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
    }

    @Override public void onHide() {
        handler.removeCallbacks(open);
        super.onHide();
    }
}
