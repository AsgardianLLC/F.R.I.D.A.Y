package com.asgardian.friday;

import android.content.Intent;
import android.graphics.Outline;
import android.view.Gravity;
import android.view.View;
import android.view.ViewOutlineProvider;
import android.view.WindowInsets;
import android.widget.FrameLayout;
import android.widget.LinearLayout;

/** Friday over the top of whatever you were doing. Tap above her to close. */
public class PanelActivity extends Face {
    @Override protected View wrap(LinearLayout box) {
        FrameLayout all = new FrameLayout(this);
        all.setOnClickListener(v -> finish());
        int tall = Math.round(getResources().getDisplayMetrics().heightPixels * 0.68f);
        float round = 26 * getResources().getDisplayMetrics().density;
        box.setClickable(true);
        box.setOutlineProvider(new ViewOutlineProvider() {
            @Override public void getOutline(View v, Outline outline) {
                outline.setRoundRect(0, 0, v.getWidth(), v.getHeight() + Math.round(round), round);
            }
        });
        box.setClipToOutline(true);
        all.addView(box, new FrameLayout.LayoutParams(-1, tall, Gravity.BOTTOM));
        return all;
    }

    @Override protected void pad(WindowInsets in) {
        android.graphics.Insets edge = bars(in);
        box.setPadding(edge.left, 0, edge.right, edge.bottom);  // the top isn't under the status bar
    }

    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        handOver();
    }

    @Override protected void onStop() {
        super.onStop();
        if (!isChangingConfigurations() && !choosing()) finish();  // she doesn't linger
    }
}
