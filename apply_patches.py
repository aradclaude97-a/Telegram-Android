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
            post(account, userId, online ? "آنلاین شد" : "آفلاین شد");
        } catch (Throwable ignore) {}
    }

    public static void onPhoto(int account, long userId) {
        try {
            if (isSpecial(userId)) {
                post(account, userId, "عکس پروفایلش را تغییر داد");
            }
        } catch (Throwable ignore) {}
    }

    public static void onPhone(int account, long userId, String phone) {
        try {
            if (isSpecial(userId)) {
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
    Bundle specialArgs = new Bundle();
    specialArgs.putBoolean("onlyUsers", true);
    specialArgs.putBoolean("destroyAfterSelect", true);
    specialArgs.putBoolean("returnAsResult", true);
    specialArgs.putBoolean("needFinishFragment", false);
    specialArgs.putBoolean("allowSelf", false);
    specialArgs.putBoolean("allowBots", false);
    ContactsActivity specialPicker = new ContactsActivity(specialArgs);
    specialPicker.setDelegate((pickedUser, pickedParam, pickedActivity) -> {
        String pickedName = UserObject.getUserName(pickedUser);
        if (SpecialContacts.isSpecial(pickedUser.id)) {
            SpecialContacts.remove(pickedUser.id);
            Toast.makeText(getContext(), pickedName + " از مخاطبین خاص حذف شد", Toast.LENGTH_SHORT).show();
        } else {
            SpecialContacts.add(pickedUser.id);
            Toast.makeText(getContext(), pickedName + " به مخاطبین خاص اضافه شد", Toast.LENGTH_SHORT).show();
        }
    });
    presentFragment(specialPicker);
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
    print("wrote SpecialContacts.java")
    patch_dialogs()
    patch_messages_controller()


main()
