#!/usr/bin/env python3
"""Applies custom changes to the Telegram source before building.
Each anchor must match exactly once, otherwise the build stops with a clear message."""
import os
import re
import sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
JAVA = os.path.join(ROOT, "TMessagesProj/src/main/java/org/telegram")
DIALOGS = os.path.join(JAVA, "ui/DialogsActivity.java")
MSGCTRL = os.path.join(JAVA, "messenger/MessagesController.java")
SPECIAL = os.path.join(JAVA, "messenger/SpecialContacts.java")
ACTIVITY = os.path.join(JAVA, "ui/SpecialContactsActivity.java")

SPECIAL_JAVA = r'''package org.telegram.messenger;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.media.AudioAttributes;
import android.net.Uri;
import android.os.Build;

import org.telegram.tgnet.TLRPC;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Set;
import java.util.concurrent.atomic.AtomicInteger;

public class SpecialContacts {

    private static final String CHANNEL_PREFIX = "special_contacts_v";
    private static final AtomicInteger notificationId = new AtomicInteger(910000);
    private static final HashMap<Long, Boolean> lastOnline = new HashMap<>();

    /** Called whenever the unread counter changes (used to show the dot on the three-dots button). */
    public static volatile Runnable onUnreadChanged;

    private static SharedPreferences prefs() {
        return ApplicationLoader.applicationContext.getSharedPreferences("special_contacts", Context.MODE_PRIVATE);
    }

    // ---- list of special contacts ----

    public static Set<String> getAll() {
        return new HashSet<>(prefs().getStringSet("ids", new HashSet<>()));
    }

    public static boolean isSpecial(long userId) {
        return getAll().contains(String.valueOf(userId));
    }

    public static void add(long userId) {
        Set<String> s = getAll();
        s.add(String.valueOf(userId));
        prefs().edit().putStringSet("ids", s).apply();
    }

    public static void remove(long userId) {
        Set<String> s = getAll();
        s.remove(String.valueOf(userId));
        prefs().edit().putStringSet("ids", s).apply();
        lastOnline.remove(userId);
    }

    // ---- switches and options ----

    public static boolean isEnabled() {
        return prefs().getBoolean("enabled", false);
    }

    public static void setEnabled(boolean value) {
        prefs().edit().putBoolean("enabled", value).apply();
    }

    /** key: status, photo or phone. Per contact, on by default. */
    public static boolean isContactOptionOn(long userId, String key) {
        return prefs().getBoolean("opt_" + userId + "_" + key, true);
    }

    public static void setContactOption(long userId, String key, boolean value) {
        prefs().edit().putBoolean("opt_" + userId + "_" + key, value).apply();
    }

    // ---- sound and vibration ----

    public static boolean isVibrate() {
        return prefs().getBoolean("vibrate", true);
    }

    public static void setVibrate(boolean value) {
        prefs().edit().putBoolean("vibrate", value).apply();
        bumpChannel();
    }

    /** "default", "silent" or a ringtone uri. */
    public static String getSound() {
        return prefs().getString("sound", "default");
    }

    public static void setSound(String value) {
        prefs().edit().putString("sound", value).apply();
        bumpChannel();
    }

    /** Notification channel sound and vibration cannot be changed after creation, so a new channel is used. */
    private static void bumpChannel() {
        try {
            SharedPreferences p = prefs();
            int ver = p.getInt("channel_ver", 1);
            if (Build.VERSION.SDK_INT >= 26) {
                NotificationManager nm = (NotificationManager) ApplicationLoader.applicationContext.getSystemService(Context.NOTIFICATION_SERVICE);
                if (nm != null) {
                    nm.deleteNotificationChannel(CHANNEL_PREFIX + ver);
                }
            }
            p.edit().putInt("channel_ver", ver + 1).apply();
        } catch (Throwable ignore) {}
    }

    // ---- unread counter (dot on the three-dots button) ----

    public static int getUnread() {
        return prefs().getInt("unread", 0);
    }

    private static void fireChanged() {
        Runnable r = onUnreadChanged;
        if (r != null) {
            try {
                r.run();
            } catch (Exception ignore) {}
        }
    }

    public static void addUnread() {
        prefs().edit().putInt("unread", getUnread() + 1).apply();
        fireChanged();
    }

    public static void clearUnread() {
        prefs().edit().putInt("unread", 0).apply();
        fireChanged();
    }

    // ---- history ----

    public static void log(long userId, String type) {
        try {
            String old = prefs().getString("hist_" + userId, "");
            String line = System.currentTimeMillis() + "|" + type;
            String all = old.isEmpty() ? line : old + "\n" + line;
            String[] parts = all.split("\n");
            if (parts.length > 150) {
                StringBuilder sb = new StringBuilder();
                for (int i = parts.length - 150; i < parts.length; i++) {
                    if (sb.length() > 0) {
                        sb.append('\n');
                    }
                    sb.append(parts[i]);
                }
                all = sb.toString();
            }
            prefs().edit().putString("hist_" + userId, all).apply();
        } catch (Throwable ignore) {}
    }

    /** Newest first. Each item is {millis, type}. */
    public static ArrayList<String[]> getHistory(long userId) {
        ArrayList<String[]> res = new ArrayList<>();
        String all = prefs().getString("hist_" + userId, "");
        if (all.isEmpty()) {
            return res;
        }
        String[] parts = all.split("\n");
        for (int i = parts.length - 1; i >= 0; i--) {
            int idx = parts[i].indexOf('|');
            if (idx > 0) {
                res.add(new String[]{parts[i].substring(0, idx), parts[i].substring(idx + 1)});
            }
        }
        return res;
    }

    public static void clearHistory(long userId) {
        prefs().edit().remove("hist_" + userId).apply();
    }

    // ---- events from MessagesController ----

    private static boolean shouldNotify(long userId, String key) {
        return isEnabled() && isContactOptionOn(userId, key);
    }

    public static void onStatus(int account, long userId, TLRPC.UserStatus status) {
        try {
            if (status == null || !isSpecial(userId)) {
                return;
            }
            boolean online = status instanceof TLRPC.TL_userStatusOnline;
            boolean offline = status instanceof TLRPC.TL_userStatusOffline;
            if (!online && !offline) {
                return;
            }
            Boolean last = lastOnline.get(userId);
            if (last != null && last == online) {
                return;
            }
            lastOnline.put(userId, online);
            log(userId, online ? "online" : "offline");
            if (shouldNotify(userId, "status")) {
                post(account, userId, online ? "آنلاین شد" : "آفلاین شد");
            }
        } catch (Throwable ignore) {}
    }

    public static void onPhoto(int account, long userId) {
        try {
            if (!isSpecial(userId)) {
                return;
            }
            log(userId, "photo");
            if (shouldNotify(userId, "photo")) {
                post(account, userId, "عکس پروفایلش را تغییر داد");
            }
        } catch (Throwable ignore) {}
    }

    public static void onPhone(int account, long userId, String phone) {
        try {
            if (!isSpecial(userId)) {
                return;
            }
            log(userId, "phone:" + (phone != null ? phone : ""));
            if (shouldNotify(userId, "phone")) {
                post(account, userId, "شماره‌اش تغییر کرد" + (phone != null && phone.length() > 0 ? ": +" + phone : ""));
            }
        } catch (Throwable ignore) {}
    }

    // ---- notifications ----

    private static void post(int account, long userId, String text) {
        TLRPC.User user = MessagesController.getInstance(account).getUser(userId);
        String name = user != null ? UserObject.getUserName(user) : String.valueOf(userId);
        if (show(name, text)) {
            addUnread();
        }
    }

    public static boolean postTest() {
        return show("اعلان آزمایشی", "اگر این پیام را می‌بینید، اعلان‌ها کار می‌کنند");
    }

    /** Returns false if the notification could not be shown (for example permission is missing). */
    public static boolean show(String title, String text) {
        try {
            Context ctx = ApplicationLoader.applicationContext;
            if (Build.VERSION.SDK_INT >= 33 && ctx.checkSelfPermission("android.permission.POST_NOTIFICATIONS") != PackageManager.PERMISSION_GRANTED) {
                return false;
            }
            NotificationManager nm = (NotificationManager) ctx.getSystemService(Context.NOTIFICATION_SERVICE);
            if (nm == null || (Build.VERSION.SDK_INT >= 24 && !nm.areNotificationsEnabled())) {
                return false;
            }
            long[] pattern = new long[]{0, 300, 200, 300};
            String sound = getSound();
            boolean vibrate = isVibrate();
            String channelId = CHANNEL_PREFIX + prefs().getInt("channel_ver", 1);

            if (Build.VERSION.SDK_INT >= 26) {
                NotificationChannel ch = new NotificationChannel(channelId, "مخاطبین خاص", NotificationManager.IMPORTANCE_HIGH);
                ch.enableVibration(vibrate);
                if (vibrate) {
                    ch.setVibrationPattern(pattern);
                }
                if ("silent".equals(sound)) {
                    ch.setSound(null, null);
                } else if (!"default".equals(sound)) {
                    ch.setSound(Uri.parse(sound), new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_NOTIFICATION).build());
                }
                nm.createNotificationChannel(ch);
            }

            Intent intent = ctx.getPackageManager().getLaunchIntentForPackage(ctx.getPackageName());
            PendingIntent pi = PendingIntent.getActivity(ctx, 0, intent, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
            Notification.Builder b = Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(ctx, channelId) : new Notification.Builder(ctx);
            b.setSmallIcon(android.R.drawable.ic_dialog_info)
                    .setContentTitle(title)
                    .setContentText(text)
                    .setAutoCancel(true)
                    .setContentIntent(pi);
            if (Build.VERSION.SDK_INT < 26) {
                if (vibrate) {
                    b.setVibrate(pattern);
                }
                if ("default".equals(sound)) {
                    b.setDefaults(Notification.DEFAULT_SOUND);
                } else if (!"silent".equals(sound)) {
                    b.setSound(Uri.parse(sound));
                }
            }
            nm.notify(notificationId.incrementAndGet(), b.build());
            return true;
        } catch (Throwable t) {
            return false;
        }
    }
}
'''

ACTIVITY_JAVA = r'''package org.telegram.ui;

import static org.telegram.messenger.AndroidUtilities.dp;
import static org.telegram.messenger.LocaleController.getString;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.graphics.drawable.GradientDrawable;
import android.media.Ringtone;
import android.media.RingtoneManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.CheckBox;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Switch;
import android.widget.TextView;
import android.widget.Toast;

import org.telegram.messenger.AndroidUtilities;
import org.telegram.messenger.LocaleController;
import org.telegram.messenger.R;
import org.telegram.messenger.SpecialContacts;
import org.telegram.messenger.UserObject;
import org.telegram.tgnet.TLRPC;
import org.telegram.ui.ActionBar.ActionBar;
import org.telegram.ui.ActionBar.AlertDialog;
import org.telegram.ui.ActionBar.BaseFragment;
import org.telegram.ui.ActionBar.Theme;
import org.telegram.ui.Cells.UserCell;
import org.telegram.ui.Components.LayoutHelper;

import java.util.ArrayList;
import java.util.Calendar;
import java.util.Locale;

public class SpecialContactsActivity extends BaseFragment {

    private LinearLayout listContainer;

    private GradientDrawable roundBg(int color) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(color);
        g.setCornerRadius(dp(24));
        return g;
    }

    private TextView makeText(Context context, String text, int sizeSp, boolean bold, int color) {
        TextView t = new TextView(context);
        t.setText(text);
        t.setTextSize(sizeSp);
        t.setTextColor(color);
        if (bold) {
            t.setTypeface(AndroidUtilities.bold());
        }
        t.setGravity(LocaleController.isRTL ? Gravity.RIGHT : Gravity.LEFT);
        return t;
    }

    @Override
    public View createView(Context context) {
        actionBar.setBackButtonImage(R.drawable.ic_ab_back);
        actionBar.setAllowOverlayTitle(true);
        actionBar.setTitle("مخاطب خاص");
        actionBar.setActionBarMenuOnItemClick(new ActionBar.ActionBarMenuOnItemClick() {
            @Override
            public void onItemClick(int id) {
                if (id == -1) {
                    finishFragment();
                } else if (id == 1) {
                    showSettingsDialog();
                }
            }
        });
        actionBar.createMenu().addItem(1, R.drawable.msg_settings_old);

        final int white = Theme.getColor(Theme.key_windowBackgroundWhite);
        final int black = Theme.getColor(Theme.key_windowBackgroundWhiteBlackText);

        FrameLayout root = new FrameLayout(context);
        root.setBackgroundColor(Theme.getColor(Theme.key_windowBackgroundGray));
        fragmentView = root;

        ScrollView scroll = new ScrollView(context);
        scroll.setFillViewport(true);
        root.addView(scroll, LayoutHelper.createFrame(LayoutHelper.MATCH_PARENT, LayoutHelper.MATCH_PARENT));

        LinearLayout content = new LinearLayout(context);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(12), dp(12), dp(12), dp(110));
        scroll.addView(content, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        // card 1: on/off switch
        FrameLayout card1 = new FrameLayout(context);
        card1.setBackground(roundBg(white));
        card1.setPadding(dp(16), dp(18), dp(16), dp(18));
        card1.addView(makeText(context, "فعال کردن مخاطب خاص", 17, true, black), LayoutHelper.createFrame(LayoutHelper.MATCH_PARENT, LayoutHelper.WRAP_CONTENT,
                Gravity.CENTER_VERTICAL, LocaleController.isRTL ? 70 : 0, 0, LocaleController.isRTL ? 0 : 70, 0));
        Switch sw = new Switch(context);
        sw.setChecked(SpecialContacts.isEnabled());
        sw.setOnCheckedChangeListener((button, checked) -> {
            SpecialContacts.setEnabled(checked);
            if (checked) {
                ensureNotificationPermission();
            }
        });
        card1.addView(sw, LayoutHelper.createFrame(LayoutHelper.WRAP_CONTENT, LayoutHelper.WRAP_CONTENT,
                Gravity.CENTER_VERTICAL | (LocaleController.isRTL ? Gravity.LEFT : Gravity.RIGHT), 0, 0, 0, 0));
        content.addView(card1, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        // card 2: the list
        listContainer = new LinearLayout(context);
        listContainer.setOrientation(LinearLayout.VERTICAL);
        listContainer.setBackground(roundBg(white));
        listContainer.setMinimumHeight(dp(320));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.topMargin = dp(12);
        content.addView(listContainer, lp);

        // add button (same blue as the new message button)
        FrameLayout fab = new FrameLayout(context);
        GradientDrawable fabBg = new GradientDrawable();
        fabBg.setShape(GradientDrawable.OVAL);
        fabBg.setColor(Theme.getColor(Theme.key_chats_actionBackground));
        fab.setBackground(fabBg);
        fab.setElevation(dp(6));
        TextView plus = new TextView(context);
        plus.setText("+");
        plus.setTextColor(0xFFFFFFFF);
        plus.setTextSize(34);
        plus.setGravity(Gravity.CENTER);
        fab.addView(plus, LayoutHelper.createFrame(LayoutHelper.MATCH_PARENT, LayoutHelper.MATCH_PARENT, Gravity.CENTER));
        fab.setOnClickListener(v -> openPicker());
        root.addView(fab, LayoutHelper.createFrame(58, 58, Gravity.BOTTOM | (LocaleController.isRTL ? Gravity.LEFT : Gravity.RIGHT), 20, 0, 20, 28));

        refreshList();
        return fragmentView;
    }

    @Override
    public void onResume() {
        super.onResume();
        refreshList();
    }

    private void ensureNotificationPermission() {
        Activity a = getParentActivity();
        if (a != null && Build.VERSION.SDK_INT >= 33 && a.checkSelfPermission("android.permission.POST_NOTIFICATIONS") != PackageManager.PERMISSION_GRANTED) {
            a.requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"}, 3101);
        }
    }

    private void refreshList() {
        if (listContainer == null) {
            return;
        }
        listContainer.removeAllViews();
        Context context = listContainer.getContext();
        final int black = Theme.getColor(Theme.key_windowBackgroundWhiteBlackText);

        ArrayList<Long> ids = new ArrayList<>();
        for (String s : SpecialContacts.getAll()) {
            try {
                ids.add(Long.parseLong(s));
            } catch (Exception ignore) {}
        }

        if (ids.isEmpty()) {
            listContainer.setGravity(Gravity.CENTER);
            TextView emoji = new TextView(context);
            emoji.setText("🕵️");
            emoji.setTextSize(64);
            emoji.setGravity(Gravity.CENTER);
            listContainer.addView(emoji, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
            TextView label = makeText(context, "لیست خالی است", 20, true, black);
            label.setGravity(Gravity.CENTER);
            label.setPadding(0, dp(16), 0, 0);
            listContainer.addView(label, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
            return;
        }

        listContainer.setGravity(Gravity.TOP);
        for (int i = 0; i < ids.size(); i++) {
            final long id = ids.get(i);
            final TLRPC.User user = getMessagesController().getUser(id);
            if (user != null) {
                UserCell cell = new UserCell(context, 0, 0, false);
                cell.setData(user, null, null, 0, i != ids.size() - 1);
                cell.setOnClickListener(v -> showContactMenu(id, user));
                listContainer.addView(cell, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
            } else {
                TextView row = makeText(context, "کاربر " + id, 16, false, black);
                row.setPadding(dp(16), dp(16), dp(16), dp(16));
                row.setOnClickListener(v -> showContactMenu(id, null));
                listContainer.addView(row, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
            }
        }
    }

    private void openPicker() {
        Bundle args = new Bundle();
        args.putBoolean("onlyUsers", true);
        args.putBoolean("destroyAfterSelect", true);
        args.putBoolean("returnAsResult", true);
        args.putBoolean("needFinishFragment", true);
        args.putBoolean("allowSelf", false);
        args.putBoolean("allowBots", false);
        ContactsActivity picker = new ContactsActivity(args);
        picker.setDelegate((pickedUser, pickedParam, pickedActivity) -> {
            if (!SpecialContacts.isSpecial(pickedUser.id)) {
                SpecialContacts.add(pickedUser.id);
            }
        });
        presentFragment(picker);
    }

    private String nameOf(long id, TLRPC.User user) {
        return user != null ? UserObject.getUserName(user) : String.valueOf(id);
    }

    // ---- menu shown when a special contact is tapped ----

    private void showContactMenu(final long id, final TLRPC.User user) {
        if (getParentActivity() == null) {
            return;
        }
        AlertDialog.Builder builder = new AlertDialog.Builder(getParentActivity());
        builder.setTitle(nameOf(id, user));
        builder.setItems(new CharSequence[]{"تاریخچه", "تنظیمات", "حذف"}, (dialog, which) -> {
            if (which == 0) {
                showHistory(id, user);
            } else if (which == 1) {
                showContactSettings(id, user);
            } else {
                confirmRemove(id, user);
            }
        });
        showDialog(builder.create());
    }

    private void confirmRemove(final long id, TLRPC.User user) {
        if (getParentActivity() == null) {
            return;
        }
        AlertDialog.Builder builder = new AlertDialog.Builder(getParentActivity());
        builder.setTitle("حذف از مخاطبین خاص");
        builder.setMessage(nameOf(id, user) + " از مخاطبین خاص حذف شود؟");
        builder.setPositiveButton(getString(R.string.Delete), (dialog, which) -> {
            SpecialContacts.remove(id);
            refreshList();
        });
        builder.setNegativeButton(getString(R.string.Cancel), null);
        showDialog(builder.create());
    }

    private CheckBox makeCheck(Context context, String label, boolean checked) {
        CheckBox cb = new CheckBox(context);
        cb.setText(label);
        cb.setChecked(checked);
        cb.setTextColor(Theme.getColor(Theme.key_dialogTextBlack));
        return cb;
    }

    private void showContactSettings(final long id, TLRPC.User user) {
        if (getParentActivity() == null) {
            return;
        }
        Context context = getParentActivity();
        LinearLayout box = new LinearLayout(context);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(20), dp(8), dp(20), dp(8));
        CheckBox status = makeCheck(context, "آنلاین و آفلاین شدن", SpecialContacts.isContactOptionOn(id, "status"));
        CheckBox photo = makeCheck(context, "تغییر عکس پروفایل", SpecialContacts.isContactOptionOn(id, "photo"));
        CheckBox phone = makeCheck(context, "تغییر شماره", SpecialContacts.isContactOptionOn(id, "phone"));
        status.setOnCheckedChangeListener((button, checked) -> SpecialContacts.setContactOption(id, "status", checked));
        photo.setOnCheckedChangeListener((button, checked) -> SpecialContacts.setContactOption(id, "photo", checked));
        phone.setOnCheckedChangeListener((button, checked) -> SpecialContacts.setContactOption(id, "phone", checked));
        box.addView(status);
        box.addView(photo);
        box.addView(phone);
        AlertDialog.Builder builder = new AlertDialog.Builder(context);
        builder.setTitle("اعلان‌های " + nameOf(id, user));
        builder.setView(box);
        builder.setPositiveButton(getString(R.string.OK), null);
        showDialog(builder.create());
    }

    // ---- history ----

    private static int[] toJalali(int gy, int gm, int gd) {
        int[] gdm = {0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334};
        int gy2 = (gm > 2) ? (gy + 1) : gy;
        int days = 355666 + (365 * gy) + ((gy2 + 3) / 4) - ((gy2 + 99) / 100) + ((gy2 + 399) / 400) + gd + gdm[gm - 1];
        int jy = -1595 + (33 * (days / 12053));
        days %= 12053;
        jy += 4 * (days / 1461);
        days %= 1461;
        if (days > 365) {
            jy += (days - 1) / 365;
            days = (days - 1) % 365;
        }
        int jm;
        int jd;
        if (days < 186) {
            jm = 1 + days / 31;
            jd = 1 + (days % 31);
        } else {
            jm = 7 + (days - 186) / 30;
            jd = 1 + ((days - 186) % 30);
        }
        return new int[]{jy, jm, jd};
    }

    private static String formatTime(long millis) {
        Calendar cal = Calendar.getInstance();
        cal.setTimeInMillis(millis);
        int[] j = toJalali(cal.get(Calendar.YEAR), cal.get(Calendar.MONTH) + 1, cal.get(Calendar.DAY_OF_MONTH));
        return String.format(Locale.US, "%04d/%02d/%02d  %02d:%02d:%02d", j[0], j[1], j[2],
                cal.get(Calendar.HOUR_OF_DAY), cal.get(Calendar.MINUTE), cal.get(Calendar.SECOND));
    }

    private String describe(String type) {
        if ("online".equals(type)) {
            return "آنلاین شد";
        } else if ("offline".equals(type)) {
            return "آفلاین شد";
        } else if ("photo".equals(type)) {
            return "عکس پروفایل را تغییر داد";
        } else if (type.startsWith("phone")) {
            String rest = type.length() > 6 ? type.substring(6) : "";
            return "شماره تغییر کرد" + (rest.isEmpty() ? "" : " (+" + rest + ")");
        }
        return type;
    }

    private void showHistory(final long id, TLRPC.User user) {
        if (getParentActivity() == null) {
            return;
        }
        Context context = getParentActivity();
        ArrayList<String[]> items = SpecialContacts.getHistory(id);
        StringBuilder sb = new StringBuilder();
        if (items.isEmpty()) {
            sb.append("هنوز رویدادی ثبت نشده است.");
        }
        for (String[] item : items) {
            long t;
            try {
                t = Long.parseLong(item[0]);
            } catch (Exception e) {
                continue;
            }
            sb.append(formatTime(t)).append("   ").append(describe(item[1])).append("\n");
        }
        TextView tv = new TextView(context);
        tv.setText(sb.toString());
        tv.setTextSize(15);
        tv.setTextColor(Theme.getColor(Theme.key_dialogTextBlack));
        tv.setPadding(dp(24), dp(8), dp(24), dp(8));
        tv.setGravity(LocaleController.isRTL ? Gravity.RIGHT : Gravity.LEFT);
        ScrollView sv = new ScrollView(context);
        sv.addView(tv);
        AlertDialog.Builder builder = new AlertDialog.Builder(context);
        builder.setTitle("تاریخچه " + nameOf(id, user));
        builder.setView(sv);
        builder.setPositiveButton(getString(R.string.OK), null);
        builder.setNeutralButton("پاک کردن", (dialog, which) -> SpecialContacts.clearHistory(id));
        showDialog(builder.create());
    }

    // ---- sound and vibration (gear icon) ----

    private String soundLabel() {
        String s = SpecialContacts.getSound();
        if ("default".equals(s)) {
            return "پیش‌فرض";
        } else if ("silent".equals(s)) {
            return "بدون صدا";
        }
        return "انتخاب‌شده";
    }

    private void showSettingsDialog() {
        if (getParentActivity() == null) {
            return;
        }
        final Context context = getParentActivity();
        final int black = Theme.getColor(Theme.key_dialogTextBlack);
        LinearLayout box = new LinearLayout(context);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(20), dp(8), dp(20), dp(8));

        CheckBox vibrate = makeCheck(context, "لرزش", SpecialContacts.isVibrate());
        vibrate.setOnCheckedChangeListener((button, checked) -> SpecialContacts.setVibrate(checked));
        box.addView(vibrate);

        TextView sound = makeText(context, "صدای اعلان: " + soundLabel(), 16, false, black);
        sound.setPadding(dp(4), dp(14), dp(4), dp(14));
        sound.setOnClickListener(v -> showSoundPicker());
        box.addView(sound);

        TextView test = makeText(context, "ارسال اعلان آزمایشی", 16, false, black);
        test.setPadding(dp(4), dp(14), dp(4), dp(14));
        test.setOnClickListener(v -> {
            ensureNotificationPermission();
            if (SpecialContacts.postTest()) {
                Toast.makeText(context, "اعلان آزمایشی ارسال شد", Toast.LENGTH_SHORT).show();
            } else {
                Toast.makeText(context, "اعلان ارسال نشد. مجوز اعلان برنامه را فعال کنید", Toast.LENGTH_LONG).show();
                try {
                    Intent intent = new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS);
                    intent.putExtra(Settings.EXTRA_APP_PACKAGE, context.getPackageName());
                    context.startActivity(intent);
                } catch (Exception ignore) {}
            }
        });
        box.addView(test);

        AlertDialog.Builder builder = new AlertDialog.Builder(context);
        builder.setTitle("تنظیمات اعلان");
        builder.setView(box);
        builder.setPositiveButton(getString(R.string.OK), null);
        showDialog(builder.create());
    }

    private void showSoundPicker() {
        if (getParentActivity() == null) {
            return;
        }
        final Context context = getParentActivity();
        final ArrayList<String> titles = new ArrayList<>();
        final ArrayList<String> uris = new ArrayList<>();
        titles.add("پیش‌فرض");
        uris.add("default");
        titles.add("بدون صدا");
        uris.add("silent");
        Cursor cursor = null;
        try {
            RingtoneManager rm = new RingtoneManager(context);
            rm.setType(RingtoneManager.TYPE_NOTIFICATION);
            cursor = rm.getCursor();
            while (cursor.moveToNext()) {
                titles.add(cursor.getString(RingtoneManager.TITLE_COLUMN_INDEX));
                uris.add(rm.getRingtoneUri(cursor.getPosition()).toString());
            }
        } catch (Exception ignore) {
        } finally {
            if (cursor != null) {
                try {
                    cursor.close();
                } catch (Exception ignore) {}
            }
        }
        AlertDialog.Builder builder = new AlertDialog.Builder(context);
        builder.setTitle("صدای اعلان");
        builder.setItems(titles.toArray(new CharSequence[0]), (dialog, which) -> {
            String value = uris.get(which);
            SpecialContacts.setSound(value);
            if (!"default".equals(value) && !"silent".equals(value)) {
                try {
                    Ringtone ringtone = RingtoneManager.getRingtone(context, Uri.parse(value));
                    if (ringtone != null) {
                        ringtone.play();
                    }
                } catch (Exception ignore) {}
            }
        });
        builder.setNegativeButton(getString(R.string.Cancel), null);
        showDialog(builder.create());
    }
}
'''

MARKER = "// [custom] special contacts"

SPECIAL_ITEM = '''io.add(R.drawable.msg_contacts, "مخاطبین خاص", () -> {
    SpecialContacts.clearUnread();
    presentFragment(new SpecialContactsActivity());
});
'''

AFTER_CALLS = '''
io.add(R.drawable.msg_customize, "مدیریت دانلود", () -> {
    showSearch(true, true, true);
});
io.add(R.drawable.msg_folders, "مدیریت فایل", () -> {
    initialSearchType = 0;
    showSearch(true, false, true);
});
'''

DOT_CODE = '''
// [custom] special contacts dot
final android.view.View specialDotView = new android.view.View(context);
android.graphics.drawable.GradientDrawable specialDotBg = new android.graphics.drawable.GradientDrawable();
specialDotBg.setShape(android.graphics.drawable.GradientDrawable.OVAL);
specialDotBg.setColor(0xFFF44336);
specialDotView.setBackground(specialDotBg);
specialDotView.setVisibility(SpecialContacts.getUnread() > 0 ? android.view.View.VISIBLE : android.view.View.GONE);
optionsItem.addView(specialDotView, LayoutHelper.createFrame(9, 9, android.view.Gravity.TOP | android.view.Gravity.RIGHT, 0, 10, 10, 0));
SpecialContacts.onUnreadChanged = () -> AndroidUtilities.runOnUIThread(() -> specialDotView.setVisibility(SpecialContacts.getUnread() > 0 ? android.view.View.VISIBLE : android.view.View.GONE));
'''


def fail(msg):
    print("PATCH ERROR: " + msg)
    sys.exit(1)


def read(path):
    if not os.path.exists(path):
        fail("file not found: " + path)
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def sub_once(pattern, repl, src, what):
    rx = re.compile(pattern)
    if len(rx.findall(src)) != 1:
        fail(what + " anchor not found exactly once (code changed?)")
    return rx.sub(repl, src, count=1)


def patch_dialogs():
    src = read(DIALOGS)
    if MARKER in src:
        print("DialogsActivity already patched")
        return
    if "import org.telegram.messenger.SpecialContacts;" not in src:
        src = sub_once(r"(import\s+org\.telegram\.messenger\.ApplicationLoader;)",
                       r"\1\nimport org.telegram.messenger.SpecialContacts;", src, "import")
    calls = (r"(io\.add\(\s*R\.drawable\.msg_calls\s*,\s*getString\(\s*R\.string\.Calls\s*\)\s*,\s*\(\)\s*->\s*\{\s*"
             r"presentFragment\(\s*new\s+CallLogActivity\(\)\s*\)\s*;\s*\}\s*\)\s*;)")
    src = sub_once(calls, lambda m: MARKER + " menu\n" + SPECIAL_ITEM + m.group(1) + AFTER_CALLS, src, "Calls menu")
    desc = (r"(optionsItem\.setContentDescription\(\s*LocaleController\.getString\(\s*"
            r"R\.string\.AccDescrMoreOptions\s*\)\s*\)\s*;)")
    src = sub_once(desc, lambda m: m.group(1) + DOT_CODE, src, "optionsItem")
    write(DIALOGS, src)
    print("DialogsActivity patched OK")


def patch_messages_controller():
    src = read(MSGCTRL)
    if "SpecialContacts.on" in src:
        print("MessagesController already patched")
        return
    status = (r"(TL_update\.TL_updateUserStatus\s+update\s*=\s*\(TL_update\.TL_updateUserStatus\)\s*baseUpdate\s*;)")
    src = sub_once(status, lambda m: m.group(1) + "\n" + MARKER + "\nSpecialContacts.onStatus(currentAccount, update.user_id, update.status);", src, "user status")
    photo = (r"(TL_update\.TL_updateUserPhoto\s+update\s*=\s*\(TL_update\.TL_updateUserPhoto\)\s*baseUpdate\s*;\s*"
             r"TLRPC\.User\s+currentUser\s*=\s*getUser\(\s*update\.user_id\s*\)\s*;)")
    src = sub_once(photo, lambda m: m.group(1) + "\nSpecialContacts.onPhoto(currentAccount, update.user_id);", src, "user photo")
    phone = (r"(TL_update\.TL_updateUserPhone\s+update\s*=\s*\(TL_update\.TL_updateUserPhone\)\s*baseUpdate\s*;)")
    src = sub_once(phone, lambda m: m.group(1) + "\nSpecialContacts.onPhone(currentAccount, update.user_id, update.phone);", src, "user phone")
    write(MSGCTRL, src)
    print("MessagesController patched OK")


def main():
    write(SPECIAL, SPECIAL_JAVA)
    write(ACTIVITY, ACTIVITY_JAVA)
    print("wrote SpecialContacts.java and SpecialContactsActivity.java")
    patch_dialogs()
    patch_messages_controller()


main()
