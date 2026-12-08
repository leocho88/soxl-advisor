package com.leocho.soxadvisor;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.graphics.Bitmap;
import android.os.Bundle;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import androidx.swiperefreshlayout.widget.SwipeRefreshLayout;

public class MainActivity extends Activity {
    static final String HOME = "https://leocho88.github.io/soxl-advisor/";
    private WebView web;
    private SwipeRefreshLayout swipe;
    private Bridge bridge;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        swipe = new SwipeRefreshLayout(this);
        web = new WebView(this);
        swipe.addView(web);
        setContentView(swipe);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);          // 입력값 저장(localStorage)
        s.setCacheMode(WebSettings.LOAD_DEFAULT);
        bridge = new Bridge(this, web);
        web.addJavascriptInterface(bridge, "TossBridge");   // 토스 연동: HOME 페이지에서만 동작
        web.setWebViewClient(new WebViewClient() {
            @Override
            public void onPageStarted(WebView v, String url, Bitmap icon) { bridge.allowed = url != null && url.startsWith(HOME); }
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                if (u.toString().startsWith(HOME)) return false;
                startActivity(new Intent(Intent.ACTION_VIEW, u));   // 외부 링크는 브라우저로
                return true;
            }
            @Override
            public void onPageFinished(WebView v, String url) { swipe.setRefreshing(false); }
        });
        swipe.setOnRefreshListener(() -> web.reload());
        // 페이지 맨 위에서만 당겨서 새로고침
        swipe.setOnChildScrollUpCallback((parent, child) -> web.getScrollY() > 0);
        if (state != null) web.restoreState(state); else web.loadUrl(HOME);
        Auto.schedule(this);   // 자동매매가 켜져 있으면 알람 다시 예약
    }

    @Override
    protected void onResume() { super.onResume(); web.evaluateJavascript("window.tossEvt&&tossEvt('resume',{})", null); }

    @Override
    protected void onSaveInstanceState(Bundle out) { super.onSaveInstanceState(out); web.saveState(out); }

    @Override
    public void onBackPressed() { if (web.canGoBack()) web.goBack(); else super.onBackPressed(); }
}
