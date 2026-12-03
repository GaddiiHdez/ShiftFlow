package com.shiftflow.app;

import java.net.URI;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

final class UpdateRelease {
    static final String REPOSITORY = "GaddiiHdez/ShiftFlow";
    static final long MAX_APK_BYTES = 100L * 1024 * 1024;
    private static final Pattern TAG = Pattern.compile("android-v([0-9]+\\.[0-9]+\\.[0-9]+)");
    private static final Pattern APK = Pattern.compile("shiftflow-android-([1-9][0-9]{0,9})\\.apk");
    private static final Pattern DIGEST = Pattern.compile("sha256:([0-9a-f]{64})");

    final long code;
    final String name;
    final URI uri;
    final long bytes;
    final String sha256;

    private UpdateRelease(long code, String name, URI uri, long bytes, String sha256) {
        this.code = code;
        this.name = name;
        this.uri = uri;
        this.bytes = bytes;
        this.sha256 = sha256;
    }

    static UpdateRelease find(String json, long installed) throws JSONException {
        JSONArray releases = new JSONArray(json);
        UpdateRelease latest = null;
        for (int i = 0; i < releases.length(); i++) {
            JSONObject release = releases.optJSONObject(i);
            if (release == null || release.optBoolean("draft", true)
                    || release.optBoolean("prerelease", true)) continue;
            String tag = release.optString("tag_name");
            Matcher version = TAG.matcher(tag);
            JSONArray assets = release.optJSONArray("assets");
            if (!version.matches() || assets == null) continue;
            for (int j = 0; j < assets.length(); j++) {
                JSONObject asset = assets.optJSONObject(j);
                if (asset == null || !"uploaded".equals(asset.optString("state"))) continue;
                String filename = asset.optString("name");
                Matcher apk = APK.matcher(filename);
                Matcher digest = DIGEST.matcher(asset.optString("digest"));
                if (!apk.matches() || !digest.matches()) continue;
                long code = Long.parseLong(apk.group(1));
                long bytes = asset.optLong("size", 0);
                if (code <= installed || code > 2_100_000_000L
                        || (latest != null && code <= latest.code)
                        || bytes <= 0 || bytes > MAX_APK_BYTES) continue;
                String expected = "https://github.com/" + REPOSITORY
                        + "/releases/download/" + tag + "/" + filename;
                if (!expected.equals(asset.optString("browser_download_url"))) continue;
                latest = new UpdateRelease(code, version.group(1), URI.create(expected),
                        bytes, digest.group(1));
            }
        }
        return latest;
    }

    static boolean isTrustedRedirect(URI uri) {
        String host = uri.getHost();
        return "https".equalsIgnoreCase(uri.getScheme()) && host != null
                && ("release-assets.githubusercontent.com".equals(host)
                        || "objects.githubusercontent.com".equals(host))
                && uri.getUserInfo() == null && (uri.getPort() == -1 || uri.getPort() == 443)
                && uri.getFragment() == null;
    }
}
