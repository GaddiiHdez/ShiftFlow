package com.shiftflow.app;

import static org.junit.Assert.assertArrayEquals;
import static org.junit.Assert.assertThrows;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.TimeUnit;
import org.json.JSONArray;
import org.junit.Test;

public class UpdateClientTest {
    private static UpdateRelease candidate() throws Exception {
        String tag = "android-v1.2.0";
        return UpdateRelease.find(new JSONArray()
                .put(UpdateReleaseTest.release(tag, UpdateReleaseTest.asset(tag, 3, 3)))
                .toString(), 2);
    }

    private static byte[] encode(String value) {
        return value.getBytes(StandardCharsets.UTF_8);
    }

    private static byte[] copy(String value, long deadline) throws Exception {
        ByteArrayOutputStream buffer = new ByteArrayOutputStream();
        UpdateClient.copyVerified(new ByteArrayInputStream(encode(value)), buffer, candidate(),
                deadline);
        return buffer.toByteArray();
    }

    private static long deadline() {
        return System.nanoTime() + TimeUnit.SECONDS.toNanos(10);
    }

    @Test
    public void acceptsExactLengthAndSha256() throws Exception {
        assertArrayEquals(encode("abc"), copy("abc", deadline()));
    }

    @Test
    public void rejectsCorruptTruncatedAndOversizedDownloads() {
        assertThrows(IOException.class, () -> copy("axc", deadline()));
        assertThrows(IOException.class, () -> copy("ab", deadline()));
        assertThrows(IOException.class, () -> copy("abcd", deadline()));
    }

    @Test
    public void rejectsExpiredDownload() {
        assertThrows(IOException.class, () -> copy("abc", System.nanoTime() - 1));
    }
}
