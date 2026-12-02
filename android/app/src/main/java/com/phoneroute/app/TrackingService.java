
package com.phoneroute.app;

import android.Manifest;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.graphics.drawable.Icon;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageManager;
import android.content.pm.ServiceInfo;
import android.location.Location;
import android.location.LocationListener;
import android.location.LocationManager;
import android.os.BatteryManager;
import android.os.Build;
import android.os.IBinder;
import android.os.Looper;
import android.provider.Settings;

import org.json.JSONObject;

import java.time.Instant;
import java.util.List;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

public class TrackingService extends Service implements LocationListener {
    public static final String ACTION_START = "com.phoneroute.app.START_TRACKING";
    public static final String ACTION_STOP = "com.phoneroute.app.STOP_TRACKING";
    private static final String CHANNEL_ID = "phoneroute_location_sharing";
    private static final int NOTIFICATION_ID = 7412;
    private final ScheduledExecutorService networkExecutor = Executors.newSingleThreadScheduledExecutor();
    private boolean retryScheduled = false;
    private LocationManager locationManager;
    private LocationQueue queue;
    private String serverUrl = "";
    private String deviceToken = "";
    private boolean stopping = false;

    @Override public void onCreate() {
        super.onCreate();
        locationManager = (LocationManager) getSystemService(LOCATION_SERVICE);
        queue = new LocationQueue(getApplicationContext());
        createNotificationChannel();
    }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        String action = intent == null ? ACTION_START : intent.getAction();
        if (ACTION_STOP.equals(action)) {
            stopSharing(true);
            return START_NOT_STICKY;
        }
        if (intent != null) {
            String suppliedUrl = intent.getStringExtra("server_url");
            String suppliedToken = intent.getStringExtra("device_token");
            if (suppliedUrl != null) serverUrl = suppliedUrl;
            if (suppliedToken != null) deviceToken = suppliedToken;
        }
        if (serverUrl.isEmpty() || deviceToken.isEmpty()) {
            android.content.SharedPreferences saved = getSharedPreferences("phoneroute_settings", MODE_PRIVATE);
            if (serverUrl.isEmpty()) serverUrl = saved.getString("server_url", "");
            if (deviceToken.isEmpty()) deviceToken = saved.getString("device_token", "");
        }
        if (serverUrl.isEmpty() || deviceToken.isEmpty()) {
            stopSelf(); return START_NOT_STICKY;
        }
        Notification notification = buildNotification("Location sharing is active · tap Stop to end");
        if (Build.VERSION.SDK_INT >= 29) {
            startForeground(NOTIFICATION_ID, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION);
        } else {
            startForeground(NOTIFICATION_ID, notification);
        }
        startLocationUpdates();
        if (!retryScheduled) {
            retryScheduled = true;
            networkExecutor.scheduleWithFixedDelay(() -> { if (!stopping) flushQueueNow(); }, 20, 20, TimeUnit.SECONDS);
        }
        return START_STICKY;
    }

    private void startLocationUpdates() {
        if (checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) != PackageManager.PERMISSION_GRANTED
                && checkSelfPermission(Manifest.permission.ACCESS_COARSE_LOCATION) != PackageManager.PERMISSION_GRANTED) {
            updateNotification("Location permission unavailable · open PhoneRoute to resume");
            stopSharing(false); return;
        }
        try {
            boolean requested = false;
            if (locationManager.isProviderEnabled(LocationManager.GPS_PROVIDER)) {
                // Request the fastest practical GPS cadence. Android/device hardware may still throttle fixes.
                locationManager.requestLocationUpdates(LocationManager.GPS_PROVIDER, 1000L, 0f, this, Looper.getMainLooper());
                requested = true;
            }
            if (locationManager.isProviderEnabled(LocationManager.NETWORK_PROVIDER)) {
                locationManager.requestLocationUpdates(LocationManager.NETWORK_PROVIDER, 10000L, 20f, this, Looper.getMainLooper());
                requested = true;
            }
            if (!requested) updateNotification("Location services are off · enable GPS to share your position");
            else updateNotification("Location sharing is active · this notification stays visible");
            try {
                Location last = locationManager.getLastKnownLocation(LocationManager.GPS_PROVIDER);
                if (last != null && System.currentTimeMillis() - last.getTime() <= 30_000L
                        && (!last.hasAccuracy() || last.getAccuracy() <= 200f)) onLocationChanged(last);
            } catch (SecurityException ignored) { }
        } catch (SecurityException e) {
            updateNotification("Location permission unavailable · open PhoneRoute to resume");
        } catch (Exception e) {
            updateNotification("Waiting for a GPS fix · keep location services enabled");
        }
    }

    @Override public void onLocationChanged(Location location) {
        if (stopping || location == null) return;
        try {
            JSONObject point = new JSONObject();
            point.put("latitude", location.getLatitude());
            point.put("longitude", location.getLongitude());
            point.put("accuracy", location.hasAccuracy() ? location.getAccuracy() : JSONObject.NULL);
            point.put("speed", location.hasSpeed() ? location.getSpeed() : JSONObject.NULL);
            point.put("bearing", location.hasBearing() ? location.getBearing() : JSONObject.NULL);
            int battery = batteryPercent();
            point.put("battery", battery >= 0 ? battery : JSONObject.NULL);
            point.put("recorded_at", Instant.ofEpochMilli(location.getTime()).toString());
            queue.add(point);
            updateNotification("Sharing location · pending points " + queue.size());
            flushQueue();
        } catch (Exception ignored) { }
    }

    private int batteryPercent() {
        try {
            Intent battery = registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
            if (battery == null) return -1;
            int level = battery.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
            int scale = battery.getIntExtra(BatteryManager.EXTRA_SCALE, -1);
            if (level < 0 || scale <= 0) return -1;
            return Math.max(0, Math.min(100, Math.round(level * 100f / scale)));
        } catch (Exception e) { return -1; }
    }

    private void flushQueue() { networkExecutor.execute(this::flushQueueNow); }

    private void flushQueueNow() {
        List<LocationQueue.Item> items = queue.peek(80);
        for (LocationQueue.Item item : items) {
            if (stopping) return;
            try {
                int status = ApiClient.upload(serverUrl, deviceToken, item.payload);
                if (status >= 200 && status < 300) {
                    queue.remove(item.id);
                } else if (status == 409 || status == 401) {
                    stopSharing(false); return;
                } else {
                    return;
                }
            } catch (Exception e) {
                // Keep the point locally and retry on a later timer or GPS update.
                return;
            }
        }
        updateNotification("Sharing location · " + queue.size() + " queued points");
    }

    private void stopSharing(boolean notifyServer) {
        if (stopping) return;
        stopping = true;
        try { locationManager.removeUpdates(this); } catch (Exception ignored) { }
        if (notifyServer && !serverUrl.isEmpty() && !deviceToken.isEmpty()) {
            networkExecutor.execute(() -> {
                try { ApiClient.stop(serverUrl, deviceToken); } catch (Exception ignored) { }
                stopForeground(STOP_FOREGROUND_REMOVE);
                stopSelf();
            });
        } else {
            stopForeground(STOP_FOREGROUND_REMOVE);
            stopSelf();
        }
    }

    private void createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationChannel channel = new NotificationChannel(CHANNEL_ID, "Live location sharing", NotificationManager.IMPORTANCE_LOW);
            channel.setDescription("Visible status while this phone shares its delivery location");
            channel.setShowBadge(false);
            NotificationManager manager = getSystemService(NotificationManager.class);
            if (manager != null) manager.createNotificationChannel(channel);
        }
    }

    private Notification buildNotification(String text) {
        Intent open = new Intent(this, MainActivity.class);
        PendingIntent openPending = PendingIntent.getActivity(this, 7413, open, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Intent stop = new Intent(this, TrackingService.class); stop.setAction(ACTION_STOP);
        PendingIntent stopPending = PendingIntent.getService(this, 7414, stop, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Notification.Builder builder = Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(this, CHANNEL_ID) : new Notification.Builder(this);
        builder.setSmallIcon(android.R.drawable.ic_menu_mylocation)
                .setContentTitle("PhoneRoute · location sharing")
                .setContentText(text)
                .setContentIntent(openPending)
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .setCategory(Notification.CATEGORY_SERVICE)
                .addAction(new Notification.Action.Builder(Icon.createWithResource(this, android.R.drawable.ic_menu_close_clear_cancel), "Stop sharing", stopPending).build());
        return builder.build();
    }

    private void updateNotification(String text) {
        NotificationManager manager = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        if (manager != null && !stopping) manager.notify(NOTIFICATION_ID, buildNotification(text));
    }

    @Override public void onProviderEnabled(String provider) { updateNotification("Location provider ready · sharing active"); }
    @Override public void onProviderDisabled(String provider) { updateNotification("GPS provider disabled · live position may be unavailable"); }
    @Deprecated @Override public void onStatusChanged(String provider, int status, android.os.Bundle extras) { }
    @Override public IBinder onBind(Intent intent) { return null; }

    @Override public void onDestroy() {
        try { locationManager.removeUpdates(this); } catch (Exception ignored) { }
        networkExecutor.shutdown();
        queue.close();
        super.onDestroy();
    }
}

[executed on device: rnjy (11490d8c-d3dc-4cf6-8ae3-fd4afeecbc03)]