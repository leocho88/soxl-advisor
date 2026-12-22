package com.leocho.soxadvisor;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.Locale;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * 계산 지연 대비(12/22). 평일 19:58·23:08 KST에 폰이 직접 확인:
 * 웹 data.json이 오늘 저녁(19시 이후)/밤(22시 이후) 계산이 아니고, GitHub에서 진행 중인 계산도 없으면
 *  - GitHub 토큰이 있으면 계산(daily.yml)을 직접 시작하고 알림
 *  - 없으면 '직접 실행' 화면을 여는 알림
 * Claude 예약 작업·GitHub 예약과 상관없이 폰만으로 동작. 토큰은 이 폰에만 암호화 저장(Sec "gh").
 */
final class Guard {
    private Guard() {}
    static final String REPO = "leocho88/soxl-advisor";
    static final String RUN_PAGE = "https://github.com/" + REPO + "/actions/workflows/daily.yml";
    private static final String API = "https://api.github.com/repos/" + REPO + "/actions/workflows/daily.yml";

    static boolean on(Context c) { return Auto.sp(c).getBoolean("guard", true); }
    static boolean hasToken(Context c) { return Sec.get(c, "gh") != null; }

    /** kind G1(저녁, 19시 이후 계산 필요) / G2(밤, 22시 이후 계산 필요) */
    static void check(Context c, String kind) {
        if (!on(c)) return;
        int needHour = kind.equals("G1") ? 19 : 22;
        long now = System.currentTimeMillis();
        String today = Auto.fmt("yyyy-MM-dd", now);
        try {
            JSONObject d = Auto.fetchData();
            if (!today.equals(d.optString("session"))) return;              // 오늘 밤 미국 장 없음
            String gen = d.optString("generated");
            if (gen.startsWith(today) && gen.length() >= 13 && Integer.parseInt(gen.substring(11, 13)) >= needHour) return;   // 정상
            if (running(today, needHour)) { Auto.log(c, "계산 지연 점검: GitHub에서 계산 중이라 기다려요"); return; }
            String what = kind.equals("G1") ? "20:30 추천" : "정규장 추천";
            if (hasToken(c)) {
                int code = dispatch(Sec.get(c, "gh"));
                if (code == 204) {
                    Auto.log(c, "계산 지연 → 앱이 직접 계산 시작");
                    alert(c, what + " 계산이 늦어 앱이 직접 시작했어요", "5분쯤 뒤 새로 고침해 주세요.", null);
                    return;
                }
                Auto.log(c, "계산 직접 시작 실패 HTTP " + code);
                alert(c, what + " 계산이 늦어요", "앱이 직접 시작하지 못했어요(" + (code == 401 || code == 403 ? "토큰 확인 필요" : "HTTP " + code) + "). 눌러서 'Run workflow'를 눌러 주세요.", RUN_PAGE);
            } else {
                alert(c, what + " 계산이 늦어요", "눌러서 GitHub 화면의 'Run workflow'를 눌러 주세요.", RUN_PAGE);
            }
        } catch (Exception e) {
            Auto.log(c, "계산 지연 점검 실패: " + e.getMessage());
        }
    }

    /** 오늘 needHour(KST) 이후 시작해 진행 중이거나 성공한 실행이 있으면 true (공개 API, 토큰 불필요) */
    static boolean running(String today, int needHour) throws Exception {
        HttpURLConnection h = (HttpURLConnection) new URL(API + "/runs?per_page=10").openConnection();
        h.setConnectTimeout(10000); h.setReadTimeout(15000);
        h.setRequestProperty("Accept", "application/vnd.github+json");
        if (h.getResponseCode() != 200) return false;
        JSONArray runs = new JSONObject(Toss.readAll(h.getInputStream())).getJSONArray("workflow_runs");
        SimpleDateFormat iso = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'", Locale.US);
        iso.setTimeZone(java.util.TimeZone.getTimeZone("UTC"));
        for (int i = 0; i < runs.length(); i++) {
            JSONObject r = runs.getJSONObject(i);
            long t = iso.parse(r.getString("created_at")).getTime();
            String k = Auto.fmt("yyyy-MM-dd HH", t);
            if (!k.startsWith(today) || Integer.parseInt(k.substring(11, 13)) < needHour) continue;
            String st = r.optString("status"), con = r.optString("conclusion");
            if (!st.equals("completed") || con.equals("success")) return true;
        }
        return false;
    }

    static int dispatch(String token) throws Exception {
        HttpURLConnection h = (HttpURLConnection) new URL(API + "/dispatches").openConnection();
        h.setConnectTimeout(10000); h.setReadTimeout(15000);
        h.setRequestMethod("POST"); h.setDoOutput(true);
        h.setRequestProperty("Accept", "application/vnd.github+json");
        h.setRequestProperty("Authorization", "Bearer " + token);
        h.setRequestProperty("Content-Type", "application/json");
        try (OutputStream o = h.getOutputStream()) { o.write("{\"ref\":\"main\"}".getBytes(StandardCharsets.UTF_8)); }
        return h.getResponseCode();
    }

    /** 토큰 확인: 이 저장소를 볼 수 있는지 (실행은 하지 않음) */
    static int verify(String token) throws Exception {
        HttpURLConnection h = (HttpURLConnection) new URL(API).openConnection();
        h.setConnectTimeout(10000); h.setReadTimeout(15000);
        h.setRequestProperty("Accept", "application/vnd.github+json");
        h.setRequestProperty("Authorization", "Bearer " + token);
        return h.getResponseCode();
    }

    static void alert(Context c, String title, String text, String url) {
        NotificationManager nm = (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);
        Notification.Builder b;
        if (Build.VERSION.SDK_INT >= 26) {
            nm.createNotificationChannel(new NotificationChannel("guard", "계산 지연 알림", NotificationManager.IMPORTANCE_HIGH));
            b = new Notification.Builder(c, "guard");
        } else b = new Notification.Builder(c);
        Intent open = url != null ? new Intent(Intent.ACTION_VIEW, Uri.parse(url))
                : new Intent(c, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP);
        b.setSmallIcon(android.R.drawable.ic_dialog_alert).setContentTitle(title).setContentText(text)
                .setStyle(new Notification.BigTextStyle().bigText(text)).setAutoCancel(true)
                .setContentIntent(PendingIntent.getActivity(c, 3, open, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT));
        try { nm.notify(4242, b.build()); } catch (SecurityException ignored) {}
    }
}
