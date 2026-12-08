package com.leocho.soxadvisor;

import android.content.Context;
import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/** 토스 키·토큰은 안드로이드 키스토어(AES-GCM)로 암호화해 이 앱 안에만 저장. 웹 화면(JS)에는 절대 넘기지 않음. */
final class Sec {
    private static final String ALIAS = "sx-toss";
    private Sec() {}

    private static SharedPreferences p(Context c) { return c.getSharedPreferences("sec", Context.MODE_PRIVATE); }

    private static SecretKey key() throws Exception {
        KeyStore ks = KeyStore.getInstance("AndroidKeyStore");
        ks.load(null);
        if (!ks.containsAlias(ALIAS)) {
            KeyGenerator g = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
            g.init(new KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                    .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                    .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                    .setKeySize(256).build());
            g.generateKey();
        }
        return ((KeyStore.SecretKeyEntry) ks.getEntry(ALIAS, null)).getSecretKey();
    }

    static synchronized void put(Context c, String k, String v) {
        try {
            if (v == null) { p(c).edit().remove(k).apply(); return; }
            Cipher ci = Cipher.getInstance("AES/GCM/NoPadding");
            ci.init(Cipher.ENCRYPT_MODE, key());
            byte[] iv = ci.getIV(), ct = ci.doFinal(v.getBytes(StandardCharsets.UTF_8));
            byte[] all = new byte[iv.length + ct.length];
            System.arraycopy(iv, 0, all, 0, iv.length);
            System.arraycopy(ct, 0, all, iv.length, ct.length);
            p(c).edit().putString(k, iv.length + ":" + Base64.encodeToString(all, Base64.NO_WRAP)).apply();
        } catch (Exception e) { throw new RuntimeException("암호화 저장 실패", e); }
    }

    static synchronized String get(Context c, String k) {
        String s = p(c).getString(k, null);
        if (s == null) return null;
        try {
            int n = Integer.parseInt(s.substring(0, s.indexOf(':')));
            byte[] all = Base64.decode(s.substring(s.indexOf(':') + 1), Base64.NO_WRAP);
            Cipher ci = Cipher.getInstance("AES/GCM/NoPadding");
            ci.init(Cipher.DECRYPT_MODE, key(), new GCMParameterSpec(128, all, 0, n));
            return new String(ci.doFinal(all, n, all.length - n), StandardCharsets.UTF_8);
        } catch (Exception e) { return null; }
    }

    static void clear(Context c) { p(c).edit().clear().apply(); }

    static boolean hasKeys(Context c) { return get(c, "id") != null && get(c, "secret") != null; }
}
