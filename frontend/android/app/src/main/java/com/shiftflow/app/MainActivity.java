package com.shiftflow.app;

import android.os.Bundle;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    private AppUpdater updater;

    @Override
    public void onCreate(Bundle state) {
        super.onCreate(state);
        updater = new AppUpdater(this);
    }

    @Override
    public void onResume() {
        super.onResume();
        if (updater != null) updater.resume();
    }

    @Override
    public void onPause() {
        if (updater != null) updater.pause();
        super.onPause();
    }

    @Override
    public void onDestroy() {
        if (updater != null) updater.close();
        super.onDestroy();
    }
}
