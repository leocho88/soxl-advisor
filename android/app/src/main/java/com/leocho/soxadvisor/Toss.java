package com.leocho.soxadvisor;

import android.content.Context;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.Locale;
import org.json.JSONArray;
import org.json.JSONObject;
import org.json.JSONTokener;

/** 토스증권 Open API 최소 클라이언트. https://openapi.tossinvest.com */
final class Toss {
    static final String BASE = "https://openapi.tossinvest.com";
    private static long lastCall = 0;

    static final class Err extends Exception {
        final String code;
        Err(String code, String msg) { super(msg); this.code = code == null ? "" : code; }
        String friendly() {
            switch (code) {
                case "invalid-token": case "expired-token": case "invalid-client": case "unauthorized":
                    return "키가 맞지 않아요. 토스증권에서 발급한 키를 다시 확인해 주세요";
                case "insufficient-buying-power": return "주문 가능 금액이 부족해요";
                case "order-hours-closed": return "토스가 지금 시간에는 이 주문을 받지 않아요";
                case "rate-limit-exceeded": return "요청이 너무 잦아요. 잠시 뒤 다시 해 주세요";
                default: return getMessage() == null || getMessage().isEmpty() ? "토스 응답 오류 (" + code + ")" : getMessage();
            }
        }
    }

    private final Context ctx;
    Toss(Context c) { ctx = c.getApplicationContext(); }

    // 계좌 API는 초당 1회 제한 → 모든 호출 사이 1.1초 간격
    private static synchronized void throttle() {
        long w = lastCall + 1100 - System.currentTimeMillis();
        if (w > 0) try { Thread.sleep(w); } catch (InterruptedException ignored) {}
        lastCall = System.currentTimeMillis();
    }

    static String readAll(InputStream in) throws Exception {
        if (in == null) return "";
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        int n;
        while ((n = in.read(buf)) > 0) b.write(buf, 0, n);
        in.close();
        return b.toString("UTF-8");
    }

    private String token(boolean force) throws Exception {
        String t = Sec.get(ctx, "tok"), exp = Sec.get(ctx, "tokExp");
        if (!force && t != null && exp != null && Long.parseLong(exp) > System.currentTimeMillis() + 60_000) return t;
        String id = Sec.get(ctx, "id"), sec = Sec.get(ctx, "secret");
        if (id == null || sec == null) throw new Err("no-keys", "토스증권 키가 없어요");
        throttle();
        HttpURLConnection c = (HttpURLConnection) new URL(BASE + "/oauth2/token").openConnection();
        c.setConnectTimeout(10000); c.setReadTimeout(15000);
        c.setRequestMethod("POST"); c.setDoOutput(true);
        c.setRequestProperty("Content-Type", "application/x-www-form-urlencoded");
        String body = "grant_type=client_credentials&client_id=" + URLEncoder.encode(id, "UTF-8")
                + "&client_secret=" + URLEncoder.encode(sec, "UTF-8");
        try (OutputStream o = c.getOutputStream()) { o.write(body.getBytes(StandardCharsets.UTF_8)); }
        int code = c.getResponseCode();
        String s = readAll(code < 400 ? c.getInputStream() : c.getErrorStream());
        if (code >= 400) throw parseErr(s, code);
        JSONObject j = new JSONObject(s);
        if (j.has("result") && j.opt("result") instanceof JSONObject) j = j.getJSONObject("result");
        t = j.getString("access_token");
        long ttl = j.optLong("expires_in", 3600);
        Sec.put(ctx, "tok", t);
        Sec.put(ctx, "tokExp", String.valueOf(System.currentTimeMillis() + ttl * 1000));
        return t;
    }

    private static Err parseErr(String s, int http) {
        try {
            JSONObject j = new JSONObject(s);
            JSONObject e = j.optJSONObject("error");
            if (e != null) return new Err(e.optString("code"), e.optString("message"));
            if (j.has("error")) return new Err(j.optString("error"), j.optString("error_description"));
        } catch (Exception ignored) {}
        return new Err("http-" + http, "토스 응답 오류 (HTTP " + http + ")");
    }

    /** result 안의 값을 돌려줌 (JSONObject 또는 JSONArray) */
    Object call(String method, String path, JSONObject body, boolean acct) throws Exception {
        for (int attempt = 0; ; attempt++) {
            String tok = token(attempt > 0);
            throttle();
            HttpURLConnection c = (HttpURLConnection) new URL(BASE + path).openConnection();
            c.setConnectTimeout(10000); c.setReadTimeout(15000);
            c.setRequestMethod(method);
            c.setRequestProperty("Authorization", "Bearer " + tok);
            c.setRequestProperty("Accept", "application/json");
            if (acct) c.setRequestProperty("X-Tossinvest-Account", accountSeq());
            if (body != null) {
                c.setDoOutput(true);
                c.setRequestProperty("Content-Type", "application/json");
                try (OutputStream o = c.getOutputStream()) { o.write(body.toString().getBytes(StandardCharsets.UTF_8)); }
            }
            int code = c.getResponseCode();
            String s = readAll(code < 400 ? c.getInputStream() : c.getErrorStream());
            if (code >= 400) {
                Err e = parseErr(s, code);
                if (attempt == 0 && (code == 401 || e.code.contains("token"))) continue;   // 토큰 갱신 후 1회 재시도
                throw e;
            }
            if (s.isEmpty()) return new JSONObject();
            Object v = new JSONTokener(s).nextValue();
            if (v instanceof JSONObject && ((JSONObject) v).has("result")) return ((JSONObject) v).get("result");
            return v;
        }
    }

    /** 계좌 목록. [{accountNo, accountSeq, accountType}] */
    JSONArray accounts() throws Exception {
        Object r = call("GET", "/api/v1/accounts", null, false);
        if (r instanceof JSONArray) return (JSONArray) r;
        JSONObject o = (JSONObject) r;
        for (String k : new String[]{"accounts", "items"}) if (o.optJSONArray(k) != null) return o.getJSONArray(k);
        return new JSONArray().put(o);
    }

    String accountSeq() throws Exception {
        String a = Sec.get(ctx, "acct");
        if (a != null) return a;
        JSONArray l = accounts();
        if (l.length() == 0) throw new Err("no-account", "토스증권 계좌를 찾지 못했어요");
        JSONObject x = l.getJSONObject(0);
        setAccount(x);
        return Sec.get(ctx, "acct");
    }

    void setAccount(JSONObject x) {
        Sec.put(ctx, "acct", x.optString("accountSeq"));
        Sec.put(ctx, "acctMask", mask(x.optString("accountNo")) + " " + x.optString("accountType"));
    }

    static String mask(String no) {
        if (no == null || no.length() < 4) return "****";
        return "****" + no.substring(no.length() - 4);
    }

    JSONArray holdings() throws Exception {
        Object r = call("GET", "/api/v1/holdings", null, true);
        if (r instanceof JSONArray) return (JSONArray) r;
        JSONArray a = ((JSONObject) r).optJSONArray("items");
        return a == null ? new JSONArray() : a;
    }

    double lastPrice(String sym) throws Exception {
        Object r = call("GET", "/api/v1/prices?symbols=" + sym, null, false);
        JSONArray a = r instanceof JSONArray ? (JSONArray) r : ((JSONObject) r).optJSONArray("items");
        if (a != null) for (int i = 0; i < a.length(); i++) {
            JSONObject x = a.getJSONObject(i);
            if (sym.equalsIgnoreCase(x.optString("symbol"))) return Double.parseDouble(x.getString("lastPrice"));
        }
        if (r instanceof JSONObject && ((JSONObject) r).has("lastPrice")) return Double.parseDouble(((JSONObject) r).getString("lastPrice"));
        throw new Err("no-price", sym + " 현재가를 받지 못했어요");
    }

    /** 최근 체결(최대 50건, 최신순 추정). 필드: price, volume, timestamp */
    JSONArray trades(String sym) throws Exception {
        Object r = call("GET", "/api/v1/trades?symbol=" + sym + "&count=50", null, false);
        if (r instanceof JSONArray) return (JSONArray) r;
        JSONObject o = (JSONObject) r;
        for (String k : new String[]{"trades", "items"}) { JSONArray a = o.optJSONArray(k); if (a != null) return a; }
        return new JSONArray();
    }

    /** 시세 원본(여러 종목, 쉼표 구분). 응답 항목 그대로 돌려줌 — 주간거래 기록용 */
    JSONArray pricesRaw(String csv) throws Exception {
        Object r = call("GET", "/api/v1/prices?symbols=" + csv, null, false);
        if (r instanceof JSONArray) return (JSONArray) r;
        JSONObject o = (JSONObject) r;
        JSONArray a = o.optJSONArray("items");
        if (a != null) return a;
        JSONArray one = new JSONArray(); one.put(o); return one;
    }

    double usdKrw() throws Exception {
        Object r = call("GET", "/api/v1/exchange-rate", null, false);
        JSONObject o = r instanceof JSONArray ? ((JSONArray) r).getJSONObject(0) : (JSONObject) r;
        return Double.parseDouble(o.optString("rate", o.optString("midRate")));
    }

    static String px(double p) { return String.format(Locale.US, "%.2f", p); }

    /** 지정가 주문. 주문번호 반환 */
    String order(String sym, String side, double price, long qty, String clientId) throws Exception {
        JSONObject b = new JSONObject();
        b.put("symbol", sym); b.put("side", side); b.put("orderType", "LIMIT");
        b.put("price", px(price)); b.put("quantity", String.valueOf(qty));
        b.put("timeInForce", "DAY");
        if (clientId != null) b.put("clientOrderId", clientId);
        Object r = call("POST", "/api/v1/orders", b, true);
        JSONObject o = (JSONObject) r;
        return o.optString("orderId", o.optString("id"));
    }

    JSONObject orderDetail(String id) throws Exception { return (JSONObject) call("GET", "/api/v1/orders/" + id, null, true); }

    void cancel(String id) throws Exception { call("POST", "/api/v1/orders/" + id + "/cancel", new JSONObject(), true); }

    static double filledQty(JSONObject o) {
        JSONObject e = o.optJSONObject("execution");
        String v = e != null ? e.optString("filledQuantity", "0") : o.optString("filledQuantity", "0");
        try { return Double.parseDouble(v); } catch (Exception x) { return 0; }
    }

    static double filledPrice(JSONObject o) {
        JSONObject e = o.optJSONObject("execution");
        String v = e != null ? e.optString("averageFilledPrice", "0") : o.optString("averageFilledPrice", "0");
        try { return Double.parseDouble(v); } catch (Exception x) { return 0; }
    }

    static boolean isOpen(JSONObject o) {
        String s = o.optString("status").toUpperCase(Locale.US);
        return !(s.contains("FILLED") && !s.contains("PARTIAL")) && !s.contains("CANCEL") && !s.contains("REJECT") && !s.contains("EXPIRE");
    }
}
