
package com.phoneroute.app;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Typeface;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.util.Base64;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONObject;

import java.security.SecureRandom;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public class MainActivity extends Activity {
    private static final int PERMISSION_REQUEST = 401;
    private static final String PREFS = "phoneroute_settings";
    // Supplied at build time with -PphonerouteServerUrl=https://your-hostname.
    private static final String SERVER_URL = BuildConfig.SERVER_URL;

    private final ExecutorService executor = Executors.newSingleThreadExecutor();
    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private EditText deviceNameInput;
    private TextView statusText, tokenHint;
    private Button startButton, stopButton;
    private CheckBox consentCheck;
    private SharedPreferences prefs;

    @Override protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        buildInterface();
        beginAutomaticEnrollment();
    }

    private void buildInterface() {
        getWindow().setStatusBarColor(Color.rgb(8,12,20));
        getWindow().setNavigationBarColor(Color.rgb(8,12,20));
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(Color.rgb(8,12,20));
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            scroll.setOnApplyWindowInsetsListener((view, insets) -> {
                android.graphics.Insets bars = insets.getInsets(WindowInsets.Type.systemBars());
                view.setPadding(0, bars.top, 0, bars.bottom);
                return insets;
            });
        }

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(24), dp(34), dp(24), dp(28));
        scroll.addView(root);

        LinearLayout brand = new LinearLayout(this);
        brand.setGravity(Gravity.CENTER_VERTICAL);
        TextView mark = text("⌖", 25, Color.rgb(73,224,194), true);
        mark.setGravity(Gravity.CENTER);
        mark.setBackgroundColor(Color.rgb(17,40,46));
        LinearLayout.LayoutParams markLp = new LinearLayout.LayoutParams(dp(44), dp(44));
        markLp.rightMargin = dp(12);
        brand.addView(mark, markLp);
        LinearLayout brandCopy = new LinearLayout(this);
        brandCopy.setOrientation(LinearLayout.VERTICAL);
        brandCopy.addView(text("PHONE ROUTE",15,Color.WHITE,true));
        brandCopy.addView(text("LIVE LOCATION · DEVICE APP",9,Color.rgb(117,139,160),false));
        brand.addView(brandCopy);
        root.addView(brand);

        TextView headline = text("Your phone.\nConnected securely.",28,Color.WHITE,true);
        headline.setPadding(0,dp(40),0,dp(10));
        root.addView(headline);
        TextView intro = text("PhoneRoute automatically registers this device with your private dashboard. The delivery owner must approve the connection, and location sharing starts only when you choose to start it.",14,Color.rgb(137,155,176),false);
        intro.setLineSpacing(dp(3),1f);
        root.addView(intro);

        root.addView(label("DEVICE NAME"));
        deviceNameInput = input("Android delivery phone");
        String defaultName = Build.MODEL == null || Build.MODEL.trim().isEmpty() ? "Android delivery phone" : Build.MODEL.trim();
        deviceNameInput.setText(prefs.getString("device_name", defaultName));
        root.addView(deviceNameInput);

        TextView consent = text("LOCATION SHARING IS OFF UNTIL YOU START IT.\nThe dashboard owner can see the location only after you approve the connection, grant Android location permission, and tap Start. An ongoing Android notification remains visible while sharing is active. You can stop at any time.",11,Color.rgb(149,168,188),false);
        consent.setLineSpacing(dp(3),1f);
        consent.setPadding(dp(12),dp(13),dp(12),dp(13));
        consent.setBackgroundColor(Color.rgb(15,29,42));
        LinearLayout.LayoutParams consentLp = new LinearLayout.LayoutParams(-1,-2);
        consentLp.topMargin = dp(19);
        root.addView(consent, consentLp);

        consentCheck = new CheckBox(this);
        consentCheck.setText("I understand and agree to share this phone's location for the selected delivery.");
        consentCheck.setTextSize(11);
        consentCheck.setTextColor(Color.rgb(191,207,220));
        consentCheck.setButtonTintList(android.content.res.ColorStateList.valueOf(Color.rgb(73,224,194)));
        LinearLayout.LayoutParams checkLp = new LinearLayout.LayoutParams(-1,-2);
        checkLp.topMargin = dp(8);
        root.addView(consentCheck, checkLp);

        startButton = button("START LOCATION SHARING", true);
        LinearLayout.LayoutParams btnLp = new LinearLayout.LayoutParams(-1,dp(50));
        btnLp.topMargin = dp(22);
        root.addView(startButton,btnLp);
        startButton.setEnabled(false);
        startButton.setOnClickListener(v -> beginPermissionsAndStart());

        stopButton = button("STOP LOCATION SHARING", false);
        LinearLayout.LayoutParams stopLp = new LinearLayout.LayoutParams(-1,dp(48));
        stopLp.topMargin = dp(10);
        root.addView(stopButton,stopLp);
        stopButton.setOnClickListener(v -> stopTracking());

        statusText = text("●  CONNECTING TO PHONEROUTE",11,Color.rgb(245,189,103),true);
        statusText.setPadding(0,dp(20),0,dp(5));
        root.addView(statusText);
        tokenHint = text("Registering this installation with your dashboard. No location is being collected.",10,Color.rgb(105,126,148),false);
        root.addView(tokenHint);

        TextView footer = text("PHONEROUTE  /  TRANSPARENT LOCATION SHARING",9,Color.rgb(75,94,116),false);
        footer.setGravity(Gravity.CENTER);
        footer.setPadding(0,dp(30),0,0);
        root.addView(footer);
        setContentView(scroll);
    }

    private TextView label(String value) {
        TextView v = text(value,10,Color.rgb(157,177,197),true);
        v.setLetterSpacing(.08f);
        v.setPadding(0,dp(20),0,dp(8));
        return v;
    }

    private EditText input(String hint) {
        EditText e = new EditText(this);
        e.setSingleLine(true);
        e.setTextSize(14);
        e.setTextColor(Color.WHITE);
        e.setHintTextColor(Color.rgb(90,109,130));
        e.setHint(hint);
        e.setPadding(dp(13),0,dp(13),0);
        e.setBackgroundTintList(android.content.res.ColorStateList.valueOf(Color.rgb(73,224,194)));
        e.setBackgroundColor(Color.rgb(16,27,41));
        return e;
    }

    private TextView text(String value,int size,int color,boolean bold) {
        TextView t = new TextView(this);
        t.setText(value);
        t.setTextSize(size);
        t.setTextColor(color);
        t.setTypeface(Typeface.create("sans-serif",bold?Typeface.BOLD:Typeface.NORMAL));
        return t;
    }

    private Button button(String value,boolean primary) {
        Button b = new Button(this);
        b.setText(value);
        b.setTextSize(12);
        b.setAllCaps(false);
        b.setTypeface(Typeface.create("sans-serif",Typeface.BOLD));
        if (primary) {
            b.setTextColor(Color.rgb(5,30,26));
            b.setBackgroundTintList(android.content.res.ColorStateList.valueOf(Color.rgb(65,218,190)));
        } else {
            b.setTextColor(Color.rgb(235,144,157));
            b.setBackgroundTintList(android.content.res.ColorStateList.valueOf(Color.rgb(39,25,37)));
        }
        return b;
    }

    private int dp(float value) {
        return (int)(value*getResources().getDisplayMetrics().density+.5f);
    }

    private String ensureInstallationSecret() {
        String secret = prefs.getString("installation_secret", "");
        if (secret.length() >= 32) return secret;
        byte[] bytes = new byte[32];
        new SecureRandom().nextBytes(bytes);
        secret = Base64.encodeToString(bytes, Base64.URL_SAFE | Base64.NO_WRAP | Base64.NO_PADDING);
        prefs.edit().putString("installation_secret", secret).apply();
        return secret;
    }

    private void beginAutomaticEnrollment() {
        String savedToken = prefs.getString("device_token", "");
        if (!savedToken.isEmpty()) {
            setApprovedState(prefs.getString("session_id", ""));
            return;
        }
        final String installationSecret = ensureInstallationSecret();
        final String deviceName = deviceNameInput.getText().toString().trim().isEmpty()
                ? "Android delivery phone" : deviceNameInput.getText().toString().trim();
        prefs.edit().putString("device_name", deviceName).apply();

        executor.execute(() -> {
            boolean registered = false;
            while (!Thread.currentThread().isInterrupted() && !isFinishing()) {
                try {
                    if (!registered) {
                        ApiClient.enroll(SERVER_URL, installationSecret, deviceName);
                        registered = true;
                    }
                    JSONObject result = ApiClient.enrollmentStatus(SERVER_URL, installationSecret);
                    String status = result.optString("status", "pending");
                    if ("approved".equals(status)) {
                        String token = result.getString("device_token");
                        String sessionId = result.getString("session_id");
                        prefs.edit().putString("device_token", token)
                                .putString("session_id", sessionId)
                                .putString("server_url", SERVER_URL)
                                .putString("device_name", deviceName)
                                .apply();
                        runOnUiThread(() -> setApprovedState(sessionId));
                        return;
                    }
                    if ("revoked".equals(status)) {
                        runOnUiThread(() -> {
                            statusText.setText("●  CONNECTION REVOKED");
                            statusText.setTextColor(Color.rgb(251,113,133));
                            tokenHint.setText("Ask the dashboard owner to review this installation.");
                        });
                        return;
                    }
                    runOnUiThread(() -> {
                        statusText.setText("●  WAITING FOR DASHBOARD APPROVAL");
                        statusText.setTextColor(Color.rgb(245,189,103));
                        tokenHint.setText("This phone is registered. Open PhoneRoute on the website and assign it to a delivery.");
                    });
                } catch (Exception e) {
                    registered = false;
                    runOnUiThread(() -> {
                        statusText.setText("●  SERVER CONNECTION RETRYING");
                        statusText.setTextColor(Color.rgb(245,189,103));
                        tokenHint.setText("Check this phone's internet connection. Registration will retry automatically.");
                    });
                }
                try { Thread.sleep(6000L); }
                catch (InterruptedException e) { Thread.currentThread().interrupt(); }
            }
        });
    }

    private void setApprovedState(String sessionId) {
        statusText.setText("●  DEVICE APPROVED · READY");
        statusText.setTextColor(Color.rgb(84,221,181));
        tokenHint.setText(sessionId == null || sessionId.isEmpty()
                ? "The dashboard approved this phone. Location is still off until you start sharing."
                : "Assigned to delivery " + sessionId + ". Location is still off until you start sharing.");
        startButton.setText("START LOCATION SHARING");
        startButton.setEnabled(true);
    }

    private void beginPermissionsAndStart() {
        if (!consentCheck.isChecked()) {
            showError("Review the location-sharing notice and check the consent box before starting.");
            return;
        }
        if (prefs.getString("device_token", "").isEmpty()) {
            showError("This phone is waiting for approval in the PhoneRoute dashboard.");
            return;
        }
        if (!hasRequiredPermissions()) {
            if (Build.VERSION.SDK_INT >= 33) {
                requestPermissions(new String[]{Manifest.permission.ACCESS_FINE_LOCATION,
                        Manifest.permission.ACCESS_COARSE_LOCATION, Manifest.permission.POST_NOTIFICATIONS}, PERMISSION_REQUEST);
            } else {
                requestPermissions(new String[]{Manifest.permission.ACCESS_FINE_LOCATION,
                        Manifest.permission.ACCESS_COARSE_LOCATION}, PERMISSION_REQUEST);
            }
            return;
        }
        startLocationSharing();
    }

    private boolean hasRequiredPermissions() {
        boolean location = checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED
                || checkSelfPermission(Manifest.permission.ACCESS_COARSE_LOCATION) == PackageManager.PERMISSION_GRANTED;
        boolean notifications = Build.VERSION.SDK_INT < 33
                || checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED;
        return location && notifications;
    }

    @Override public void onRequestPermissionsResult(int requestCode,String[] permissions,int[] grantResults) {
        super.onRequestPermissionsResult(requestCode,permissions,grantResults);
        if (requestCode == PERMISSION_REQUEST) {
            if (hasRequiredPermissions()) startLocationSharing();
            else showError("Location and notification permissions are required for visible and reliable location sharing.");
        }
    }

    private void startLocationSharing() {
        String token = prefs.getString("device_token", "");
        if (token.isEmpty()) {
            showError("The dashboard has not approved this phone yet.");
            return;
        }
        Intent service = new Intent(this, TrackingService.class);
        service.setAction(TrackingService.ACTION_START);
        service.putExtra("server_url", SERVER_URL);
        service.putExtra("device_token", token);
        if (Build.VERSION.SDK_INT >= 26) startForegroundService(service);
        else startService(service);
        statusText.setText("●  LOCATION SHARING STARTED · NOTIFICATION ACTIVE");
        statusText.setTextColor(Color.rgb(84,221,181));
        startButton.setText("SHARING LOCATION");
    }

    private void stopTracking() {
        Intent service = new Intent(this, TrackingService.class);
        service.setAction(TrackingService.ACTION_STOP);
        startService(service);
        statusText.setText("●  STOP REQUESTED · LOCATION SHARING ENDING");
        statusText.setTextColor(Color.rgb(245,189,103));
        startButton.setText("START LOCATION SHARING");
    }

    private void showError(String message) {
        new AlertDialog.Builder(this).setTitle("PhoneRoute").setMessage(message).setPositiveButton("OK",null).show();
    }

    @Override protected void onDestroy() {
        super.onDestroy();
        executor.shutdownNow();
        mainHandler.removeCallbacksAndMessages(null);
    }
}

[executed on device: rnjy (11490d8c-d3dc-4cf6-8ae3-fd4afeecbc03)]