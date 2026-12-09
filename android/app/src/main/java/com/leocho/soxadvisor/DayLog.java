package com.leocho.soxadvisor;

import android.content.Context;
import java.io.File;
import java.io.FileOutputStream;
import java.io.FileInputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * 주간거래 시세 기록 (주문 없음, 실험용).
 * D1 10:03 / D2 10:30 / D3 13:00 KST 월~금: GitHub이 아침에 뽑은 후보 종목(daymarket.json)의
 * 토스 시세 원본을 폰 안 파일(daylog.jsonl)에 한 줄씩 저장. 키·계좌 정보는 저장하지 않음.
 */
final class DayLog {
    static final String CAND = "https://raw.githubusercontent.com/leocho88/soxl-advisor/daymarket/daymarket.json";
    static final long MAX_BYTES = 3_000_000;
    private DayLog() {}

    static File file(Context c) { return new File(c.getFilesDir(), "daylog.jsonl"); }

    static JSONObject candidates() throws Exception {
        HttpURLConnection h = (HttpURLConnection) new URL(CAND + "?t=" + System.currentTimeMillis()).openConnection();
        h.setConnectTimeout(10000); h.setReadTimeout(15000); h.setUseCaches(false);
        if (h.getResponseCode() != 200) throw new Exception("후보 목록을 받지 못했어요 (HTTP " + h.getResponseCode() + ")");
        return new JSONObject(Toss.readAll(h.getInputStream()));
    }

    static synchronized void append(Context c, String line) throws Exception {
        File f = file(c);
        if (f.length() > MAX_BYTES) return;
        try (FileOutputStream o = new FileOutputStream(f, true)) { o.write((line + "\n").getBytes(StandardCharsets.UTF_8)); }
    }

    static void record(Context c, String kind) throws Exception {
        if (!Sec.hasKeys(c)) { Auto.log(c, "주간거래 기록: 토스 키가 없어 건너뜀"); return; }
        JSONObject cand = candidates();
        String today = Auto.fmt("yyyy-MM-dd", System.currentTimeMillis());
        if (!today.equals(cand.optString("date"))) { Auto.log(c, "주간거래 기록: 오늘 후보가 아직 없어요 (" + cand.optString("made") + ")"); return; }
        JSONArray items = cand.getJSONArray("items");
        JSONObject meta = new JSONObject();
        StringBuilder csv = new StringBuilder();
        for (int i = 0; i < items.length(); i++) {
            JSONObject x = items.getJSONObject(i);
            meta.put(x.getString("sym"), x);
            if (csv.length() > 0) csv.append(',');
            csv.append(x.getString("sym"));
        }
        Toss api = new Toss(c);
        String t = Auto.fmt("HH:mm:ss", System.currentTimeMillis());
        int saved = 0;
        try {
            JSONArray a = api.pricesRaw(csv.toString());
            for (int i = 0; i < a.length(); i++) {
                JSONObject p = a.getJSONObject(i);
                JSONObject m = meta.optJSONObject(p.optString("symbol"));
                append(c, line(today, t, kind, cand, m, p, null));
                saved++;
            }
        } catch (Exception multi) {
            // 여러 종목 한 번에 조회가 안 되면 drop 그룹 위주로 한 종목씩 (1.1초 간격)
            long until = System.currentTimeMillis() + 40_000;
            for (int i = 0; i < items.length() && System.currentTimeMillis() < until; i++) {
                JSONObject m = items.getJSONObject(i);
                try {
                    JSONArray a = api.pricesRaw(m.getString("sym"));
                    append(c, line(today, t, kind, cand, m, a.length() > 0 ? a.getJSONObject(0) : null, null));
                    saved++;
                } catch (Exception e) {
                    append(c, line(today, t, kind, cand, m, null, e.getMessage()));
                }
            }
        }
        Auto.log(c, "주간거래 기록 " + kind + ": " + saved + "종목 저장");
    }

    private static String line(String d, String t, String kind, JSONObject cand, JSONObject m, JSONObject p, String err) throws Exception {
        JSONObject o = new JSONObject();
        o.put("d", d); o.put("t", t); o.put("k", kind); o.put("us", cand.optString("us_date"));
        if (m != null) { o.put("sym", m.optString("sym")); o.put("grp", m.optString("grp")); o.put("ah", m.optDouble("ah")); o.put("ah_ret", m.optDouble("ah_ret")); }
        if (p != null) o.put("p", p);
        if (err != null) o.put("err", err);
        return o.toString();
    }

    static JSONObject info(Context c) {
        JSONObject o = new JSONObject();
        try {
            File f = file(c);
            int n = 0; java.util.TreeSet<String> days = new java.util.TreeSet<>();
            if (f.exists()) for (String l : read(c).split("\n")) {
                if (l.isEmpty()) continue;
                n++;
                try { days.add(new JSONObject(l).optString("d")); } catch (Exception ignored) {}
            }
            o.put("on", Auto.sp(c).getBoolean("daylog", false));
            o.put("rows", n); o.put("days", days.size());
            o.put("last", days.isEmpty() ? "" : days.last());
            o.put("kb", f.exists() ? f.length() / 1024 : 0);
        } catch (Exception ignored) {}
        return o;
    }

    static String read(Context c) throws Exception {
        File f = file(c);
        if (!f.exists()) return "";
        try (FileInputStream in = new FileInputStream(f)) { return Toss.readAll(in); }
    }
}
