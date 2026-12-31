package com.asgardian.friday;

import android.Manifest;
import android.app.role.RoleManager;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.PowerManager;
import android.graphics.Color;
import android.os.Bundle;
import android.provider.Settings;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;

/** Friday, full screen, from her icon. */
public class MainActivity extends Face {
    private TextView offer, ears, update;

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

        ears = new TextView(this);
        ears.setTextColor(Color.rgb(28, 216, 164));
        ears.setTextSize(13);
        ears.setGravity(android.view.Gravity.CENTER);
        ears.setPadding(space, space / 2, space, space / 2);
        ears.setBackgroundColor(Color.rgb(12, 24, 33));
        ears.setOnClickListener(v -> switchEars(!Listen.wanted(this)));
        box.addView(ears, 1, new LinearLayout.LayoutParams(-1, -2));
        if (BuildConfig.DEBUG && getIntent().getBooleanExtra("listen", false)) switchEars(true);

        update = new TextView(this);
        update.setTextColor(Color.rgb(8, 14, 20));
        update.setTextSize(14);
        update.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        update.setGravity(android.view.Gravity.CENTER);
        update.setPadding(space, space, space, space);
        update.setBackgroundColor(Color.rgb(28, 216, 164));
        update.setVisibility(View.GONE);
        update.setOnClickListener(v -> Updates.install(this, update));
        box.addView(update, 0, new LinearLayout.LayoutParams(-1, -2));
    }

    private void switchEars(boolean on) {
        if (on && Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 3);
        }
        if (on && !getSystemService(PowerManager.class).isIgnoringBatteryOptimizations(getPackageName())) {
            try {  // otherwise the phone may put her to sleep
                startActivity(new Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,
                        Uri.parse("package:" + getPackageName())));
            } catch (ActivityNotFoundException ignored) { }
        }
        Listen.want(this, on);
        showEars();
    }

    private void showEars() {
        ears.setText(Listen.wanted(this)
                ? "HEARS \"FRIDAY\" WHILE CLOSED: ON  \u00b7  TAP TO TURN OFF"
                : "LET HER HEAR \"FRIDAY\" WHILE CLOSED: OFF  \u00b7  TAP TO TURN ON");
    }

    @Override protected View wrap(LinearLayout box) {
        return box;
    }

    @Override protected void onResume() {
        super.onResume();
        RoleManager roles = getSystemService(RoleManager.class);
        boolean hers = roles != null && roles.isRoleHeld(RoleManager.ROLE_ASSISTANT);
        offer.setVisibility(hers ? View.GONE : View.VISIBLE);
        // Started again here after a restart, while she's on screen, which Android allows.
        if (Listen.wanted(this) && Listen.live == null) Listen.want(this, true);
        showEars();
        Updates.check(this, update);
    }
}
