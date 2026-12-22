package com.leocho.soxadvisor;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;
import java.net.HttpURLConnection;
import java.net.URL;
import java.text.SimpleDateFormat;
import java.util.Calendar;
import java.util.Locale;
import java.util.TimeZone;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * 자동매매 (20:30 방식만).
 *  B  20:31 KST 월~금  : 오늘 신호가 SOXL/SOXS면 지정가(현재가 +0.5%) 매수
 *  S  08:01 KST 화~토  : 자동매매가 산 수량만 지정가(현재가 −0.5%) 매도, 안 산 매수 주문은 취소
 *  C1 08:30 / C2 08:55 : 매도 체결 확인. 안 팔렸으면 −1%로 다시 내고, 끝나면 매매일지용 기록 남김
 * 기본은 꺼짐 + 모의 실행(실제 주문 안 함).
 */
final class Auto {
    static final TimeZone KST = TimeZone.getTimeZone("Asia/Seoul");
    static final String DATA = MainActivity.HOME + "data.json";
    private Auto() {}

    static SharedPreferences sp(Context c) { return c.getSharedPreferences("auto", Context.MODE_PRIVATE); }

    // ---------- 설정 ----------
    static JSONObject settings(Context c) {
        SharedPreferences p = sp(c);
        JSONObject o = new JSONObject();
        try {
            o.put("on", p.getBoolean("on", false));
            o.put("dry", p.getBoolean("dry", true));
            o.put("amt", amtUsd(c));                     // 달러, 1회 최대
            o.put("strong", p.getBoolean("strong", false));
        } catch (Exception ignored) {}
        return o;
    }

    /** 12/9부터 모든 금액은 달러. 예전 만원 설정은 한 번만 환산 */
    static int amtUsd(Context c) {
        SharedPreferences p = sp(c);
        if (!p.contains("amtUsd")) p.edit().putInt("amtUsd", p.contains("amt") ? Math.max(10, Math.round(p.getInt("amt", 100) * 1e4f / 1350 / 10) * 10) : 750).apply();
        return p.getInt("amtUsd", 750);
    }
    static int maxLossUsd(Context c) {
        SharedPreferences p = sp(c);
        if (!p.contains("maxLossUsd")) p.edit().putInt("maxLossUsd", p.contains("maxLoss") ? Math.max(10, Math.round(p.getInt("maxLoss", 30) * 1e4f / 1350 / 10) * 10) : 200).apply();
        return p.getInt("maxLossUsd", 200);
    }

    // ---------- 기록 ----------
    static synchronized void log(Context c, String msg) {
        try {
            JSONArray a = new JSONArray(sp(c).getString("log", "[]"));
            JSONObject e = new JSONObject();
            e.put("t", fmt("MM/dd HH:mm", System.currentTimeMillis()));
            e.put("m", msg);
            JSONArray b = new JSONArray().put(e);
            for (int i = 0; i < Math.min(a.length(), 59); i++) b.put(a.get(i));
            sp(c).edit().putString("log", b.toString()).apply();
        } catch (Exception ignored) {}
    }

    static JSONObject pos(Context c) {
        try { return new JSONObject(sp(c).getString("pos", "null")); } catch (Exception e) { return null; }
    }
    static void savePos(Context c, JSONObject p) { sp(c).edit().putString("pos", p == null ? "null" : p.toString()).apply(); }

    static synchronized void addTrade(Context c, JSONObject t) {
        try {
            JSONArray a = new JSONArray(sp(c).getString("trades", "[]"));
            a.put(t);
            while (a.length() > 200) a.remove(0);
            sp(c).edit().putString("trades", a.toString()).apply();
        } catch (Exception ignored) {}
    }

    // ---------- 시간 ----------
    static String fmt(String f, long t) { SimpleDateFormat s = new SimpleDateFormat(f, Locale.US); s.setTimeZone(KST); return s.format(t); }
    static Calendar kst() { return Calendar.getInstance(KST, Locale.KOREA); }

    private static final String[] KINDS = {"B", "S", "C1", "C2", "N", "D1", "D2", "D3", "G1", "G2"};
    private static final int[][] AT = {{20, 31}, {8, 1}, {8, 30}, {8, 55}, {19, 52}, {10, 3}, {10, 30}, {13, 0}, {19, 58}, {23, 8}};
    static final int DRY_NEEDED = 10;   // 실제 주문을 켜려면 모의 매매를 이만큼 끝까지 마쳐야 함(약 2주)

    private static boolean dayOk(String k, int dow) {
        if (k.equals("B") || k.equals("N") || k.startsWith("D") || k.startsWith("G")) return dow >= Calendar.MONDAY && dow <= Calendar.FRIDAY;
        return dow >= Calendar.TUESDAY && dow <= Calendar.SATURDAY;
    }

    static long nextTime(String kind) {
        int i = java.util.Arrays.asList(KINDS).indexOf(kind);
        Calendar c = kst();
        c.set(Calendar.HOUR_OF_DAY, AT[i][0]); c.set(Calendar.MINUTE, AT[i][1]); c.set(Calendar.SECOND, 0); c.set(Calendar.MILLISECOND, 0);
        if (c.getTimeInMillis() <= System.currentTimeMillis() + 5000) c.add(Calendar.DATE, 1);
        while (!dayOk(kind, c.get(Calendar.DAY_OF_WEEK))) c.add(Calendar.DATE, 1);
        return c.getTimeInMillis();
    }

    private static PendingIntent pi(Context c, String kind) {
        Intent i = new Intent(c, Rx.class).setAction("sx." + kind);
        return PendingIntent.getBroadcast(c, kind.hashCode(), i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    static boolean exactOk(Context c) {
        AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        return Build.VERSION.SDK_INT < 31 || am.canScheduleExactAlarms();
    }

    static void setAlarm(Context c, String kind, long at) {
        AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        if (exactOk(c)) am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, pi(c, kind));
        else am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, pi(c, kind));
    }

    /** 켜져 있으면 다음 알람 4개 예약, 꺼져 있으면 모두 취소 */
    static void schedule(Context c) {
        AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        boolean on = sp(c).getBoolean("on", false), nt = sp(c).getBoolean("notify", false), dl = sp(c).getBoolean("daylog", false);
        for (String k : KINDS) {
            boolean want = k.equals("N") ? nt : k.startsWith("D") ? dl : k.startsWith("G") ? Guard.on(c) : on;
            if (want) setAlarm(c, k, nextTime(k)); else am.cancel(pi(c, k));
        }
        if (sp(c).getBoolean("pxlog", true) && Sec.hasKeys(c)) { setAlarm(c, "P", PxLog.next(System.currentTimeMillis())); PxService.start(c); }
        else { am.cancel(pi(c, "P")); PxService.stop(c); }
        if (!nt) am.cancel(pi(c, "N2"));
        if (!on) am.cancel(pi(c, "B2"));
        if (on) sp(c).edit().putString("next", fmt("MM/dd HH:mm", nextTime("B"))).apply();
    }

    // ---------- 알림 ----------
    static void notify(Context c, String title, String text) {
        NotificationManager nm = (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);
        Notification.Builder b;
        if (Build.VERSION.SDK_INT >= 26) {
            nm.createNotificationChannel(new NotificationChannel("auto", "자동매매", NotificationManager.IMPORTANCE_HIGH));
            b = new Notification.Builder(c, "auto");
        } else b = new Notification.Builder(c);
        Intent open = new Intent(c, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP);
        b.setSmallIcon(android.R.drawable.ic_dialog_info).setContentTitle(title).setContentText(text)
                .setStyle(new Notification.BigTextStyle().bigText(text)).setAutoCancel(true)
                .setContentIntent(PendingIntent.getActivity(c, 0, open, PendingIntent.FLAG_IMMUTABLE));
        try { nm.notify((int) (System.currentTimeMillis() % 100000), b.build()); } catch (SecurityException ignored) {}
    }

    static void say(Context c, String msg) { log(c, msg); notify(c, "SOX 자동매매", msg); }

    // ---------- 데이터 ----------
    static JSONObject fetchData() throws Exception {
        HttpURLConnection h = (HttpURLConnection) new URL(DATA + "?t=" + System.currentTimeMillis()).openConnection();
        h.setConnectTimeout(10000); h.setReadTimeout(15000);
        h.setUseCaches(false);
        if (h.getResponseCode() != 200) throw new Exception("신호 데이터를 받지 못했어요 (HTTP " + h.getResponseCode() + ")");
        return new JSONObject(Toss.readAll(h.getInputStream()));
    }

    /** 오늘 밤 신호 점검. 문제가 있으면 이유 문자열, 괜찮으면 null. out[0]=신호 day 객체 */
    static String checkSignal(JSONObject d, boolean strongOnly, JSONObject[] out) throws Exception {
        String today = fmt("yyyy-MM-dd", System.currentTimeMillis());
        String session = d.optString("session");
        if (!today.equals(session)) return "오늘 밤은 미국 장이 없어요 (다음 장 " + session + ")";
        JSONArray days = d.getJSONObject("modes").getJSONObject("pre").getJSONArray("days");
        JSONObject t = days.getJSONObject(days.length() - 1);
        if (!session.equals(t.optString("date"))) return "오늘 신호가 아직 없어요";
        String gen = d.optString("generated");          // "yyyy-MM-dd HH:mm" KST
        if (!gen.startsWith(today) || gen.length() < 13 || Integer.parseInt(gen.substring(11, 13)) < 19)
            return "최신 신호(저녁 계산)가 아직 안 올라왔어요 (" + gen + ")";
        out[0] = t;
        String pick = t.optString("pick");
        if (!pick.equals("SOXL") && !pick.equals("SOXS")) return "오늘은 관망 신호라 사지 않아요";
        if (strongOnly && !t.optBoolean("strong")) return "강한 신호만 사도록 설정돼 있어서 쉬어요";
        return null;
    }

    // ---------- 실행 ----------
    /** force=true: 시간과 무관하게 매수 점검만 모의로 해 봄(점검 버튼) */
    static void run(Context c, String kind, boolean force) {
        try {
            if (kind.startsWith("N")) { signalNotify(c, kind); return; }
            if (kind.startsWith("G")) { Guard.check(c, kind); return; }
            if (kind.equals("P")) {
                if (!sp(c).getBoolean("pxlog", true)) return;
                try { PxLog.record(c); } catch (Exception e) { /* 다음 회차에 다시 */ }
                return;
            }
            if (kind.startsWith("D")) {
                if (!force && !sp(c).getBoolean("daylog", false)) return;
                try { DayLog.record(c, kind); } catch (Exception e) { log(c, "주간거래 기록 실패: " + (e instanceof Toss.Err ? ((Toss.Err) e).friendly() : String.valueOf(e.getMessage()))); }
                return;
            }
            if (!force && !sp(c).getBoolean("on", false)) return;
            switch (kind) {
                case "B": case "B2": buy(c, kind, force); break;
                case "S": sell(c); break;
                default: check(c, kind); break;
            }
        } catch (Toss.Err e) {
            say(c, "실패: " + e.friendly() + ". 토스 앱에서 직접 확인해 주세요");
        } catch (Exception e) {
            say(c, "실패: " + (e.getMessage() == null ? e.toString() : e.getMessage()));
        }
    }

    static void buy(Context c, String kind, boolean force) throws Exception {
        SharedPreferences p = sp(c);
        boolean dry = force || p.getBoolean("dry", true);
        String tag = dry ? "[모의] " : "";
        JSONObject d = fetchData();
        JSONObject[] out = new JSONObject[1];
        String why = checkSignal(d, p.getBoolean("strong", false), out);
        if (why != null) {
            // 저녁 계산이 늦으면 21:30까지 10분 뒤 다시 확인
            Calendar n = kst();
            if (!force && why.startsWith("최신 신호") && n.get(Calendar.HOUR_OF_DAY) * 60 + n.get(Calendar.MINUTE) < 21 * 60 + 30) {
                setAlarm(c, "B2", System.currentTimeMillis() + 10 * 60_000);
                log(c, tag + why + ". 10분 뒤 다시 볼게요");
                return;
            }
            if (force) { log(c, tag + "점검: " + why); return; }
            say(c, tag + why);
            return;
        }
        JSONObject t = out[0];
        String sym = t.getString("pick"), session = d.getString("session");
        JSONObject old = pos(c);
        if (!force && old != null && session.equals(old.optString("session"))) { log(c, tag + "오늘 매수는 이미 했어요"); return; }
        if (!force && old != null && !old.optBoolean("dry") && !old.optBoolean("done")) {
            say(c, "지난 자동매수(" + old.optString("sym") + ")가 아직 정리되지 않아 오늘은 사지 않아요. 토스 앱에서 확인해 주세요");
            return;
        }
        boolean keys = Sec.hasKeys(c);
        Toss api = new Toss(c);
        double last;
        if (keys) last = api.lastPrice(sym);
        else {
            if (!dry) throw new Toss.Err("no-keys", "토스증권 키가 없어요");
            last = d.getJSONObject("quote").getJSONObject(sym).getDouble("price");
        }
        double lim = Math.round(last * 1.005 * 100) / 100.0;
        int amt = amtUsd(c);
        long qty = (long) Math.floor(amt / lim);
        String prob = Math.round(t.optDouble("prob") * 100) + "%";
        if (qty < 1) { say(c, tag + sym + " 1주 가격이 설정 금액 $" + amt + "보다 커서 못 사요"); return; }
        String desc = sym + " " + qty + "주 $" + Toss.px(lim) + " 이하 (약 $" + Math.round(qty * lim) + ", SOXL 상승확률 " + prob + ")";
        JSONObject np = new JSONObject();
        np.put("session", session); np.put("sym", sym); np.put("qty", qty); np.put("lim", lim); np.put("dry", dry);
        if (dry) {
            np.put("buy", last);
            if (!force) savePos(c, np);
            say(c, tag + "매수했다고 가정: " + desc + (keys ? "" : " · 키 없이 신호 데이터 가격으로 계산"));
            return;
        }
        String id = api.order(sym, "BUY", lim, qty, "sx-" + session + "-B");
        np.put("buyId", id);
        savePos(c, np);
        say(c, "매수 주문 넣음: " + desc + ". 내일 08:01에 자동으로 팔아요");
    }

    static void sell(Context c) throws Exception {
        JSONObject p = pos(c);
        if (p == null || p.optBoolean("done") || p.has("sellId") || p.has("sold")) return;
        String sym = p.getString("sym");
        if (p.optBoolean("dry")) {
            double last;
            if (Sec.hasKeys(c)) last = new Toss(c).lastPrice(sym);
            else last = fetchData().getJSONObject("quote").getJSONObject(sym).getDouble("price");
            double buy = p.optDouble("buy", p.getDouble("lim"));
            double r = (last / buy - 1) * 100;
            p.put("sold", last); p.put("done", true); savePos(c, p);
            say(c, String.format(Locale.US, "[모의] %s %d주 $%.2f에 팔았다고 가정: %+.2f%%", sym, p.getLong("qty"), last, r));
            JSONObject tr = new JSONObject();
            tr.put("date", p.getString("session")); tr.put("tk", sym); tr.put("qty", p.getLong("qty"));
            tr.put("buy", buy); tr.put("sell", last); tr.put("dry", true);
            addTrade(c, tr);
            sp(c).edit().putInt("dryDone", sp(c).getInt("dryDone", 0) + 1).apply();
            return;
        }
        Toss api = new Toss(c);
        JSONObject bo = api.orderDetail(p.getString("buyId"));
        double filled = Toss.filledQty(bo), bavg = Toss.filledPrice(bo);
        if (Toss.isOpen(bo)) { try { api.cancel(p.getString("buyId")); } catch (Exception ignored) {} }
        // 실제 보유 수량을 넘지 않게
        double held = -1;   // -1: 잔고에서 확인 못 함 → 체결 수량 기준으로 매도 시도
        try {
            JSONArray h = api.holdings();
            for (int i = 0; i < h.length(); i++) {
                JSONObject x = h.getJSONObject(i);
                if (sym.equalsIgnoreCase(x.optString("symbol"))) {
                    String v = x.optString("sellableQuantity", "");
                    if (v.isEmpty()) v = x.optString("quantity", "");
                    try { held = Double.parseDouble(v); } catch (Exception ignored) {}
                }
            }
        } catch (Exception e) { log(c, "잔고 확인 실패, 체결 수량으로 매도할게요"); }
        if (held < 0) held = filled;
        long q = (long) Math.floor(Math.min(filled, held));
        p.put("filled", filled); p.put("buyAvg", bavg);
        if (q < 1) {
            p.put("done", true); savePos(c, p);
            say(c, filled > 0 ? sym + " 매도 가능 수량이 0주예요. 토스 앱에서 확인해 주세요" : "어젯밤 " + sym + " 매수가 체결되지 않아 팔 게 없어요");
            return;
        }
        double last = api.lastPrice(sym), lim = Math.round(last * 0.995 * 100) / 100.0;
        String id = api.order(sym, "SELL", lim, q, "sx-" + p.getString("session") + "-S");
        p.put("sellId", id); p.put("sellQty", q); savePos(c, p);
        say(c, String.format(Locale.US, "매도 주문 넣음: %s %d주 $%.2f 이상 (매수 평균 $%.2f)", sym, q, lim, bavg));
    }

    static void check(Context c, String kind) throws Exception {
        JSONObject p = pos(c);
        if (p == null || p.optBoolean("done") || !p.has("sellId")) return;
        Toss api = new Toss(c);
        String sym = p.getString("sym");
        String sid = p.has("sellId2") ? p.getString("sellId2") : p.getString("sellId");
        JSONObject so = api.orderDetail(sid);
        double prevQ = p.optDouble("soldQ", 0), prevAmt = p.optDouble("soldAmt", 0);
        double fq = Toss.filledQty(so), fp = Toss.filledPrice(so);
        long want = p.getLong("sellQty");
        if (Toss.isOpen(so) && prevQ + fq < want) {
            if (kind.equals("C1")) {
                api.cancel(sid);
                long rest = (long) (want - prevQ - fq);
                double lim = Math.round(api.lastPrice(sym) * 0.99 * 100) / 100.0;
                String id2 = api.order(sym, "SELL", lim, rest, "sx-" + p.getString("session") + "-S2");
                p.put("soldQ", prevQ + fq); p.put("soldAmt", prevAmt + fq * fp); p.put("sellId2", id2);
                savePos(c, p);
                say(c, String.format(Locale.US, "%s %d주가 안 팔려서 $%.2f로 다시 냈어요", sym, rest, lim));
            } else {
                say(c, sym + " 일부가 아직 안 팔렸어요. 토스 앱에서 직접 정리해 주세요");
                p.put("done", true); savePos(c, p);
            }
            return;
        }
        double tq = prevQ + fq, tamt = prevAmt + fq * fp;
        p.put("done", true); savePos(c, p);
        if (tq <= 0) { say(c, sym + " 매도가 체결되지 않았어요. 토스 앱에서 확인해 주세요"); return; }
        double sAvg = tamt / tq, bAvg = p.optDouble("buyAvg", p.optDouble("lim"));
        JSONObject tr = new JSONObject();
        tr.put("date", p.getString("session")); tr.put("tk", sym); tr.put("qty", tq);
        tr.put("buy", bAvg); tr.put("sell", Math.round(sAvg * 100) / 100.0); tr.put("dry", false);
        addTrade(c, tr);
        say(c, String.format(Locale.US, "정리 완료: %s %.0f주 $%.2f → $%.2f (%+.2f%%). 매매일지에 기록돼요", sym, tq, bAvg, sAvg, (sAvg / bAvg - 1) * 100));
        guard(c, (sAvg - bAvg) * tq);
    }

    // ---------- 보호장치 ----------
    /** 실제 매매 한 번이 끝날 때마다: 연속 손실 횟수·1회 손실 한도를 넘으면 자동매매를 끔 */
    static void guard(Context c, double pnl) {
        SharedPreferences p = sp(c);
        int streak = pnl < 0 ? p.getInt("streak", 0) + 1 : 0;
        p.edit().putInt("streak", streak).apply();
        int maxStreak = p.getInt("maxStreak", 5), maxLoss = maxLossUsd(c);
        String why = null;
        if (pnl < 0 && -pnl >= maxLoss) why = String.format(Locale.US, "한 번에 $%.0f를 잃어 손실 한도($%d)를 넘었어요", -pnl, maxLoss);
        else if (streak >= maxStreak) why = streak + "번 연속 손실이에요";
        if (why != null) {
            p.edit().putBoolean("on", false).putInt("streak", 0).apply();
            schedule(c);
            say(c, "자동매매를 멈췄어요. " + why + ". 다시 켜려면 앱에서 자동매매 설정을 여세요");
        }
    }

    // ---------- 저녁 신호 알림 ----------
    static void signalNotify(Context c, String kind) throws Exception {
        if (!sp(c).getBoolean("notify", false)) return;
        String today = fmt("yyyy-MM-dd", System.currentTimeMillis());
        if (today.equals(sp(c).getString("notified", ""))) return;
        JSONObject d = fetchData();
        String gen = d.optString("generated");
        boolean fresh = gen.startsWith(today) && gen.length() >= 13 && Integer.parseInt(gen.substring(11, 13)) >= 19;
        Calendar n = kst();
        int mins = n.get(Calendar.HOUR_OF_DAY) * 60 + n.get(Calendar.MINUTE);
        if (!today.equals(d.optString("session"))) { sp(c).edit().putString("notified", today).apply(); return; }   // 오늘 밤 미국 장 없음
        if (!fresh) {
            if (mins < 20 * 60 + 25) { setAlarm(c, "N2", System.currentTimeMillis() + 8 * 60_000); return; }
            notify(c, "오늘 밤 신호", "저녁 계산이 아직 안 올라왔어요. 앱에서 확인해 주세요");
            sp(c).edit().putString("notified", today).apply();
            return;
        }
        JSONArray days = d.getJSONObject("modes").getJSONObject("pre").getJSONArray("days");
        JSONObject t = days.getJSONObject(days.length() - 1);
        String pick = t.optString("pick");
        long pr = Math.round(t.optDouble("prob") * 100);
        JSONArray ev = t.optJSONArray("events");
        String evs = ev != null && ev.length() > 0 ? " · 변동 큰 날(" + ev.optString(0) + ")" : "";
        String msg = pick.equals("관망") ? "오늘 밤은 쉬어가요" + evs
                : "오늘 밤 20:30 " + pick + " 매수 · SOXL 상승확률 " + pr + "%" + (t.optBoolean("strong") ? " ★" : "") + evs;
        notify(c, "오늘 밤 신호 확정", msg);
        sp(c).edit().putString("notified", today).apply();
    }

    // ---------- 리시버 ----------
    /** 재부팅·권한 변경 시 알람 다시 예약 (외부에서 매매 실행은 못 함) */
    public static class Boot extends BroadcastReceiver {
        @Override public void onReceive(Context c, Intent i) {
            String a = i.getAction() == null ? "" : i.getAction();
            if (a.equals(Intent.ACTION_BOOT_COMPLETED) || a.equals("android.app.action.SCHEDULE_EXACT_ALARM_PERMISSION_STATE_CHANGED")) schedule(c.getApplicationContext());
        }
    }

    public static class Rx extends BroadcastReceiver {
        @Override public void onReceive(Context c, Intent i) {
            String a = i.getAction() == null ? "" : i.getAction();
            if (!a.startsWith("sx.")) return;
            String kind = a.substring(3);
            Context app = c.getApplicationContext();
            if (kind.equals("P")) { setAlarm(app, kind, PxLog.next(System.currentTimeMillis())); PxService.start(app); }
            else if (!kind.equals("B2") && !kind.equals("N2")) setAlarm(app, kind, nextTime(kind));       // 다음 회차 먼저 예약
            PendingResult pr = goAsync();
            new Thread(() -> { try { run(app, kind, false); } finally { pr.finish(); } }).start();
        }
    }
}
