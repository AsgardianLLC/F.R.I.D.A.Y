package com.asgardian.friday;

import android.os.Bundle;
import android.service.voice.VoiceInteractionService;
import android.service.voice.VoiceInteractionSession;

public class AssistantService extends VoiceInteractionService {
    private static AssistantService live;

    @Override public void onReady() {
        super.onReady();
        live = this;
    }

    @Override public void onShutdown() {
        live = null;
        super.onShutdown();
    }

    /** Opens her the same way the side button does. False if she isn't the assistant. */
    static boolean open() {
        if (live == null) return false;
        live.showSession(new Bundle(),
                VoiceInteractionSession.SHOW_WITH_ASSIST | VoiceInteractionSession.SHOW_WITH_SCREENSHOT);
        return true;
    }
}
