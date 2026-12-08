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

SPECIAL_JAVA = '''package org.telegram.messenger;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;

import org.telegram.tgnet.TLRPC;

import java.util.HashMap;
import java.util.HashSet;
import java.util.Set;
import java.util.concurrent.atomic.AtomicInteger;

public class SpecialContacts {

    private static final String CHANNEL_ID = "special_contacts_channel";
    private static final AtomicInteger notificationId = new AtomicInteger(910000);
    private static final HashMap<Long, Boolean> lastOnline = new HashMap<>();

    /** Called whenever the unread counter changes (used to show the dot on the three-dots button). */
    public static volatile Runnable onUnreadChanged;

    private static SharedPreferences prefs() {
        return ApplicationLoader.applicationContext.getSharedPreferences("special_contacts", Context.MODE_PRIVATE);
    }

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

    public static boolean isEnabled() {
        return prefs().getBoolean("enabled", false);
    }

    public static void setEnabled(boolean value) {
        prefs().edit().putBoolean("enabled", value).apply();
    }

    public static boolean isOptionOn(String key) {
        return prefs().getBoolean("opt_" + key, true);
    }

    public static void setOption(String key, boolean value) {
        prefs().edit().putBoolean("opt_" + key, value).apply();
    }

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

    public static void onStatus(int account, long userId, TLRPC.UserStatus status) {
        try {
            if (status == null || !isEnabled() || !isOptionOn("status") || !isSpecial(userId)) {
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
            post(account, userId, online ? "آنلاین شد" : "آفلاین شد");
        } catch (Throwable ignore) {}
    }

    public static void onPhoto(int account, long userId) {
        try {
            if (isEnabled() && isOptionOn("photo") && isSpecial(userId)) {
                post(account, userId, "عکس پروفایلش را تغییر داد");
            }
        } catch (Throwable ignore) {}
    }

    public static void onPhone(int account, long userId, String phone) {
        try {
            if (isEnabled() && isOptionOn("phone") && isSpecial(userId)) {
                post(account, userId, "شمارهاش تغییر کرد" + (phone != null && phone.length() > 0 ? ": +" + phone : ""));
            }
        } catch (Throwable ignore) {}
    }

    private static void post(int account, long userId, String text) {
        Context ctx = ApplicationLoader.applicationContext;
        TLRPC.User user = MessagesController.getInstance(account).getUser(userId);
        String name = user != null ? UserObject.getUserName(user) : String.valueOf(userId);

        NotificationManager nm = (NotificationManager) ctx.getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm == null) {
            return;
        }
        if (Build.VERSION.SDK_INT >= 26) {
            nm.createNotificationChannel(new NotificationChannel(CHANNEL_ID, "مخاطبین خاص", NotificationManager.IMPORTANCE_HIGH));
        }
        Intent intent = ctx.getPackageManager().getLaunchIntentForPackage(ctx.getPackageName());
        PendingIntent pi = PendingIntent.getActivity(ctx, 0, intent, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Notification.Builder b = Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(ctx, CHANNEL_ID) : new Notification.Builder(ctx);
        b.setSmallIcon(android.R.drawable.ic_dialog_info)
                .setContentTitle(name)
                .setContentText(text)
                .setAutoCancel(true)
                .setContentIntent(pi);
        nm.notify(notificationId.incrementAndGet(), b.build());
        addUnread();
    }
}
'''

MARKER = "// [custom] special contacts"

SPECIAL_ITEM = '''io.add(R.drawable.msg_contacts, "مخاطبین خاص", () -> {
    SpecialContacts.clearUnread();
    presentFragment(new SpecialContactsActivity());
});
'''

ACTIVITY_JAVA = '''package org.telegram.ui;

import static org.telegram.messenger.AndroidUtilities.dp;
import static org.telegram.messenger.LocaleController.getString;

import android.content.Context;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.CheckBox;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Switch;
import android.widget.TextView;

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
        final int gray = Theme.getColor(Theme.key_windowBackgroundWhiteGrayText);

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

        // card 1: on/off switch and explanation
        FrameLayout card1 = new FrameLayout(context);
        card1.setBackground(roundBg(white));
        card1.setPadding(dp(16), dp(14), dp(16), dp(16));

        LinearLayout texts = new LinearLayout(context);
        texts.setOrientation(LinearLayout.VERTICAL);
        texts.addView(makeText(context, "فعال کردن مخاطب خاص", 17, true, black));
        TextView desc = makeText(context, "افزودن مخاطب با دکمه (+). هنگامی که مخاطب خاص شما آنلاین یا آفلاین شود، عکس یا شماره‌اش را تغییر دهد، اعلان نشان می‌دهد.\\n\\nتوجه: برای دریافت اعلان، برنامه باید در حال اجرا باشد و مصرف باتری آن روی «بدون محدودیت» تنظیم شده باشد.", 14, false, gray);
        desc.setPadding(0, dp(6), 0, 0);
        texts.addView(desc);
        card1.addView(texts, LayoutHelper.createFrame(LayoutHelper.MATCH_PARENT, LayoutHelper.WRAP_CONTENT, Gravity.TOP,
                LocaleController.isRTL ? 70 : 0, 0, LocaleController.isRTL ? 0 : 70, 0));

        Switch sw = new Switch(context);
        sw.setChecked(SpecialContacts.isEnabled());
        sw.setOnCheckedChangeListener((button, checked) -> SpecialContacts.setEnabled(checked));
        card1.addView(sw, LayoutHelper.createFrame(LayoutHelper.WRAP_CONTENT, LayoutHelper.WRAP_CONTENT,
                Gravity.TOP | (LocaleController.isRTL ? Gravity.LEFT : Gravity.RIGHT), 0, 4, 0, 0));
        content.addView(card1, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        // card 2: the list
        listContainer = new LinearLayout(context);
        listContainer.setOrientation(LinearLayout.VERTICAL);
        listContainer.setBackground(roundBg(white));
        listContainer.setMinimumHeight(dp(320));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.topMargin = dp(12);
        content.addView(listContainer, lp);

        // add button
        FrameLayout fab = new FrameLayout(context);
        GradientDrawable fabBg = new GradientDrawable();
        fabBg.setShape(GradientDrawable.OVAL);
        fabBg.setColor(0xFF4CAF50);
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
                cell.setOnClickListener(v -> confirmRemove(id, user));
                listContainer.addView(cell, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
            } else {
                TextView row = makeText(context, "کاربر " + id, 16, false, black);
                row.setPadding(dp(16), dp(16), dp(16), dp(16));
                row.setOnClickListener(v -> confirmRemove(id, null));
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

    private void confirmRemove(final long id, TLRPC.User user) {
        if (getParentActivity() == null) {
            return;
        }
        AlertDialog.Builder builder = new AlertDialog.Builder(getParentActivity());
        builder.setTitle("حذف از مخاطبین خاص");
        builder.setMessage((user != null ? UserObject.getUserName(user) : String.valueOf(id)) + " از مخاطبین خاص حذف شود؟");
        builder.setPositiveButton(getString(R.string.Delete), (dialog, which) -> {
            SpecialContacts.remove(id);
            refreshList();
        });
        builder.setNegativeButton(getString(R.string.Cancel), null);
        showDialog(builder.create());
    }

    private CheckBox makeCheck(Context context, String label, final String key) {
        CheckBox cb = new CheckBox(context);
        cb.setText(label);
        cb.setChecked(SpecialContacts.isOptionOn(key));
        cb.setTextColor(Theme.getColor(Theme.key_dialogTextBlack));
        cb.setOnCheckedChangeListener((button, checked) -> SpecialContacts.setOption(key, checked));
        return cb;
    }

    private void showSettingsDialog() {
        if (getParentActivity() == null) {
            return;
        }
        Context context = getParentActivity();
        LinearLayout box = new LinearLayout(context);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(20), dp(8), dp(20), dp(8));
        box.addView(makeCheck(context, "آنلاین و آفلاین شدن", "status"));
        box.addView(makeCheck(context, "تغییر عکس پروفایل", "photo"));
        box.addView(makeCheck(context, "تغییر شماره", "phone"));
        AlertDialog.Builder builder = new AlertDialog.Builder(context);
        builder.setTitle("تنظیمات اعلان");
        builder.setView(box);
        builder.setPositiveButton(getString(R.string.OK), null);
        showDialog(builder.create());
    }
}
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
    os.makedirs(os.path.dirname(SPECIAL), exist_ok=True)
    write(SPECIAL, SPECIAL_JAVA)
    write(os.path.join(JAVA, "ui/SpecialContactsActivity.java"), ACTIVITY_JAVA)
    print("wrote SpecialContacts.java and SpecialContactsActivity.java")
    patch_dialogs()
    patch_messages_controller()


main()
