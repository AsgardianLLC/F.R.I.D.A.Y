package com.asgardian.friday;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.media.AudioManager;
import android.net.Uri;
import android.os.Bundle;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowManager;
import android.webkit.CookieManager;
import android.webkit.PermissionRequest;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.LinearLayout;

import java.util.ArrayList;
import java.util.List;

/** Shows Friday's own page, and lets only that page use the microphone and camera. */
abstract class Face extends Activity {
    private static final int ASK = 1, PICK = 2;
    private static final String[] NEEDS = {
            Manifest.permission.RECORD_AUDIO, Manifest.permission.CAMERA};

    protected WebView web;
    protected LinearLayout box;
    private Uri home;
    private boolean ready;  // her page has loaded and can be handed things
    private ValueCallback<Uri[]> picking;
    private PermissionRequest waiting;

    @SuppressLint("SetJavaScriptEnabled")
    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        home = Uri.parse(getString(R.string.home));
        setVolumeControlStream(AudioManager.STREAM_MUSIC);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        web = new WebView(this);
        web.setBackgroundColor(Color.rgb(8, 14, 20));
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setAllowFileAccess(false);
        s.setUserAgentString(s.getUserAgentString() + " FridayApp/" + versionName());
        web.setWebViewClient(new Pages());
        web.setWebChromeClient(new Asks());
        box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setBackgroundColor(Color.rgb(8, 14, 20));
        box.addView(web, new LinearLayout.LayoutParams(-1, 0, 1));
        setContentView(wrap(box));
        box.setOnApplyWindowInsetsListener((v, in) -> {
            pad(in);
            return WindowInsets.CONSUMED;
        });
        if (allowed()) web.loadUrl(home.toString());
        else requestPermissions(NEEDS, ASK);
    }

    /** True while a photo is being picked or a permission is being asked for. */
    protected boolean choosing() {
        return picking != null || waiting != null || web.getUrl() == null
                || !hers(Uri.parse(web.getUrl()));
    }

    protected abstract View wrap(LinearLayout box);

    protected void pad(WindowInsets in) {
        android.graphics.Insets edge = bars(in);
        box.setPadding(edge.left, edge.top, edge.right, edge.bottom);
    }

    @SuppressWarnings("deprecation")
    protected static android.graphics.Insets bars(WindowInsets in) {
        if (android.os.Build.VERSION.SDK_INT >= 30) {
            return in.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout()
                    | WindowInsets.Type.ime());
        }
        return in.getSystemWindowInsets();
    }

    private String versionName() {
        try {
            return getPackageManager().getPackageInfo(getPackageName(), 0).versionName;
        } catch (PackageManager.NameNotFoundException e) {
            return "0";
        }
    }

    private boolean allowed() {
        return checkSelfPermission(NEEDS[0]) == PackageManager.PERMISSION_GRANTED;
    }

    private boolean hers(Uri address) {
        return address != null && home.getScheme().equals(address.getScheme())
                && String.valueOf(home.getAuthority()).equals(address.getAuthority());
    }

    /** Give her page the picture of the screen, if the side button just took one. */
    protected void handOver() {
        if (!ready) return;  // still loading: onPageFinished will do it
        String picture = Screen.take();
        if (picture != null) web.evaluateJavascript("window.fridayScreen&&fridayScreen('" + picture + "')", null);
        String said = Heard.take();  // after the screen, in case you asked about it
        if (said != null) web.evaluateJavascript("window.fridayHeard&&fridayHeard('" + said + "')", null);
    }

    private class Pages extends WebViewClient {
        @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest r) {
            Uri to = r.getUrl();
            String host = String.valueOf(to.getHost());
            // Her page and Vercel's sign-in stay here. Anything else opens in the browser.
            if (hers(to) || "https".equals(to.getScheme()) && (host.equals("vercel.com")
                    || host.endsWith(".vercel.com") || host.equals("github.com"))) return false;
            try {
                startActivity(new Intent(Intent.ACTION_VIEW, to));
            } catch (ActivityNotFoundException ignored) { }
            return true;
        }

        @Override public void onPageStarted(WebView view, String url, Bitmap icon) {
            ready = false;
        }

        @Override public void onPageFinished(WebView view, String url) {
            CookieManager.getInstance().flush();
            ready = hers(Uri.parse(url));
            handOver();
        }
    }

    private class Asks extends WebChromeClient {
        @Override public void onPermissionRequest(PermissionRequest request) {
            if (!hers(request.getOrigin())) {
                request.deny();
                return;
            }
            List<String> missing = new ArrayList<>();
            for (String what : request.getResources()) {
                String need = what.equals(PermissionRequest.RESOURCE_AUDIO_CAPTURE) ? NEEDS[0]
                        : what.equals(PermissionRequest.RESOURCE_VIDEO_CAPTURE) ? NEEDS[1] : null;
                if (need == null) {
                    request.deny();
                    return;
                }
                if (checkSelfPermission(need) != PackageManager.PERMISSION_GRANTED) missing.add(need);
            }
            if (missing.isEmpty()) {
                request.grant(request.getResources());
            } else {
                waiting = request;
                requestPermissions(missing.toArray(new String[0]), ASK);
            }
        }

        @Override public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> result,
                                                   FileChooserParams params) {
            if (picking != null) picking.onReceiveValue(null);
            picking = result;
            try {
                startActivityForResult(new Intent(Intent.ACTION_GET_CONTENT)
                        .addCategory(Intent.CATEGORY_OPENABLE).setType("image/*"), PICK);
            } catch (ActivityNotFoundException e) {
                picking = null;
                return false;
            }
            return true;
        }
    }

    @Override protected void onActivityResult(int code, int result, Intent data) {
        if (code != PICK || picking == null) return;
        picking.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(result, data));
        picking = null;
    }

    @Override public void onRequestPermissionsResult(int code, String[] names, int[] results) {
        if (waiting != null) {
            boolean all = results.length > 0;
            for (int r : results) all &= r == PackageManager.PERMISSION_GRANTED;
            if (all) waiting.grant(waiting.getResources());
            else waiting.deny();
            waiting = null;
        } else if (web.getUrl() == null) {
            web.loadUrl(home.toString());
        }
    }

    @Override protected void onResume() {
        super.onResume();
        web.onResume();
        Screen.arrived(this::handOver);  // it can come a moment after she opens
        Listen.hold(true);               // her page uses the microphone now
        handOver();
    }

    @Override protected void onPause() {
        Screen.arrived(null);
        Listen.hold(false);
        web.onPause();  // the page sees it's hidden and turns the mic off
        super.onPause();
    }

    @Override protected void onDestroy() {
        box.removeView(web);
        web.destroy();
        super.onDestroy();
    }

    @Override public void onBackPressed() {
        if (web.canGoBack() && !hers(Uri.parse(String.valueOf(web.getUrl())))) web.goBack();
        else super.onBackPressed();
    }
}
