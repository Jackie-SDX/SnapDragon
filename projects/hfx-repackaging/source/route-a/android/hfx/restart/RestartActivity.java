package hfx.restart;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.Message;
import android.os.Messenger;
import android.os.Process;
import android.os.RemoteException;
import android.os.SystemClock;
import android.widget.Toast;

/**
 * Private foreground handoff. AIR needs a fresh VM, not Activity.recreate().
 * Only the game process has the one-shot callback that can close itself.
 */
public final class RestartActivity extends Activity {
    private static final String CALLBACK = "hfx.stop";
    private static final long WINDOW_MS = 7000;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final IBinder.DeathRecipient stopped = () -> main.post(this::relaunch);
    private IBinder game;
    private Intent launcher;
    private boolean started;
    private boolean done;

    public static boolean request(Activity activity) {
        if (activity == null || activity.isFinishing() || activity.isDestroyed()
                || !activity.hasWindowFocus()) return false;
        try {
            final long deadline = SystemClock.elapsedRealtime() + WINDOW_MS;
            Messenger stop = new Messenger(new Handler(Looper.getMainLooper(), message -> {
                if (message.what == 1 && SystemClock.elapsedRealtime() < deadline) {
                    Process.killProcess(Process.myPid());
                }
                return true;
            }));
            activity.startActivity(new Intent(activity, RestartActivity.class)
                    .putExtra(CALLBACK, stop).addFlags(Intent.FLAG_ACTIVITY_NO_ANIMATION));
            return true;
        } catch (RuntimeException denied) {
            return false;
        }
    }

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        if (saved != null || (getIntent().getFlags() & Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY) != 0) {
            finish();
        }
    }

    @Override protected void onResume() {
        super.onResume();
        if (isFinishing() || started) return;
        started = true;
        try {
            launcher = getPackageManager().getLaunchIntentForPackage(getPackageName());
            Messenger stop = getIntent().getParcelableExtra(CALLBACK);
            if (launcher == null || launcher.getComponent() == null ||
                    !getPackageName().equals(launcher.getComponent().getPackageName()) ||
                    stop == null) {
                fail();
                return;
            }
            game = stop.getBinder();
            // A local binder means the manifest process isolation is missing.
            if (game instanceof android.os.Binder) {
                fail();
                return;
            }
            game.linkToDeath(stopped, 0);
            main.postDelayed(this::fail, WINDOW_MS + 500);
            stop.send(Message.obtain(null, 1));
        } catch (RemoteException | RuntimeException unavailable) {
            fail();
        }
    }

    private void relaunch() {
        if (done || isFinishing() || isDestroyed()) return;
        try {
            launcher.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK
                    | Intent.FLAG_ACTIVITY_NO_ANIMATION);
            startActivity(launcher);
            done = true;
            finish();
        } catch (RuntimeException denied) {
            fail();
        }
    }

    private void fail() {
        if (done || isFinishing() || isDestroyed()) return;
        done = true;
        Toast.makeText(this, "Save imported. Please reopen the game.", Toast.LENGTH_LONG).show();
        finish();
    }

    @Override protected void onDestroy() {
        done = true;
        main.removeCallbacksAndMessages(null);
        if (game != null) {
            try {
                game.unlinkToDeath(stopped, 0);
            } catch (RuntimeException ignored) {
                // Already removed by Binder or never registered.
            }
        }
        super.onDestroy();
    }
}
