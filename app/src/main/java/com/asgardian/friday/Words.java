package com.asgardian.friday;

import org.json.JSONArray;
import org.json.JSONObject;

/** What a phrase she heard means. Kept strict, so talk around the house doesn't set her off. */
final class Words {
    enum Meaning { NOTHING, OPEN, FIND }

    /** The only phrases the listener chooses between. Anything else comes out as [unk]. */
    static final String GRAMMAR = new JSONArray()
            .put("friday").put("hey friday")
            .put("friday where are you").put("where are you friday").put("hey friday where are you")
            .put("friday where's my phone").put("friday where is my phone")
            .put("where's my phone friday").put("where is my phone friday")
            .put("hey friday where's my phone").put("hey friday where is my phone")
            .put("[unk]").toString();

    private Words() { }

    /** result is the listener's JSON, with each word and how sure it was. */
    static Meaning of(String result) {
        try {
            JSONObject heard = new JSONObject(result);
            String text = heard.optString("text", "").trim();
            if (text.isEmpty() || text.contains("[unk]") || !text.contains("friday")) return Meaning.NOTHING;
            JSONArray each = heard.optJSONArray("result");
            if (each != null) {
                for (int i = 0; i < each.length(); i++) {
                    JSONObject w = each.getJSONObject(i);
                    if (w.optString("word").equals("friday") && w.optDouble("conf", 1) < 0.8) return Meaning.NOTHING;
                }
            }
            return text.contains("where") ? Meaning.FIND : Meaning.OPEN;
        } catch (Exception e) {
            return Meaning.NOTHING;
        }
    }
}
