package com.asgardian.friday;

import org.vosk.Model;
import org.vosk.Recognizer;

import java.io.ByteArrayOutputStream;
import java.util.ArrayDeque;

/**
 * Takes sound in small pieces and decides when she's been spoken to. Once you've said
 * "Friday" and started a request, it keeps recording until you stop talking, so her full
 * hearing gets the whole thing.
 */
final class Ear {
    interface Act { void on(Words.Meaning meaning, byte[] sound, String heard); }

    private static final int RATE = 16000, BEFORE = RATE * 2 * 7 / 10, MOST = RATE * 2 * 20;
    private static final long WAIT_FOR_REST = 4000;  // "Friday..." pause "...what's the time?"
    private static final long DONE_AFTER = 1300;     // this much quiet ends a request
    private static final long LONGEST = 15000;

    private final Recognizer words;
    private final Act act;
    private final ArrayDeque<byte[]> lead = new ArrayDeque<>();  // just before you started
    private int leadBytes;
    private ByteArrayOutputStream now = new ByteArrayOutputStream();
    private byte[] named;  // her name on its own, waiting to see if a request follows
    private long namedAt;
    private ByteArrayOutputStream request;  // non-null while taking down a request
    private long requestFrom, lastLoud;
    private String requestHeard;
    private double floor = 200;  // how loud the room is when nobody's talking

    Ear(Model model, Act act) throws java.io.IOException {
        words = new Recognizer(model, RATE, Words.GRAMMAR);
        words.setWords(true);
        this.act = act;
    }

    boolean busy() {
        return request != null;
    }

    private static double loudness(byte[] b, int n) {
        double sum = 0;
        for (int i = 0; i + 1 < n; i += 2) {
            int s = (short) ((b[i] & 255) | b[i + 1] << 8);
            sum += (double) s * s;
        }
        return Math.sqrt(sum / Math.max(1, n / 2));
    }

    void feed(byte[] piece, int length, long clock) {
        byte[] copy = java.util.Arrays.copyOf(piece, length);
        double loud = loudness(copy, length);
        if (request != null) {
            request.write(copy, 0, length);
            if (loud > Math.max(350, floor * 2.5)) lastLoud = clock;
            if (clock - lastLoud > DONE_AFTER || clock - requestFrom > LONGEST) {
                byte[] sound = request.toByteArray();
                request = null;
                words.reset();
                act.on(Words.Meaning.PROMPT, sound, requestHeard);
            }
            return;
        }
        if (now.size() == 0) {  // between phrases: learn the room, keep a little lead-in
            floor = floor * 0.95 + loud * 0.05;
            lead.addLast(copy);
            leadBytes += length;
            while (leadBytes - lead.peekFirst().length > BEFORE) leadBytes -= lead.removeFirst().length;
        }
        if (now.size() < MOST) now.write(copy, 0, length);
        if (words.acceptWaveForm(copy, length)) ended(words.getResult(), clock);
        if (named != null && clock - namedAt > WAIT_FOR_REST) named = null;
    }

    void finish(long clock) {
        if (request == null) ended(words.getFinalResult(), clock);
        // a request still being taken down is finished by the quiet after it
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
        if (named != null && meaning != Words.Meaning.NAME && meaning != Words.Meaning.FIND
                && clock - namedAt <= WAIT_FOR_REST) {
            ByteArrayOutputStream both = new ByteArrayOutputStream();
            both.write(named, 0, named.length);
            both.write(sound, 0, sound.length);
            named = null;
            take(both.toByteArray(), result, clock);
            return;
        }
        named = null;
        if (meaning == Words.Meaning.PROMPT) {
            take(sound, result, clock);
            return;
        }
        if (meaning == Words.Meaning.NAME) {
            named = sound;
            namedAt = clock;
        }
        act.on(meaning, sound, result);
    }

    /** Start taking down a request, carrying on from what's been said so far. */
    private void take(byte[] soFar, String heard, long clock) {
        request = new ByteArrayOutputStream();
        request.write(soFar, 0, soFar.length);
        requestFrom = lastLoud = clock;
        requestHeard = heard;
    }

    void reset() {
        words.reset();
        now = new ByteArrayOutputStream();
        lead.clear();
        leadBytes = 0;
        named = null;
        request = null;
    }

    void close() {
        words.close();
    }
}
