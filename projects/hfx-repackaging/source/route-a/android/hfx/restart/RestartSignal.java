package hfx.restart;

import android.app.Activity;
import android.os.FileObserver;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.util.Log;
import android.widget.Toast;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.util.Arrays;
import java.util.UUID;
import java.nio.charset.StandardCharsets;

/**
 * A private, per-activity handshake. AIR mirrors a session ticket ONLY after
 * a confirmed save flush. Nothing under Downloads or supplied by the picker
 * is observed. The main thread owns all state apart from the inotify callback.
 */
public final class RestartSignal extends FileObserver {
    private static final String TAG = "HFXRestart";
    private static final String REQUEST = "request";
    private static final long COUNTDOWN = 1000;
    private static final long FOCUS_GRACE = 4500;
    private static RestartSignal current;

    private final Activity owner;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final File ready;
    private final File request;
    private byte[] ticket;
    private boolean pending;
    private long deadline;

    private RestartSignal(Activity activity, File directory) {
        super(directory.getAbsolutePath(), CLOSE_WRITE | MOVED_TO);
        owner = activity;
        ready = new File(directory, "ready");
        request = new File(directory, REQUEST);
    }

    public static void attach(Activity activity) {
        try {
            if (current != null) detach(current.owner);
            File directory = new File(activity.getFilesDir(), "hfx-restart");
            if (!directory.isDirectory() && !directory.mkdir()) {
                throw new IOException("private directory unavailable");
            }
            current = new RestartSignal(activity, directory);
            current.startWatching();
            current.arm();
        } catch (IOException | RuntimeException unavailable) {
            Log.w(TAG, "R13-A cannot arm", unavailable);
            detach(activity);
        }
    }

    public static void detach(Activity activity) {
        RestartSignal old = current;
        if (old == null || old.owner != activity) return;
        current = null;
        old.ui.removeCallbacksAndMessages(null);
        try {
            old.stopWatching();
            old.ready.delete();
            old.request.delete();
        } catch (RuntimeException ignored) {
            // A new activity discards leftovers and generates a different ticket.
        }
    }

    private void arm() throws IOException {
        pending = false;
        request.delete();
        ticket = UUID.randomUUID().toString().getBytes(StandardCharsets.US_ASCII);
        try (FileOutputStream stream = new FileOutputStream(ready)) {
            stream.write(ticket);
        }
    }

    @Override public void onEvent(int event, String name) {
        if ((event & (CLOSE_WRITE | MOVED_TO)) != 0 && REQUEST.equals(name)) {
            ui.post(this::consume);
        }
    }

    private void consume() {
        if (current != this || pending || owner.isFinishing() || owner.isDestroyed()) return;
        try {
            if (request.length() != ticket.length) return;
            byte[] answer = new byte[ticket.length];
            try (java.io.DataInputStream stream =
                    new java.io.DataInputStream(new FileInputStream(request))) {
                stream.readFully(answer);
                if (stream.read() != -1 || !Arrays.equals(ticket, answer)) return;
            }
            pending = true;
            request.delete();
            ready.delete();
            deadline = SystemClock.elapsedRealtime() + COUNTDOWN + FOCUS_GRACE;
            Log.i(TAG, "Confirmed import signal. Starting countdown");
            ui.postDelayed(this::launch, COUNTDOWN);
        } catch (IOException | RuntimeException failure) {
            Log.w(TAG, "R13-R cannot consume request", failure);
        }
    }

    private void launch() {
        if (current != this || !pending || owner.isFinishing() || owner.isDestroyed()) return;
        long now = SystemClock.elapsedRealtime();
        if (now < deadline && !owner.hasWindowFocus()) {
            ui.postDelayed(this::launch, 150);
            return;
        }
        if (now < deadline && RestartActivity.request(owner)) {
            // Only runs if Android silently drops the handoff or the helper fails.
            ui.postDelayed(this::recover, 8500);
        } else {
            recover();
        }
    }

    private void recover() {
        if (current != this || !pending || owner.isDestroyed() || owner.isFinishing()) return;
        Log.w(TAG, "R13-L relaunch unavailable");
        try {
            Toast.makeText(owner, "Save imported. Reopen the game. R13-L",
                    Toast.LENGTH_LONG).show();
            arm();
        } catch (IOException | RuntimeException failure) {
            Log.w(TAG, "R13-A cannot rearm", failure);
        }
    }
}
