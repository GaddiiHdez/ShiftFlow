package com.shiftflow.app;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.concurrent.TimeUnit;
import javax.net.ssl.HttpsURLConnection;
import org.json.JSONException;

final class UpdateClient {
    private static final URI FEED = URI.create("https://api.github.com/repos/"
            + UpdateRelease.REPOSITORY + "/releases?per_page=10");
    private static final int MAX_METADATA_BYTES = 1024 * 1024;
    private static final int CONNECT_TIMEOUT_MS = 10_000;
    private static final int READ_TIMEOUT_MS = 15_000;
    private static final int MAX_REDIRECTS = 3;

    private UpdateClient() {}

    static UpdateRelease check(long installedCode) throws IOException, JSONException {
        HttpsURLConnection connection = open(FEED, "application/vnd.github+json");
        try {
            connection.setRequestProperty("X-GitHub-Api-Version", "2022-11-28");
            requireSuccess(connection);
            long deadline = deadlineAfter(30);
            try (InputStream stream = connection.getInputStream();
                    ByteArrayOutputStream data = new ByteArrayOutputStream()) {
                byte[] buffer = new byte[8192];
                int read;
                while ((read = stream.read(buffer)) != -1) {
                    ensureActive(deadline);
                    if (data.size() + read > MAX_METADATA_BYTES) {
                        throw new IOException("Release response exceeds size limit");
                    }
                    data.write(buffer, 0, read);
                }
                return UpdateRelease.find(
                        new String(data.toByteArray(), StandardCharsets.UTF_8), installedCode);
            }
        } finally {
            connection.disconnect();
        }
    }

    static void download(UpdateRelease release, File target) throws IOException {
        URI uri = release.uri;
        long deadline = deadlineAfter(300);
        for (int i = 0; i <= MAX_REDIRECTS; i++) {
            ensureActive(deadline);
            HttpsURLConnection connection = open(uri, "application/octet-stream");
            try {
                int code = connection.getResponseCode();
                if (code == 301 || code == 302 || code == 303 || code == 307 || code == 308) {
                    String location = connection.getHeaderField("Location");
                    if (location == null) throw new IOException("Missing asset redirect");
                    try {
                        uri = uri.resolve(location);
                    } catch (IllegalArgumentException e) {
                        throw new IOException("Malformed asset redirect", e);
                    }
                    if (!UpdateRelease.isTrustedRedirect(uri)) {
                        throw new IOException("Unexpected asset redirect");
                    }
                    continue;
                }
                requireSuccess(connection);
                try (InputStream stream = connection.getInputStream();
                        FileOutputStream output = new FileOutputStream(target)) {
                    copyVerified(stream, output, release, deadline);
                }
                return;
            } finally {
                connection.disconnect();
            }
        }
        throw new IOException("Too many asset redirects");
    }

    // The caller only exposes the file to Android after this check and package verification.
    static void copyVerified(InputStream stream, java.io.OutputStream output,
            UpdateRelease release, long deadline) throws IOException {
        MessageDigest digest;
        try {
            digest = MessageDigest.getInstance("SHA-256");
        } catch (NoSuchAlgorithmException e) {
            throw new IOException("SHA-256 not available", e);
        }
        byte[] buffer = new byte[32 * 1024];
        long bytes = 0;
        int read;
        while ((read = stream.read(buffer)) != -1) {
            ensureActive(deadline);
            bytes += read;
            if (bytes > release.bytes) throw new IOException("Asset exceeds declared size");
            digest.update(buffer, 0, read);
            output.write(buffer, 0, read);
        }
        ensureActive(deadline);
        if (bytes != release.bytes || !release.sha256.equals(toHex(digest.digest()))) {
            throw new IOException("Asset size or SHA-256 does not match");
        }
    }

    private static HttpsURLConnection open(URI uri, String accept) throws IOException {
        HttpsURLConnection connection = (HttpsURLConnection) uri.toURL().openConnection();
        connection.setInstanceFollowRedirects(false);
        connection.setUseCaches(false);
        connection.setConnectTimeout(CONNECT_TIMEOUT_MS);
        connection.setReadTimeout(READ_TIMEOUT_MS);
        connection.setRequestProperty("Accept", accept);
        connection.setRequestProperty("User-Agent", "ShiftFlow-Android");
        return connection;
    }

    private static void requireSuccess(HttpsURLConnection connection) throws IOException {
        if (connection.getResponseCode() != 200) throw new IOException("Unexpected HTTP status");
    }

    private static long deadlineAfter(int seconds) {
        return System.nanoTime() + TimeUnit.SECONDS.toNanos(seconds);
    }

    private static void ensureActive(long deadline) throws IOException {
        if (Thread.currentThread().isInterrupted() || System.nanoTime() - deadline >= 0) {
            throw new IOException("Update request interrupted or timed out");
        }
    }

    private static String toHex(byte[] data) {
        StringBuilder output = new StringBuilder(data.length * 2);
        for (byte value : data) {
            output.append(Character.forDigit((value >>> 4) & 15, 16));
            output.append(Character.forDigit(value & 15, 16));
        }
        return output.toString();
    }
}
