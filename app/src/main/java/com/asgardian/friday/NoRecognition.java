package com.asgardian.friday;

import android.content.Intent;
import android.speech.RecognitionService;
import android.speech.SpeechRecognizer;

/** Android wants every assistant to name one of these. She does her own listening. */
public class NoRecognition extends RecognitionService {
    @Override protected void onStartListening(Intent intent, Callback callback) {
        try {
            callback.error(SpeechRecognizer.ERROR_CLIENT);
        } catch (Exception ignored) { }
    }
    @Override protected void onCancel(Callback callback) { }
    @Override protected void onStopListening(Callback callback) { }
}
