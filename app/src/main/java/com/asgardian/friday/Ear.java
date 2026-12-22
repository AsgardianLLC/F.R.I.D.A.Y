package com.asgardian.friday;

import org.vosk.Model;
import org.vosk.Recognizer;

import java.io.ByteArrayOutputStream;
import java.util.ArrayDeque;

/**
 * Takes sound in small pieces and decides when she's been spoken to. Keeps the sound of
 * what you said after her name, so her full hearing can work out the words.
 */
final class Ear {
    interface Act { void on(Words.Meaning meaning, byte[] sound, String heard); }

    private static final int RATE = 16000, BEFORE = RATE * 2 * 7 / 10, MOST = RATE * 2 * 20;
    private static final long WAIT_FOR_REST = 4000;  // "Friday..." pause "...what's the time?"

    private final Recognizer words;
    private final Act act;
    private final ArrayDeque<byte[]> lead = new ArrayDeque<>();  // just before you started
    private int leadBytes;
    private ByteArrayOutputStream now = new ByteArrayOutputStream();
    private byte[] named;  // her name on its own, waiting to see if a request follows
    private long namedAt;

    Ear(Model model, Act act) throws java.io.IOException {
        words = new Recognizer(model, RATE, Words.GRAMMAR);
        words.setWords(true);
        this.act = act;
    }

    void feed(byte[] piece, int length, long clock) {
        byte[] copy = java.util.Arrays.copyOf(piece, length);
        if (now.size() == 0) {  // keep a little sound from before, so the first word isn't cut
            lead.addLast(copy);
            leadBytes += length;
            while (leadBytes - lead.peekFirst().length > BEFORE) leadBytes -= lead.removeFirst().length;
        }
        if (now.size() < MOST) now.write(copy, 0, length);
        if (words.acceptWaveForm(copy, length)) ended(words.getResult(), clock);
        if (named != null && clock - namedAt > WAIT_FOR_REST) named = null;
    }

    void finish(long clock) {
        ended(words.getFinalResult(), clock);
    }

    private void ended(String result, long clock) {
        ByteArrayOutputStream all = new ByteArrayOutputStream();
        for (byte[] b : lead) all.write(b, 0, b.length);
        byte[] said = now.toByteArray();
        all.write(said, 0, said.length);
        byte[] sound = all.toByteArray();
        now = new ByteArrayOutputStream();
        lead.clear();
        leadBytes = 0;
        Words.Meaning meaning = Words.of(result);
        if (meaning == Words.Meaning.SILENCE) return;
        if (named != null && meaning != Words.Meaning.NAME && clock - namedAt <= WAIT_FOR_REST) {
            ByteArrayOutputStream both = new ByteArrayOutputStream();
            both.write(named, 0, named.length);
            both.write(sound, 0, sound.length);
            named = null;
            act.on(meaning == Words.Meaning.FIND ? meaning : Words.Meaning.PROMPT, both.toByteArray(), result);
            return;
        }
        if (meaning == Words.Meaning.NAME) {
            named = sound;
            namedAt = clock;
        }
        act.on(meaning, sound, result);
    }

    void reset() {
        words.reset();
        now = new ByteArrayOutputStream();
        lead.clear();
        leadBytes = 0;
        named = null;
    }

    void close() {
        words.close();
    }
}
