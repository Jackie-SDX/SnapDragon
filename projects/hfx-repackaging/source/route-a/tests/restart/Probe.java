package hfx.probe;

import android.app.Activity;
import android.content.SharedPreferences;
import android.os.Handler;
import android.os.Process;
import android.os.SystemClock;
import android.util.Log;
import java.io.DataInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;

/** Runs underneath the game's actual AIRAppEntry lifecycle methods. */
public class Probe extends Activity {
    private static final String TAG = "HFXRestart";
    private boolean ran;
    private long pickerUntil;

    @Override public boolean hasWindowFocus() {
        // Model the picker keeping focus beyond the first launch attempt.
        return SystemClock.elapsedRealtime() >= pickerUntil && super.hasWindowFocus();
    }

    private void answer(byte[] content) throws IOException {
        File request = new File(getFilesDir(), "hfx-restart/request");
        try (FileOutputStream out = new FileOutputStream(request)) {
            out.write(content);
        }
    }

    @Override public void onWindowFocusChanged(boolean focused) {
        super.onWindowFocusChanged(focused);
        if (!focused || ran) return;
        ran = true;
        SharedPreferences prefs = getSharedPreferences("save", MODE_PRIVATE);
        int pid = Process.myPid();
        int previous = prefs.getInt("pid", -1);
        File ready = new File(getFilesDir(), "hfx-restart/ready");
        byte[] session = new byte[36];
        try (DataInputStream in = new DataInputStream(new FileInputStream(ready))) {
            in.readFully(session);
        } catch (IOException missing) {
            Log.e(TAG, "FAIL no session", missing);
            return;
        }
        if (previous >= 0) {
            boolean once = !prefs.contains("done");
            prefs.edit().putBoolean("done", true).commit();
            long elapsed = SystemClock.elapsedRealtime() - prefs.getLong("sent", 0);
            boolean ok = previous != pid && prefs.getInt("progress", 0) == 909 && once
                    && elapsed >= 1600 && !prefs.getString("ticket", "").equals(new String(session))
                    && !new File(getFilesDir(), "hfx-restart/request").exists();
            Log.i(TAG, (ok ? "PASS" : "FAIL") + " old=" + previous + " new=" + pid);
            return;
        }
        try {
            answer(new byte[36]);
        } catch (IOException failure) {
            Log.e(TAG, "FAIL preparing wrong ticket", failure);
            return;
        }
        new Handler(getMainLooper()).postDelayed(() -> {
            if (!ready.isFile()) {
                Log.e(TAG, "FAIL accepted wrong ticket");
                return;
            }
            Log.i(TAG, "Wrong ticket ignored");
            if (!prefs.edit().putInt("pid", pid).putInt("progress", 909)
                    .putString("ticket", new String(session))
                    .putLong("sent", SystemClock.elapsedRealtime()).commit()) {
                Log.e(TAG, "FAIL commit");
                return;
            }
            pickerUntil = SystemClock.elapsedRealtime() + 1600;
            try {
                Log.i(TAG, "Sending ticket twice with focus withheld for 1600 ms");
                answer(session);
                answer(session);
            } catch (IOException failure) {
                Log.e(TAG, "FAIL writing ticket", failure);
            }
        }, 1500);
    }
}
