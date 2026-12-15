package com.leocho.soxadvisor;

import android.util.Xml;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.text.SimpleDateFormat;
import java.util.Locale;
import org.json.JSONArray;
import org.json.JSONObject;
import org.xmlpull.v1.XmlPullParser;

/** 참고 뉴스(구글 뉴스 RSS, 한·영). 추천 계산엔 안 쓰고 화면에 제목·출처·링크만 보여 줌. */
final class NewsFeed {
    private NewsFeed() {}

    static final String[][] FEEDS = {
        {"(엔비디아 OR 반도체 OR SOXL) when:2d", "hl=ko&gl=KR&ceid=KR:ko", "ko"},
        {"(NVIDIA OR semiconductor OR SOXL OR TSMC) when:2d", "hl=en-US&gl=US&ceid=US:en", "en"},
    };

    static JSONArray fetch() {
        JSONArray out = new JSONArray();
        for (String[] f : FEEDS) {
            try {
                String url = "https://news.google.com/rss/search?q=" + URLEncoder.encode(f[0], "UTF-8") + "&" + f[1];
                HttpURLConnection h = (HttpURLConnection) new URL(url).openConnection();
                h.setConnectTimeout(10000); h.setReadTimeout(15000);
                h.setRequestProperty("User-Agent", "Mozilla/5.0 soxl-advisor");
                if (h.getResponseCode() != 200) continue;
                try (InputStream in = h.getInputStream()) { parse(in, f[2], out); }
            } catch (Exception ignored) {}
        }
        return out;
    }

    private static void parse(InputStream in, String lang, JSONArray out) throws Exception {
        XmlPullParser p = Xml.newPullParser();
        p.setInput(in, "UTF-8");
        SimpleDateFormat df = new SimpleDateFormat("EEE, dd MMM yyyy HH:mm:ss zzz", Locale.US);
        String tag = null, t = null, u = null, s = null, d = null;
        boolean item = false;
        for (int e = p.getEventType(); e != XmlPullParser.END_DOCUMENT; e = p.next()) {
            if (e == XmlPullParser.START_TAG) {
                tag = p.getName();
                if ("item".equals(tag)) { item = true; t = u = s = d = null; }
            } else if (e == XmlPullParser.TEXT && item && tag != null) {
                String v = p.getText();
                switch (tag) {
                    case "title": t = t == null ? v : t + v; break;
                    case "link": u = u == null ? v : u + v; break;
                    case "source": s = s == null ? v : s + v; break;
                    case "pubDate": d = d == null ? v : d + v; break;
                }
            } else if (e == XmlPullParser.END_TAG) {
                if ("item".equals(p.getName()) && t != null && u != null && d != null) {
                    try {
                        t = t.trim();
                        if (s != null && t.endsWith(" - " + s.trim())) t = t.substring(0, t.length() - s.trim().length() - 3);
                        JSONObject o = new JSONObject();
                        o.put("t", t); o.put("s", s == null ? "" : s.trim()); o.put("u", u.trim());
                        o.put("at", df.parse(d.trim()).getTime() / 1000); o.put("lang", lang);
                        out.put(o);
                    } catch (Exception ignored) {}
                    item = false;
                }
                tag = null;
            }
        }
    }
}
