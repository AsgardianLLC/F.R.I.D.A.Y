package com.asgardian.friday;

import org.json.JSONArray;
import org.json.JSONObject;

/**
 * What a stretch of speech meant. Her name only counts at the very start, with something
 * after it: "Friday, what's the weather?" does; "I'm working Friday" doesn't.
 */
final class Words {
    enum Meaning { SILENCE, OTHER, NAME, PROMPT, FIND }

    /** The phrases the on-phone listener knows. Any other words come out as [unk]. */
    static final String GRAMMAR = new JSONArray()
            .put("friday").put("hey friday")
            .put("friday where are you").put("hey friday where are you").put("where are you friday")
            .put("friday where's my phone").put("friday where is my phone")
            .put("hey friday where's my phone").put("hey friday where is my phone")
            .put("where's my phone friday").put("where is my phone friday")
            .put("[unk]").toString();

    private static final String[] FINDS = {
            "friday where are you", "hey friday where are you", "where are you friday",
            "friday where's my phone", "friday where is my phone", "hey friday where's my phone",
            "hey friday where is my phone", "where's my phone friday", "where is my phone friday"};

    private Words() { }

    static Meaning of(String result) {
        try {
            JSONObject heard = new JSONObject(result);
            String text = heard.optString("text", "").trim().replaceAll("\\s+", " ");
            if (text.isEmpty()) return Meaning.SILENCE;
            JSONArray each = heard.optJSONArray("result");
            if (each != null) {
                for (int i = 0; i < each.length(); i++) {
                    JSONObject w = each.getJSONObject(i);
                    if (w.optString("word").equals("friday") && w.optDouble("conf", 1) < 0.75) return Meaning.OTHER;
                }
            }
            for (String find : FINDS) if (text.equals(find)) return Meaning.FIND;
            if (text.equals("friday") || text.equals("hey friday")) return Meaning.NAME;
            if (text.startsWith("friday ") || text.startsWith("hey friday ")) return Meaning.PROMPT;
            return Meaning.OTHER;
        } catch (Exception e) {
            return Meaning.SILENCE;
        }
    }
}
