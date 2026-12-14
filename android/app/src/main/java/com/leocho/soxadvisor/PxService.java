package com.leocho.soxadvisor;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.IBinder;
import android.os.PowerManager;

/**
 * 주간거래 시간 동안 30초마다 토스 SOXL 현재가를 기록하는 상시 서비스(주문 없음).
 * 안드로이드 알람은 30초 간격이 안 되므로 알림을 띄운 채로 돌고, 주간거래가 끝나면 스스로 멈춤.
 * 꺼져도 10분 알람(P)이 다시 켬.
 */
public class PxService extends Service {
    static final long EVERY = 30_000L;
    private volatile boolean running;
    private PowerManager.WakeLock wl;

    static boolean wanted(Context c) {
        return Auto.sp(c).getBoolean("pxlog", true) && Sec.hasKeys(c) && PxLog.dayMarket(System.currentTimeMillis());
    }

    static void start(Context c) {
        if (!wanted(c)) return;
        try {
            Intent i = new Intent(c, PxService.class);
            if (Build.VERSION.SDK_INT >= 26) c.startForegroundService(i); else c.startService(i);
        } catch (Exception e) { Auto.log(c, "주간거래 기록 서비스 시작 실패: " + e.getMessage()); }
    }

    static void stop(Context c) { c.stopService(new Intent(c, PxService.class)); }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        Notification n = note();
        if (Build.VERSION.SDK_INT >= 34) startForeground(7, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE);
        else startForeground(7, n);
        if (!wanted(this)) { stopSelf(); return START_NOT_STICKY; }
        if (running) return START_NOT_STICKY;
        running = true;
        PowerManager pm = (PowerManager) getSystemService(POWER_SERVICE);
        wl = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "sox:pxlog");
        wl.acquire(9 * 3600_000L);
        Context app = getApplicationContext();
        new Thread(() -> {
            while (running && wanted(app)) {
                long t0 = System.currentTimeMillis();
                try { PxLog.record(app); } catch (Exception ignored) {}
                long w = EVERY - (System.currentTimeMillis() - t0);
                if (w > 0) try { Thread.sleep(w); } catch (InterruptedException e) { break; }
            }
            stopSelf();
        }).start();
        return START_NOT_STICKY;
    }

    private Notification note() {
        NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        Notification.Builder b;
        if (Build.VERSION.SDK_INT >= 26) {
            nm.createNotificationChannel(new NotificationChannel("pxlog", "주간거래 시세 기록", NotificationManager.IMPORTANCE_MIN));
            b = new Notification.Builder(this, "pxlog");
        } else b = new Notification.Builder(this);
        Intent open = new Intent(this, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP);
        return b.setSmallIcon(android.R.drawable.ic_menu_recent_history)
                .setContentTitle("SOXL 주간거래 시세 기록 중")
                .setContentText("30초마다 토스 현재가를 저장해요 · 주문 없음")
                .setOngoing(true)
                .setContentIntent(PendingIntent.getActivity(this, 1, open, PendingIntent.FLAG_IMMUTABLE))
                .build();
    }

    @Override public void onDestroy() {
        running = false;
        if (wl != null && wl.isHeld()) wl.release();
        super.onDestroy();
    }

    @Override public IBinder onBind(Intent i) { return null; }
}
