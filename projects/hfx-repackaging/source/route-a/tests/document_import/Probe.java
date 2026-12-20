package hfx.probe;

import android.app.Activity;
import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Intent;
import android.database.Cursor;
import android.net.Uri;
import android.os.Bundle;
import android.os.ParcelFileDescriptor;
import android.provider.DocumentsContract;
import android.util.Log;

import java.io.File;
import java.io.FileNotFoundException;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.nio.file.Files;
import java.util.Arrays;
import java.util.concurrent.locks.ReentrantLock;

/** Test-only host for the APK's exact classes.dex, without loading the ARM game. */
public class Probe extends Activity {
    private static final String TAG = "HfxProbe";
    private static final String HFX = "save.hfxsave", SOL = "save.sol";
    private static final String NESTED = "primary:Documents/Saves/slot 2/";
    private Object air;
    private Class<?> utils;

    // A provider that exposes the selected document but no parent folder info.
    public static class Provider extends ContentProvider {
        @Override public boolean onCreate() { return true; }
        @Override public String getType(Uri uri) {
            return file(uri) == null ? null : "application/octet-stream";
        }
        private String file(Uri uri) {
            String id = uri.getLastPathSegment();
            if (id.equals("1234") || id.equals(NESTED + HFX)) return HFX;
            if (id.equals(NESTED + SOL) || id.equals("drive:folder:slot/" + SOL)) return SOL;
            return null;
        }
        @Override public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
            String name = file(uri);
            if (name == null || !"r".equals(mode)) throw new FileNotFoundException();
            return ParcelFileDescriptor.open(new File(getContext().getFilesDir(), name),
                    ParcelFileDescriptor.MODE_READ_ONLY);
        }
        @Override public Cursor query(Uri u, String[] p, String s, String[] a, String o) { return null; }
        @Override public Uri insert(Uri u, ContentValues v) { throw new UnsupportedOperationException(); }
        @Override public int delete(Uri u, String s, String[] a) { throw new UnsupportedOperationException(); }
        @Override public int update(Uri u, ContentValues v, String s, String[] a) { throw new UnsupportedOperationException(); }
    }

    private static void set(Class<?> cls, Object target, String name, Object value) throws Exception {
        Field field = cls.getDeclaredField(name);
        field.setAccessible(true);
        field.set(target, value);
    }

    private void startReader() throws Exception {
        // AIR's activity constructor loads the game's native libraries. Provide
        // just its Activity and result-listener lock in this isolated test APK.
        Class<?> wrapper = Class.forName("com.adobe.air.AndroidActivityWrapper");
        Class<?> unsafe = Class.forName("sun.misc.Unsafe");
        Field field = unsafe.getDeclaredField("theUnsafe");
        field.setAccessible(true);
        Object shim = unsafe.getMethod("allocateInstance", Class.class).invoke(field.get(null), wrapper);
        set(wrapper, shim, "m_activity", this);
        set(wrapper, shim, "m_listenerLock", new ReentrantLock());
        set(wrapper, null, "sActivityWrapper", shim);
        utils = Class.forName("com.adobe.air.AIRFileUtils");
        air = utils.getConstructor().newInstance();
    }

    private Object call(Object fd, String name, Class<?>[] types, Object... args) throws Exception {
        Method method = fd.getClass().getDeclaredMethod(name, types);
        method.setAccessible(true);
        return method.invoke(fd, args);
    }

    private boolean read(String uri, String fixture) throws Exception {
        byte[] expected = Files.readAllBytes(new File(getFilesDir(), fixture).toPath());
        long size = (long) utils.getMethod("FileSize", String.class).invoke(air, uri);
        Object fd = utils.getMethod("OpenFile", String.class, String.class).invoke(air, uri, "r");
        if (fd == null) {
            Log.i(TAG, "Rejected " + uri + " error=" + utils.getMethod("LastError").invoke(air));
            return false;
        }
        try {
            byte[] buf = new byte[expected.length];
            long count = (long) call(fd, "Read", new Class<?>[]{byte[].class}, buf);
            if (size != expected.length || count != size || !Arrays.equals(expected, buf))
                throw new AssertionError("size or payload mismatch for " + uri);
            Log.i(TAG, "Read " + size + " identical bytes from " + uri);
            return true;
        } finally {
            call(fd, "Close", new Class<?>[0]);
        }
    }

    private String document(String id) {
        return DocumentsContract.buildDocumentUri(getPackageName() + ".fixture", id).toString();
    }

    private void runChecks() throws Exception {
        boolean fixed = getPackageName().endsWith(".fixed");
        if (!read(document("1234"), HFX)
                || read(document(NESTED + HFX), HFX) != fixed
                || read(document(NESTED + SOL), SOL) != fixed
                || read(document("drive:folder:slot/" + SOL), SOL) != fixed
                || read(document(NESTED + "missing"), SOL)
                || utils.getMethod("OpenFile", String.class, String.class)
                    .invoke(air, document(NESTED + SOL), "wt") != null)
            throw new AssertionError("unexpected document result");
        Log.i(TAG, "PASS " + getPackageName());
    }

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        try {
            for (String name : new String[]{HFX, SOL}) {
                try (java.io.InputStream input = getAssets().open(name)) {
                    Files.copy(input, new File(getFilesDir(), name).toPath(),
                            java.nio.file.StandardCopyOption.REPLACE_EXISTING);
                }
            }
            startReader();
            if (!getIntent().hasExtra("folder")) {
                runChecks();
                finish();
                return;
            }
            Intent picker = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                    .setType("*/*").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION
                            | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
            picker.putExtra(DocumentsContract.EXTRA_INITIAL_URI, DocumentsContract.buildDocumentUri(
                    "com.android.externalstorage.documents", "primary:" + getIntent().getStringExtra("folder")));
            startActivityForResult(picker, 7);
        } catch (Throwable e) {
            Log.e(TAG, "FAIL " + getPackageName(), e);
            finish();
        }
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        try {
            Class<?> cls = Class.forName("com.adobe.air.FileChooserStub");
            Object chooser = cls.getConstructor().newInstance();
            cls.getMethod("onActivityResult", int.class, int.class, Intent.class)
                    .invoke(chooser, request, result, data);
            if ((boolean) cls.getMethod("userCancelled").invoke(chooser)) {
                Log.i(TAG, "Cancelled");
                return;
            }
            String uri = (String) cls.getMethod("getFilename", int.class).invoke(chooser, 0);
            String name = getIntent().getStringExtra("fixture");
            boolean success = read(uri, SOL.equals(name) ? SOL : HFX);
            Log.i(TAG, "Picker " + getPackageName() + " read=" + success);
        } catch (Throwable e) {
            Log.e(TAG, "FAIL picker", e);
        } finally {
            finish();
        }
    }
}
