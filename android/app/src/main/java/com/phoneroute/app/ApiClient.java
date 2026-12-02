
package com.phoneroute.app;

import org.json.JSONObject;
import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;

final class ApiClient {
    private ApiClient() {}

    private static final class ApiResponse {
        final int status;
        final JSONObject body;
        ApiResponse(int status, JSONObject body) { this.status = status; this.body = body; }
    }

    static JSONObject enroll(String baseUrl, String installationSecret, String deviceName) throws Exception {
        JSONObject body = new JSONObject();
        body.put("installation_secret", installationSecret);
        body.put("device_name", deviceName);
        return checked(perform(baseUrl, "/api/device/enroll", null, body));
    }

    static JSONObject enrollmentStatus(String baseUrl, String installationSecret) throws Exception {
        JSONObject body = new JSONObject();
        body.put("installation_secret", installationSecret);
        return checked(perform(baseUrl, "/api/device/enroll/status", null, body));
    }

    static int upload(String baseUrl, String deviceToken, JSONObject body) throws Exception {
        return perform(baseUrl, "/api/ingest", deviceToken, body).status;
    }

    static int stop(String baseUrl, String deviceToken) throws Exception {
        return perform(baseUrl, "/api/device/stop", deviceToken, new JSONObject()).status;
    }

    private static JSONObject checked(ApiResponse response) {
        if (response.status < 200 || response.status >= 300) {
            String detail = response.body.optString("detail", "PhoneRoute rejected the request (HTTP " + response.status + ")");
            throw new IllegalStateException(detail);
        }
        return response.body;
    }

    private static ApiResponse perform(String baseUrl, String path, String token, JSONObject body) throws Exception {
        String cleanBase = baseUrl.trim().replaceAll("/+$", "");
        if (!cleanBase.startsWith("https://")) throw new IllegalArgumentException("PhoneRoute requires a secure HTTPS connection.");
        HttpURLConnection connection = (HttpURLConnection) new URL(cleanBase + path).openConnection();
        connection.setRequestMethod("POST");
        connection.setConnectTimeout(10000);
        connection.setReadTimeout(12000);
        connection.setDoOutput(true);
        connection.setRequestProperty("Content-Type", "application/json; charset=utf-8");
        connection.setRequestProperty("Accept", "application/json");
        if (token != null && !token.isEmpty()) connection.setRequestProperty("Authorization", "Bearer " + token);
        byte[] bytes = body.toString().getBytes(StandardCharsets.UTF_8);
        connection.setFixedLengthStreamingMode(bytes.length);
        try (OutputStream out = connection.getOutputStream()) { out.write(bytes); }
        int status = connection.getResponseCode();
        InputStream stream = status >= 400 ? connection.getErrorStream() : connection.getInputStream();
        StringBuilder responseText = new StringBuilder();
        if (stream != null) {
            try (BufferedReader reader = new BufferedReader(new InputStreamReader(stream, StandardCharsets.UTF_8))) {
                String line;
                while ((line = reader.readLine()) != null) responseText.append(line);
            }
        }
        JSONObject parsed;
        try { parsed = new JSONObject(responseText.toString()); }
        catch (Exception ignored) { parsed = new JSONObject(); }
        connection.disconnect();
        return new ApiResponse(status, parsed);
    }
}

[executed on device: rnjy (11490d8c-d3dc-4cf6-8ae3-fd4afeecbc03)]