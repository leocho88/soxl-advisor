package com.leocho.soxadvisor;

import android.content.Context;
import java.io.File;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import java.io.BufferedReader;
import java.io.FileInputStream;
import java.io.InputStreamReader;
import java.util.ArrayList;
import java.util.Calendar;
import java.util.List;
import java.util.Locale;
import java.util.TimeZone;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * SOXL 장외 가격 기록(주문 없음). 야후에 없는 주간거래 시간(미국 동부 일~목 20:00~04:00)에
 * 30초마다(PxService, 알림 표시·실패 대비 10분 알람) 토스 현재가를 filesDir/soxl_px.jsonl 에 [초, 가격]으로 남겨 차트가 끊기지 않게 함.
 */
final class PxLog {
    static final TimeZone ET = TimeZone.getTimeZone("America/New_York");
    static final long STEP = 10 * 60_000L;
    private PxLog() {}

    static File file(Context c) { return new File(c.getFilesDir(), "soxl_px.jsonl"); }

    /** 미국 동부 기준 주간거래 시간인지 (휴일은 무시) */
    static boolean dayMarket(long ms) {
        Calendar e = Calendar.getInstance(ET, Locale.US);
        e.setTimeInMillis(ms);
        int w = e.get(Calendar.DAY_OF_WEEK), m = e.get(Calendar.HOUR_OF_DAY) * 60 + e.get(Calendar.MINUTE);
        if (m >= 1200) return w >= Calendar.SUNDAY && w <= Calendar.THURSDAY;
        if (m < 240) return w >= Calendar.MONDAY && w <= Calendar.FRIDAY;
        return false;
    }

    /** 다음 기록 시각: 주간거래 중이면 10분 뒤, 아니면 다음 주간거래 시작 직후 */
    static long next(long now) {
        long t = (now / STEP + 1) * STEP;
        for (int i = 0; i < 7 * 24 * 6; i++, t += STEP) if (dayMarket(t)) return t + 30_000;
        return now + 24 * 3600_000L;
    }

    static synchronized void add(Context c, long sec, double p) throws Exception {
        if (p <= 0) return;
        File f = file(c);
        if (f.length() > 400_000) {      // 대략 5일치만 남김
            List<String> all = lines(f), keep = new ArrayList<>();
            long cut = System.currentTimeMillis() / 1000 - 5 * 86400;
            for (String s : all) try { if (new JSONArray(s).getLong(0) >= cut) keep.add(s); } catch (Exception ignored) {}
            try (FileOutputStream o = new FileOutputStream(f, false)) {
                for (String k : keep) o.write((k + "\n").getBytes(StandardCharsets.UTF_8));
            }
        }
        try (FileOutputStream o = new FileOutputStream(f, true)) {
            o.write(("[" + sec + "," + p + "]\n").getBytes(StandardCharsets.UTF_8));
        }
    }

    static void record(Context c) throws Exception {
        if (!Sec.hasKeys(c) || !dayMarket(System.currentTimeMillis())) return;
        double p = new Toss(c).lastPrice("SOXL");
        add(c, System.currentTimeMillis() / 1000, p);
    }

    private static List<String> lines(File f) throws Exception {
        List<String> a = new ArrayList<>();
        try (BufferedReader r = new BufferedReader(new InputStreamReader(new FileInputStream(f), StandardCharsets.UTF_8))) {
            String s;
            while ((s = r.readLine()) != null) if (!s.isEmpty()) a.add(s);
        }
        return a;
    }

    static JSONArray read(Context c) {
        JSONArray a = new JSONArray();
        File f = file(c);
        if (!f.exists()) return a;
        try {
            long cut = System.currentTimeMillis() / 1000 - 5 * 86400;
            for (String s : lines(f)) {
                try { JSONArray x = new JSONArray(s); if (x.getLong(0) >= cut) a.put(x); } catch (Exception ignored) {}
            }
        } catch (Exception ignored) {}
        return a;
    }
}
