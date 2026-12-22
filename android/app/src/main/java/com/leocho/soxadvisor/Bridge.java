package com.leocho.soxadvisor;

import android.Manifest;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import android.text.InputType;
import android.view.ViewGroup;
import android.webkit.JavascriptInterface;
import android.webkit.WebView;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.Switch;
import android.widget.TextView;
import java.util.Locale;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * 웹 화면 ↔ 앱 연결 (window.TossBridge). 키는 웹으로 절대 넘기지 않음.
 * 주문·자동매매 켜기는 항상 앱 자체 확인 창을 거침 → 웹 화면만으로는 주문이 나갈 수 없음.
 */
final class Bridge {
    private final MainActivity act;
    private final WebView web;
    volatile boolean allowed = false;   // HOME 주소의 페이지일 때만 true

    Bridge(MainActivity a, WebView w) { act = a; web = w; }

    private void emit(String kind, JSONObject o) {
        String js = "window.tossEvt&&tossEvt(" + JSONObject.quote(kind) + "," + o + ")";
        web.post(() -> web.evaluateJavascript(js, null));
    }

    private JSONObject ok(boolean ok, String msg) {
        JSONObject o = new JSONObject();
        try { o.put("ok", ok); o.put("msg", msg); } catch (Exception ignored) {}
        return o;
    }

    private void bg(String kind, Task t) {
        new Thread(() -> {
            try { t.run(); }
            catch (Toss.Err e) { emit(kind, ok(false, e.friendly())); }
            catch (Exception e) { emit(kind, ok(false, "연결 실패: " + (e.getMessage() == null ? e.toString() : e.getMessage()))); }
        }).start();
    }
    interface Task { void run() throws Exception; }

    private int dp(int v) { return Math.round(v * act.getResources().getDisplayMetrics().density); }

    private LinearLayout box() {
        LinearLayout l = new LinearLayout(act);
        l.setOrientation(LinearLayout.VERTICAL);
        l.setPadding(dp(22), dp(8), dp(22), 0);
        return l;
    }

    private EditText field(LinearLayout l, String label, String val, int type) {
        TextView t = new TextView(act);
        t.setText(label); t.setPadding(0, dp(12), 0, 0);
        l.addView(t);
        EditText e = new EditText(act);
        e.setInputType(type); e.setSingleLine(true);
        if (val != null) e.setText(val);
        l.addView(e, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        return e;
    }

    private Switch sw(LinearLayout l, String label, boolean on) {
        Switch s = new Switch(act);
        s.setText(label); s.setChecked(on); s.setPadding(0, dp(12), 0, dp(4));
        l.addView(s);
        return s;
    }

    private void note(LinearLayout l, String s) {
        TextView t = new TextView(act);
        t.setText(s); t.setTextSize(13); t.setAlpha(0.7f); t.setPadding(0, dp(10), 0, 0);
        l.addView(t);
    }

    // ---------------- 상태 ----------------
    @JavascriptInterface
    public String info() {
        JSONObject o = new JSONObject();
        if (!allowed) return o.toString();
        try {
            SharedPreferences p = Auto.sp(act);
            o.put("keys", Sec.hasKeys(act));
            o.put("acct", Sec.get(act, "acctMask"));
            o.put("set", Auto.settings(act));
            o.put("next", p.getString("next", ""));
            o.put("notify", p.getBoolean("notify", false));
            o.put("dryDone", p.getInt("dryDone", 0));
            o.put("dryNeeded", Auto.DRY_NEEDED);
            o.put("streak", p.getInt("streak", 0));
            o.put("exact", Auto.exactOk(act));
            o.put("log", new JSONArray(p.getString("log", "[]")));
            o.put("trades", new JSONArray(p.getString("trades", "[]")));
            o.put("pos", Auto.pos(act));
            o.put("daylog", DayLog.info(act));
            o.put("guard", Guard.on(act));
            o.put("gh", Guard.hasToken(act));
        } catch (Exception ignored) {}
        return o.toString();
    }

    // ---------------- 키 입력 ----------------
    @JavascriptInterface
    public void setup() {
        if (!allowed) return;
        act.runOnUiThread(() -> {
            LinearLayout l = box();
            note(l, "토스증권 PC 웹(WTS) → 설정 → Open API에서 발급한 값을 넣으세요. 이 폰 안에만 암호화돼 저장되고, 웹 화면이나 서버로는 보내지 않아요.");
            int pw = InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD;
            EditText id = field(l, "Client ID", null, InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
            EditText sec = field(l, "Client Secret", null, pw);
            new AlertDialog.Builder(act).setTitle("토스증권 연결").setView(l)
                    .setNegativeButton("취소", null)
                    .setPositiveButton("연결", (d, w) -> {
                        String a = id.getText().toString().trim(), b = sec.getText().toString().trim();
                        if (a.isEmpty() || b.isEmpty()) { emit("setup", ok(false, "두 칸을 모두 넣어 주세요")); return; }
                        Sec.put(act, "id", a); Sec.put(act, "secret", b);
                        Sec.put(act, "tok", null); Sec.put(act, "tokExp", null); Sec.put(act, "acct", null); Sec.put(act, "acctMask", null);
                        test();
                    }).show();
        });
    }

    // ---------------- 계산 지연 대비(GitHub 토큰) ----------------
    @JavascriptInterface
    public void ghSetup() {
        if (!allowed) return;
        act.runOnUiThread(() -> {
            LinearLayout l = box();
            note(l, "평일 19:58·23:08에 새 추천 계산이 안 올라와 있으면, 이 폰이 GitHub에서 계산을 직접 시작해요.\n\n"
                    + "GitHub → Settings → Developer settings → Fine-grained tokens → Generate new token\n"
                    + "· Repository access: Only select repositories → soxl-advisor\n"
                    + "· Permissions → Actions: Read and write\n"
                    + "· Expiration: 1년\n\n토큰은 이 폰 안에만 암호화해 저장하고, 웹 화면·저장소에는 올리지 않아요. 채팅으로 보내지 마세요.");
            EditText t = field(l, "토큰 (github_pat_로 시작)", null, InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
            AlertDialog.Builder b = new AlertDialog.Builder(act).setTitle("계산 지연 대비").setView(l)
                    .setNegativeButton("취소", null)
                    .setPositiveButton("저장", (d, w) -> {
                        String v = t.getText().toString().trim();
                        if (v.isEmpty()) { emit("auto", ok(false, "토큰을 넣어 주세요")); return; }
                        bg("auto", () -> {
                            int code = Guard.verify(v);
                            if (code != 200) { emit("auto", ok(false, "토큰을 확인하지 못했어요 (HTTP " + code + ")")); return; }
                            Sec.put(act, "gh", v);
                            Auto.sp(act).edit().putBoolean("guard", true).apply();
                            Auto.schedule(act);
                            emit("auto", ok(true, "저장했어요. 계산이 늦으면 폰이 직접 시작해요"));
                        });
                        askPermissions();
                    });
            if (Guard.hasToken(act)) b.setNeutralButton("토큰 지우기", (d, w) -> { Sec.put(act, "gh", null); emit("auto", ok(true, "토큰을 지웠어요. 늦으면 알림만 보내요")); });
            b.show();
        });
    }

    @JavascriptInterface
    public void guardToggle() {
        if (!allowed) return;
        SharedPreferences p = Auto.sp(act);
        boolean on = Guard.on(act);
        p.edit().putBoolean("guard", !on).apply();
        Auto.schedule(act);
        if (!on) act.runOnUiThread(this::askPermissions);
        emit("auto", ok(true, on ? "계산 지연 점검을 껐어요" : "계산 지연 점검을 켰어요"));
    }

    /** 토큰 발급 + 계좌 조회. 계좌가 여러 개면 고르게 함 */
    @JavascriptInterface
    public void test() {
        if (!allowed) return;
        bg("setup", () -> {
            Toss api = new Toss(act);
            JSONArray l = api.accounts();
            if (l.length() == 0) { emit("setup", ok(false, "토스증권 계좌를 찾지 못했어요")); return; }
            if (l.length() == 1) { api.setAccount(l.getJSONObject(0)); emit("setup", ok(true, "연결됐어요 · 계좌 " + Sec.get(act, "acctMask"))); return; }
            String[] names = new String[l.length()];
            for (int i = 0; i < l.length(); i++) names[i] = Toss.mask(l.getJSONObject(i).optString("accountNo")) + " " + l.getJSONObject(i).optString("accountType");
            act.runOnUiThread(() -> new AlertDialog.Builder(act).setTitle("미국 주식을 사고팔 계좌")
                    .setItems(names, (d, w) -> {
                        try { api.setAccount(l.getJSONObject(w)); } catch (Exception ignored) {}
                        emit("setup", ok(true, "연결됐어요 · 계좌 " + Sec.get(act, "acctMask")));
                    }).show());
        });
    }

    @JavascriptInterface
    public void forget() {
        if (!allowed) return;
        act.runOnUiThread(() -> new AlertDialog.Builder(act).setTitle("연결 해제")
                .setMessage("이 폰에 저장된 토스증권 키를 지우고 자동매매도 꺼요.")
                .setNegativeButton("취소", null)
                .setPositiveButton("해제", (d, w) -> {
                    String gh = Sec.get(act, "gh");   // 계산 지연 대비 토큰은 토스와 무관하니 유지
                    Sec.clear(act);
                    if (gh != null) Sec.put(act, "gh", gh);
                    Auto.sp(act).edit().putBoolean("on", false).apply();
                    Auto.schedule(act);
                    emit("setup", ok(true, "연결을 해제했어요"));
                }).show());
    }

    // ---------------- 잔고 ----------------
    @JavascriptInterface
    public void holdings() {
        if (!allowed) return;
        bg("holdings", () -> {
            JSONArray h = new Toss(act).holdings();
            JSONArray out = new JSONArray();
            for (int i = 0; i < h.length(); i++) {
                JSONObject x = h.getJSONObject(i), y = new JSONObject();
                String s = x.optString("symbol").toUpperCase(Locale.US);
                if (!s.equals("SOXL") && !s.equals("SOXS")) continue;
                y.put("symbol", s);
                y.put("qty", x.optString("quantity"));
                y.put("avg", x.optString("averagePurchasePrice"));
                y.put("last", x.optString("lastPrice"));
                out.put(y);
            }
            JSONObject r = ok(true, out.length() == 0 ? "SOXL·SOXS 보유가 없어요" : "잔고를 불러왔어요");
            r.put("items", out);
            emit("holdings", r);
        });
    }

    // ---------------- 확인 후 주문 ----------------
    @JavascriptInterface
    public void order(String sym, String side, String price, String qty) {
        if (!allowed) return;
        if (!("SOXL".equals(sym) || "SOXS".equals(sym)) || !("BUY".equals(side) || "SELL".equals(side))) return;
        act.runOnUiThread(() -> {
            LinearLayout l = box();
            EditText p = field(l, "지정가 ($)", price, InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_DECIMAL);
            EditText q = field(l, "수량 (주)", qty, InputType.TYPE_CLASS_NUMBER);
            note(l, "토스증권 계좌 " + Sec.get(act, "acctMask") + "로 실제 주문이 나가요. 당일 유효 지정가예요.");
            String verb = side.equals("BUY") ? "매수" : "매도";
            new AlertDialog.Builder(act).setTitle(sym + " " + verb + " 주문").setView(l)
                    .setNegativeButton("취소", null)
                    .setPositiveButton(verb + " 주문", (d, w) -> {
                        double pr; long qn;
                        try { pr = Double.parseDouble(p.getText().toString()); qn = Long.parseLong(q.getText().toString()); }
                        catch (Exception e) { emit("order", ok(false, "가격과 수량을 확인해 주세요")); return; }
                        if (pr <= 0 || qn <= 0) { emit("order", ok(false, "가격과 수량을 확인해 주세요")); return; }
                        bg("order", () -> {
                            String id = new Toss(act).order(sym, side, pr, qn, null);
                            Auto.log(act, "직접 주문: " + sym + " " + qn + "주 $" + Toss.px(pr) + " " + verb);
                            emit("order", ok(true, verb + " 주문을 넣었어요 (" + sym + " " + qn + "주 $" + Toss.px(pr) + "). 체결은 토스 앱에서 확인하세요"));
                        });
                    }).show();
        });
    }

    // ---------------- 자동매매 설정 ----------------
    @JavascriptInterface
    public void autoSettings() {
        if (!allowed) return;
        act.runOnUiThread(() -> {
            SharedPreferences p = Auto.sp(act);
            LinearLayout l = box();
            Switch on = sw(l, "자동매매 켜기 (20:30 방식)", p.getBoolean("on", false));
            Switch dry = sw(l, "모의 실행 (실제 주문 없이 알림만)", p.getBoolean("dry", true));
            Switch strong = sw(l, "강한 신호(★)일 때만 사기", p.getBoolean("strong", false));
            EditText amt = field(l, "1회 매수 금액 (달러, 최대)", String.valueOf(Auto.amtUsd(act)), InputType.TYPE_CLASS_NUMBER);
            EditText mst = field(l, "연속 손실 몇 번이면 자동 중단", String.valueOf(p.getInt("maxStreak", 5)), InputType.TYPE_CLASS_NUMBER);
            EditText mls = field(l, "한 번 손실이 몇 달러 넘으면 자동 중단", String.valueOf(Auto.maxLossUsd(act)), InputType.TYPE_CLASS_NUMBER);
            int dd = p.getInt("dryDone", 0);
            note(l, dd >= Auto.DRY_NEEDED ? "모의 매매 " + dd + "번 완료 · 실제 주문을 켤 수 있어요"
                    : "실제 주문은 모의 매매를 " + Auto.DRY_NEEDED + "번 끝까지 마친 뒤 켤 수 있어요 (지금 " + dd + "번)");
            note(l, "평일 20:31에 신호대로 지정가(현재가 +0.5%) 매수, 다음날 08:01에 자동매매로 산 수량만 지정가(−0.5%) 매도해요. 관망 날은 쉬어요. 하루 1번만 사고, 물타기는 하지 않아요. 폰이 꺼져 있거나 인터넷이 끊기면 실행되지 않아요.");
            new AlertDialog.Builder(act).setTitle("자동매매 설정").setView(l)
                    .setNegativeButton("취소", null)
                    .setPositiveButton("저장", (d, w) -> {
                        int a;
                        try { a = Integer.parseInt(amt.getText().toString().trim()); } catch (Exception e) { a = -1; }
                        if (a < 10 || a > 1000000) { emit("auto", ok(false, "금액은 $10 이상으로 넣어 주세요")); return; }
                        int ms, ml;
                        try { ms = Integer.parseInt(mst.getText().toString().trim()); ml = Integer.parseInt(mls.getText().toString().trim()); } catch (Exception e) { ms = -1; ml = -1; }
                        if (ms < 1 || ms > 20 || ml < 1) { emit("auto", ok(false, "중단 기준을 확인해 주세요 (연속 손실 1~20번, 손실 $1 이상)")); return; }
                        boolean wantLive = on.isChecked() && !dry.isChecked();
                        if (wantLive && p.getInt("dryDone", 0) < Auto.DRY_NEEDED) { emit("auto", ok(false, "모의 매매를 " + Auto.DRY_NEEDED + "번 마친 뒤 실제 주문을 켤 수 있어요 (지금 " + p.getInt("dryDone", 0) + "번)")); return; }
                        int fms = ms, fml = ml;
                        if (wantLive && !Sec.hasKeys(act)) { emit("auto", ok(false, "실제 주문은 토스증권 연결 후에 켤 수 있어요")); return; }
                        int fa = a;
                        Runnable save = () -> {
                            p.edit().putBoolean("on", on.isChecked()).putBoolean("dry", dry.isChecked())
                                    .putBoolean("strong", strong.isChecked()).putInt("amtUsd", fa)
                                    .putInt("maxStreak", fms).putInt("maxLossUsd", fml).putInt("streak", 0).apply();
                            Auto.schedule(act);
                            Auto.log(act, on.isChecked() ? "자동매매 켬 (" + (dry.isChecked() ? "모의" : "실제 주문") + ", 1회 $" + fa + ")" : "자동매매 끔");
                            if (on.isChecked()) askPermissions();
                            emit("auto", ok(true, on.isChecked() ? (dry.isChecked() ? "모의 자동매매를 켰어요" : "실제 자동매매를 켰어요") : "자동매매를 껐어요"));
                        };
                        if (wantLive && (p.getBoolean("dry", true) || !p.getBoolean("on", false))) {
                            new AlertDialog.Builder(act).setTitle("실제 주문을 켤까요?")
                                    .setMessage("매일 밤 최대 $" + fa + "어치를 토스증권 계좌 " + Sec.get(act, "acctMask") + "로 자동 주문해요. 손실이 날 수 있고, 이 신호의 과거 적중률은 50%대예요. 언제든 여기서 끌 수 있어요.")
                                    .setNegativeButton("취소", null)
                                    .setPositiveButton("실제 주문 켜기", (d2, w2) -> save.run()).show();
                        } else save.run();
                    }).show();
        });
    }

    private void askPermissions() {
        if (Build.VERSION.SDK_INT >= 33 && act.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != android.content.pm.PackageManager.PERMISSION_GRANTED)
            act.requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 7);
        if (!Auto.exactOk(act)) {
            new AlertDialog.Builder(act).setTitle("정확한 시각 실행 허용")
                    .setMessage("20:31·08:01에 맞춰 실행하려면 '알람 및 리마인더' 권한이 필요해요. 허용하지 않으면 몇 분 늦게 실행될 수 있어요.")
                    .setNegativeButton("나중에", null)
                    .setPositiveButton("허용하러 가기", (d, w) -> {
                        try { act.startActivity(new Intent(Settings.ACTION_REQUEST_SCHEDULE_EXACT_ALARM, Uri.parse("package:" + act.getPackageName()))); } catch (Exception ignored) {}
                    }).show();
        }
    }

    /** 저녁 신호 확정 알림 켜기/끄기 (평일 19:52, 늦으면 20:25까지 다시 확인) */
    @JavascriptInterface
    public void notifyToggle() {
        if (!allowed) return;
        act.runOnUiThread(() -> {
            SharedPreferences p = Auto.sp(act);
            boolean on = p.getBoolean("notify", false);
            new AlertDialog.Builder(act).setTitle(on ? "신호 알림 끄기" : "신호 알림 켜기")
                    .setMessage(on ? "저녁 신호 알림을 끌까요?" : "평일 저녁 7시 50분쯤 20:30 신호가 확정되면 알림으로 알려 드려요. 자동매매와는 따로 동작해요.")
                    .setNegativeButton("취소", null)
                    .setPositiveButton(on ? "끄기" : "켜기", (d, w) -> {
                        p.edit().putBoolean("notify", !on).apply();
                        Auto.schedule(act);
                        if (!on) askPermissions();
                        emit("auto", ok(true, on ? "신호 알림을 껐어요" : "신호 알림을 켰어요"));
                    }).show();
        });
    }

    /** 지금 오늘 밤 매수 점검을 모의로 실행 (실제 주문 없음) */
    @JavascriptInterface
    public void dryRun() {
        if (!allowed) return;
        new Thread(() -> {
            Auto.run(act, "B", true);
            emit("auto", ok(true, "점검을 마쳤어요. 아래 기록을 보세요"));
        }).start();
    }

    // ---------------- 주간거래 시세 기록 (주문 없음) ----------------
    @JavascriptInterface
    public void dayLogToggle() {
        if (!allowed) return;
        act.runOnUiThread(() -> {
            SharedPreferences p = Auto.sp(act);
            boolean on = p.getBoolean("daylog", false);
            new AlertDialog.Builder(act).setTitle(on ? "주간거래 기록 끄기" : "주간거래 기록 켜기")
                    .setMessage(on ? "주간거래 시세 기록을 멈출까요? 모은 기록은 남아 있어요."
                            : "평일 10:03 · 10:30 · 13:00에 후보 종목 약 35개의 토스 시세를 이 폰에만 기록해요. 주문은 절대 내지 않아요.")
                    .setNegativeButton("취소", null)
                    .setPositiveButton(on ? "끄기" : "켜기", (d, w) -> {
                        p.edit().putBoolean("daylog", !on).apply();
                        Auto.schedule(act);
                        if (!on) askPermissions();
                        emit("daylog", ok(true, on ? "주간거래 기록을 껐어요" : "주간거래 기록을 켰어요"));
                    }).show();
        });
    }

    /** 지금 한 번 기록해 보기 (후보가 오늘 것일 때만 저장) */
    @JavascriptInterface
    public void dayLogNow() {
        if (!allowed) return;
        bg("daylog", () -> {
            Auto.run(act, "DX", true);
            emit("daylog", ok(true, "기록을 시도했어요. 아래 기록을 보세요"));
        });
    }

    /** 모은 기록을 공유 창으로 내보내기 (메모·메일·카톡 나에게 등) */
    @JavascriptInterface
    public void dayLogShare() {
        if (!allowed) return;
        bg("daylog", () -> {
            String all = DayLog.read(act);
            SharedPreferences p = Auto.sp(act);
            int from = Math.min(p.getInt("dlShared", 0), all.length());
            if (from >= all.length()) from = 0;              // 다 보냈으면 처음부터 다시
            int end = Math.min(all.length(), from + 300_000);
            if (end < all.length()) { int nl = all.lastIndexOf('\n', end); if (nl > from) end = nl + 1; }
            String txt = all.substring(from, end);
            if (txt.isEmpty()) { emit("daylog", ok(false, "아직 기록이 없어요")); return; }
            p.edit().putInt("dlShared", end).apply();
            final boolean more = end < all.length();
            if (more) emit("daylog", ok(true, "기록이 커서 나눠 보내요. 한 번 더 누르면 다음 부분이에요"));
            act.runOnUiThread(() -> {
                Intent i = new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, txt)
                        .putExtra(Intent.EXTRA_SUBJECT, "daylog.jsonl");
                act.startActivity(Intent.createChooser(i, "주간거래 기록 내보내기"));
            });
        });
    }

    // ---------------- 24시간 차트 ----------------
    /** 야후 5분봉(프리·정규·애프터, 지연)과 토스 현재가(키가 있으면, 주간거래 포함)를 받아 화면에 넘김. 주문과 무관. */
    @JavascriptInterface
    public void chart(boolean withYahoo) {
        if (!allowed) return;
        bg("chart", () -> {
            JSONObject r = ok(true, "");
            if (withYahoo) {
                try {
                    java.net.HttpURLConnection h = (java.net.HttpURLConnection) new java.net.URL(
                        "https://query1.finance.yahoo.com/v8/finance/chart/SOXL?interval=5m&range=5d&includePrePost=true&t="
                        + System.currentTimeMillis()).openConnection();
                    h.setConnectTimeout(10000); h.setReadTimeout(15000); h.setUseCaches(false);
                    h.setRequestProperty("User-Agent", "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/124 Mobile Safari/537.36");
                    if (h.getResponseCode() != 200) throw new Exception("HTTP " + h.getResponseCode());
                    JSONObject res = new JSONObject(Toss.readAll(h.getInputStream()))
                        .getJSONObject("chart").getJSONArray("result").getJSONObject(0);
                    JSONArray ts = res.optJSONArray("timestamp");
                    JSONArray cl = res.getJSONObject("indicators").getJSONArray("quote").getJSONObject(0).optJSONArray("close");
                    JSONArray t = new JSONArray(), c = new JSONArray();
                    if (ts != null && cl != null) for (int i = 0; i < ts.length(); i++) {
                        if (cl.isNull(i)) continue;
                        t.put(ts.getLong(i)); c.put(Math.round(cl.getDouble(i) * 1000) / 1000.0);
                    }
                    JSONObject y = new JSONObject();
                    y.put("t", t); y.put("c", c); y.put("src", "yahoo");
                    r.put("yahoo", y);
                } catch (Exception e) { r.put("yerr", "야후 시세 실패: " + e.getMessage()); }
            }
            if (Sec.hasKeys(act)) {
                try {
                    JSONArray a = new Toss(act).pricesRaw("SOXL");
                    for (int i = 0; i < a.length(); i++) {
                        JSONObject x = a.getJSONObject(i);
                        if (!x.has("lastPrice")) continue;
                        JSONObject tp = new JSONObject();
                        tp.put("p", Double.parseDouble(x.getString("lastPrice")));
                        tp.put("at", System.currentTimeMillis() / 1000);
                        // 응답에 시각·세션 필드가 있으면 같이 넘김(필드명 미확인 → 있는 것만)
                        for (String k : new String[]{"tradedAt", "timestamp", "updatedAt", "marketSession", "session", "tradingSession"})
                            if (x.has(k)) tp.put(k, x.get(k));
                        r.put("toss", tp);
                        break;
                    }
                } catch (Exception e) { r.put("terr", "토스 현재가 실패: " + e.getMessage()); }
                // 최근 체결 50건: 화면을 막 열었을 때 직전 몇 분~몇십 분을 채움
                try {
                    JSONArray tr = new Toss(act).trades("SOXL"), out = new JSONArray();
                    for (int i = 0; i < tr.length(); i++) {
                        JSONObject x = tr.getJSONObject(i);
                        JSONArray p = new JSONArray();
                        p.put(x.opt("timestamp")); p.put(x.optString("price"));
                        out.put(p);
                    }
                    r.put("trades", out);
                } catch (Exception ignored) {}
            }
            r.put("rec", PxLog.read(act));
            r.put("pxlog", Auto.sp(act).getBoolean("pxlog", true));
            emit("chart", r);
        });
    }

    /** 주간거래 가격 자동 기록 켜기/끄기 (주문 없음) */
    @JavascriptInterface
    public void pxlogToggle() {
        if (!allowed) return;
        boolean on = !Auto.sp(act).getBoolean("pxlog", true);
        Auto.sp(act).edit().putBoolean("pxlog", on).apply();
        Auto.schedule(act);
        emit("pxlog", ok(true, on ? "데이마켓 동안 30초마다 기록해요 (알림 표시)" : "주간거래 가격 기록을 껐어요"));
    }

    /** 토스 현재가 한 종목 (매도 지정가 안내용). 주문과 무관. */
    @JavascriptInterface
    public void price(String sym) {
        if (!allowed || !Sec.hasKeys(act)) return;
        final String s = sym == null ? "" : sym.toUpperCase(Locale.US);
        if (!s.equals("SOXL") && !s.equals("SOXS")) return;
        new Thread(() -> {
            JSONObject r = new JSONObject();
            try {
                r.put("sym", s);
                r.put("p", new Toss(act).lastPrice(s));
                r.put("at", System.currentTimeMillis() / 1000);
            } catch (Exception e) { try { r.put("err", true); } catch (Exception ignored) {} }
            emit("price", r);
        }).start();
    }

    /** 참고 뉴스 새로 받기 (키 불필요, 주문과 무관) */
    @JavascriptInterface
    public void news() {
        if (!allowed) return;
        new Thread(() -> {
            JSONObject r = new JSONObject();
            try { r.put("items", NewsFeed.fetch()); } catch (Exception ignored) {}
            emit("news", r);
        }).start();
    }
}
