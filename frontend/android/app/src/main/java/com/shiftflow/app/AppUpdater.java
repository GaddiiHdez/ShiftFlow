package com.shiftflow.app;

import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import android.util.Log;
import android.widget.Toast;
import androidx.appcompat.app.AlertDialog;
import androidx.core.content.FileProvider;
import java.io.File;
import java.io.IOException;
import java.util.Arrays;
import java.util.HashSet;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import org.json.JSONException;

final class AppUpdater {
    private static final String TAG = "ShiftFlowUpdater";
    private static final String CACHE = "shiftflow-updates";
    private static final String NEXT_CHECK = "next_check";
    private static final long CHECK_INTERVAL = TimeUnit.HOURS.toMillis(6);
    private static final long RETRY_INTERVAL = TimeUnit.MINUTES.toMillis(15);
    private static final long CACHE_MAX_AGE = TimeUnit.DAYS.toMillis(2);

    private final MainActivity activity;
    private final SharedPreferences preferences;
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    // These lifecycle/UI fields are only used on Android's main thread.
    private boolean foreground;
    private boolean busy;
    private boolean closed;
    private boolean waitingForPermission;
    private AlertDialog dialog;
    private UpdateRelease offered;
    private File ready;

    AppUpdater(MainActivity activity) {
        this.activity = activity;
        preferences = activity.getSharedPreferences("shiftflow_updater", MainActivity.MODE_PRIVATE);
    }

    void resume() {
        foreground = true;
        if (waitingForPermission) {
            waitingForPermission = false;
            if (canInstall()) {
                installReady();
            } else {
                ready = null;
                toast(R.string.update_permission_denied);
            }
            return;
        }
        if (ready != null) {
            installReady();
        } else if (offered != null) {
            offer();
        } else {
            checkIfDue();
        }
    }

    void pause() {
        foreground = false;
    }

    void close() {
        closed = true;
        worker.shutdownNow();
        if (dialog != null) dialog.dismiss();
    }

    private void checkIfDue() {
        if (busy || closed || System.currentTimeMillis() < preferences.getLong(NEXT_CHECK, 0)) return;
        busy = true;
        worker.execute(() -> {
            try {
                pruneCache();
                UpdateRelease candidate = UpdateClient.check(versionCode(installedPackage(0)));
                activity.runOnUiThread(() -> {
                    if (closed) return;
                    busy = false;
                    nextCheck(CHECK_INTERVAL);
                    offered = candidate;
                    offer();
                });
            } catch (IOException | JSONException | PackageManager.NameNotFoundException
                     | RuntimeException e) {
                Log.w(TAG, "Update check failed: " + e.getClass().getSimpleName());
                activity.runOnUiThread(() -> {
                    if (closed) return;
                    busy = false;
                    nextCheck(RETRY_INTERVAL);
                });
            }
        });
    }

    private void offer() {
        if (!foreground || offered == null || dialog != null || closed) return;
        UpdateRelease update = offered;
        show(new AlertDialog.Builder(activity)
                .setTitle(R.string.update_title)
                .setMessage(activity.getString(R.string.update_available, update.name))
                .setNegativeButton(R.string.update_later, (d, which) -> offered = null)
                .setPositiveButton(R.string.update_download, (d, which) -> {
                    offered = null;
                    download(update);
                })
                .setOnCancelListener(d -> offered = null)
                .create());
    }

    private void download(UpdateRelease update) {
        if (busy || closed) return;
        busy = true;
        toast(R.string.update_downloading);
        worker.execute(() -> {
            File apk = null;
            try {
                File directory = new File(activity.getCacheDir(), CACHE);
                if (!directory.isDirectory() && !directory.mkdirs()) {
                    throw new IOException("Could not prepare update cache");
                }
                apk = File.createTempFile("shiftflow-", ".apk", directory);
                UpdateClient.download(update, apk);
                verifyPackage(apk, update.code);
                File verified = apk;
                activity.runOnUiThread(() -> {
                    if (closed) {
                        verified.delete();
                        return;
                    }
                    busy = false;
                    ready = verified;
                    installReady();
                });
            } catch (IOException | PackageManager.NameNotFoundException | RuntimeException e) {
                if (apk != null) apk.delete();
                Log.w(TAG, "Update download rejected or unavailable: "
                        + e.getClass().getSimpleName());
                activity.runOnUiThread(() -> {
                    if (closed) return;
                    busy = false;
                    nextCheck(RETRY_INTERVAL);
                    if (foreground) toast(R.string.update_failed);
                });
            }
        });
    }

    private void verifyPackage(File apk, long expectedCode)
            throws IOException, PackageManager.NameNotFoundException {
        PackageManager manager = activity.getPackageManager();
        int flags = Build.VERSION.SDK_INT >= Build.VERSION_CODES.P
                ? PackageManager.GET_SIGNING_CERTIFICATES : PackageManager.GET_SIGNATURES;
        PackageInfo installed = installedPackage(flags);
        PackageInfo candidate = manager.getPackageArchiveInfo(apk.getAbsolutePath(), flags);
        if (candidate == null || !activity.getPackageName().equals(candidate.packageName)
                || versionCode(candidate) != expectedCode || expectedCode <= versionCode(installed)
                || !sameSigners(signers(installed), signers(candidate))) {
            throw new IOException("Update package ID, version or signing certificate does not match");
        }
    }

    private PackageInfo installedPackage(int flags) throws PackageManager.NameNotFoundException {
        return activity.getPackageManager().getPackageInfo(activity.getPackageName(), flags);
    }

    static boolean sameSigners(Signature[] first, Signature[] second) {
        return first != null && first.length > 0 && second != null && second.length > 0
                && new HashSet<>(Arrays.asList(first)).equals(new HashSet<>(Arrays.asList(second)));
    }

    private static Signature[] signers(PackageInfo info) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            return info.signingInfo == null ? null : info.signingInfo.getApkContentsSigners();
        }
        return info.signatures;
    }

    private static long versionCode(PackageInfo info) {
        return Build.VERSION.SDK_INT >= Build.VERSION_CODES.P
                ? info.getLongVersionCode() : info.versionCode;
    }

    private boolean canInstall() {
        return Build.VERSION.SDK_INT < Build.VERSION_CODES.O
                || activity.getPackageManager().canRequestPackageInstalls();
    }

    private void installReady() {
        if (!foreground || ready == null || dialog != null || closed) return;
        if (!canInstall()) {
            show(new AlertDialog.Builder(activity)
                    .setTitle(R.string.update_permission_title)
                    .setMessage(R.string.update_permission_message)
                    .setNegativeButton(R.string.update_later, (d, which) -> ready = null)
                    .setPositiveButton(R.string.update_open_settings, (d, which) -> openSettings())
                    .setOnCancelListener(d -> ready = null)
                    .create());
            return;
        }

        File apk = ready;
        ready = null;
        try {
            Uri uri = FileProvider.getUriForFile(
                    activity, activity.getPackageName() + ".updates", apk);
            Intent intent = new Intent(Intent.ACTION_VIEW);
            intent.setDataAndType(uri, "application/vnd.android.package-archive");
            intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            activity.startActivity(intent);
        } catch (ActivityNotFoundException | IllegalArgumentException | SecurityException e) {
            toast(R.string.update_failed);
        }
    }

    private void openSettings() {
        try {
            waitingForPermission = true;
            activity.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                    Uri.parse("package:" + activity.getPackageName())));
        } catch (ActivityNotFoundException | SecurityException e) {
            waitingForPermission = false;
            ready = null;
            toast(R.string.update_permission_denied);
        }
    }

    private void show(AlertDialog alert) {
        dialog = alert;
        alert.setOnDismissListener(d -> dialog = null);
        alert.show();
    }

    private void nextCheck(long delay) {
        preferences.edit().putLong(NEXT_CHECK, System.currentTimeMillis() + delay).apply();
    }

    private void pruneCache() {
        File[] files = new File(activity.getCacheDir(), CACHE).listFiles();
        if (files == null) return;
        long cutoff = System.currentTimeMillis() - CACHE_MAX_AGE;
        for (File file : files) {
            if (file.getName().startsWith("shiftflow-") && file.getName().endsWith(".apk")
                    && file.lastModified() < cutoff) {
                file.delete();
            }
        }
    }

    private void toast(int message) {
        Toast.makeText(activity, message, Toast.LENGTH_LONG).show();
    }
}
