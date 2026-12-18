package com.asgardian.friday;

import android.app.role.RoleManager;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.graphics.Color;
import android.os.Bundle;
import android.provider.Settings;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;

/** Friday, full screen, from her icon. */
public class MainActivity extends Face {
    private TextView offer;

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        offer = new TextView(this);
        offer.setText("MAKE HER THE SIDE BUTTON ASSISTANT");
        offer.setTextColor(Color.rgb(28, 216, 164));
        offer.setTextSize(14);
        offer.setGravity(android.view.Gravity.CENTER);
        int space = Math.round(14 * getResources().getDisplayMetrics().density);
        offer.setPadding(space, space, space, space);
        offer.setBackgroundColor(Color.rgb(16, 34, 47));
        offer.setOnClickListener(v -> {
            for (String page : new String[]{Settings.ACTION_VOICE_INPUT_SETTINGS,
                    Settings.ACTION_MANAGE_DEFAULT_APPS_SETTINGS, Settings.ACTION_SETTINGS}) {
                try {
                    startActivity(new Intent(page));
                    return;
                } catch (ActivityNotFoundException ignored) { }
            }
        });
        box.addView(offer, 0, new LinearLayout.LayoutParams(-1, -2));
    }

    @Override protected View wrap(LinearLayout box) {
        return box;
    }

    @Override protected void onResume() {
        super.onResume();
        RoleManager roles = getSystemService(RoleManager.class);
        boolean hers = roles != null && roles.isRoleHeld(RoleManager.ROLE_ASSISTANT);
        offer.setVisibility(hers ? View.GONE : View.VISIBLE);
    }
}
