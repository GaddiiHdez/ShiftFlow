package com.shiftflow.app;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import java.net.URI;
import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;

public class UpdateReleaseTest {
    static final String DIGEST = "sha256:"
            + "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad";

    static JSONObject asset(String tag, int code, long bytes) throws Exception {
        String filename = "shiftflow-android-" + code + ".apk";
        return new JSONObject().put("name", filename).put("size", bytes).put("digest", DIGEST)
                .put("state", "uploaded")
                .put("browser_download_url", "https://github.com/GaddiiHdez/ShiftFlow/releases/download/"
                        + tag + "/" + filename);
    }

    static JSONObject release(String tag, JSONObject... assets) throws Exception {
        JSONArray array = new JSONArray();
        for (JSONObject asset : assets) array.put(asset);
        return new JSONObject().put("tag_name", tag).put("draft", false)
                .put("prerelease", false).put("assets", array);
    }

    @Test
    public void findsHighestNewerCodeFromStableAndroidReleases() throws Exception {
        String t = "android-v1.2.0";
        JSONArray feed = new JSONArray()
                .put(release(t, asset(t, 3, 3)))
                .put(release("backend-v5.0.0", asset("backend-v5.0.0", 100, 3)))
                .put(release(t, asset(t, 105, 3)).put("prerelease", true))
                .put(release(t, asset(t, 106, 3)).put("draft", true))
                .put(release("android-v1.3.0", asset("android-v1.3.0", 5, 3)))
                .put(release(t, asset(t, 2, 3)));
        UpdateRelease chosen = UpdateRelease.find(feed.toString(), 2);
        assertNotNull(chosen);
        assertEquals(5, chosen.code);
        assertEquals("1.3.0", chosen.name);
        assertNull(UpdateRelease.find(feed.toString(), 5));
        assertNull(UpdateRelease.find("[]", 1));
    }

    @Test
    public void ignoresInvalidOrUnexpectedAssets() throws Exception {
        String t = "android-v1.2.0";
        JSONObject stable = release(t,
                asset(t, 3, 3).put("digest", JSONObject.NULL),
                asset(t, 4, 3).put("browser_download_url",
                        "https://github.com/Other/ShiftFlow/releases/download/" + t
                                + "/shiftflow-android-4.apk"),
                asset(t, 5, 3).put("browser_download_url",
                        "http://github.com/GaddiiHdez/ShiftFlow/releases/download/" + t
                                + "/shiftflow-android-5.apk"),
                asset(t, 6, UpdateRelease.MAX_APK_BYTES + 1),
                asset(t, 7, 3).put("state", "new"),
                asset(t, 8, 0));
        assertNull(UpdateRelease.find(new JSONArray().put(stable).toString(), 2));
    }

    @Test
    public void permitsOnlyExpectedHttpsRedirectHosts() {
        assertTrue(UpdateRelease.isTrustedRedirect(
                URI.create("https://release-assets.githubusercontent.com/object?key=x%2Fy")));
        assertTrue(UpdateRelease.isTrustedRedirect(
                URI.create("https://objects.githubusercontent.com/file")));
        assertFalse(UpdateRelease.isTrustedRedirect(
                URI.create("http://release-assets.githubusercontent.com/file")));
        assertFalse(UpdateRelease.isTrustedRedirect(
                URI.create("https://release-assets.githubusercontent.com.evil.example/file")));
        assertFalse(UpdateRelease.isTrustedRedirect(
                URI.create("https://x@release-assets.githubusercontent.com/file")));
        assertFalse(UpdateRelease.isTrustedRedirect(
                URI.create("https://release-assets.githubusercontent.com:444/file")));
        assertFalse(UpdateRelease.isTrustedRedirect(URI.create("/file")));
    }
}
