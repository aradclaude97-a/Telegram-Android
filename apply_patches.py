#!/usr/bin/env python3
"""Applies custom changes to the Telegram source before building.
Safe to run many times. Fails with a clear message if an anchor is not found."""
import os
import re
import sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
DIALOGS = os.path.join(ROOT, "TMessagesProj/src/main/java/org/telegram/ui/DialogsActivity.java")
SPECIAL = os.path.join(ROOT, "TMessagesProj/src/main/java/org/telegram/messenger/SpecialContacts.java")

SPECIAL_JAVA = '''package org.telegram.messenger;

import android.content.Context;
import android.content.SharedPreferences;

import java.util.HashSet;
import java.util.Set;

public class SpecialContacts {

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
    }

    public static int getUnread() {
        return prefs().getInt("unread", 0);
    }

    public static void addUnread() {
        prefs().edit().putInt("unread", getUnread() + 1).apply();
    }

    public static void clearUnread() {
        prefs().edit().putInt("unread", 0).apply();
    }
}
'''

MARKER = "// [custom] menu items"

SPECIAL_ITEM = '''io.add(R.drawable.msg_contacts, "مخاطبین خاص", () -> {
    Toast.makeText(getContext(), "مخاطبین خاص: " + SpecialContacts.getAll().size(), Toast.LENGTH_SHORT).show();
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


def fail(msg):
    print("PATCH ERROR: " + msg)
    sys.exit(1)


def main():
    os.makedirs(os.path.dirname(SPECIAL), exist_ok=True)
    with open(SPECIAL, "w", encoding="utf-8") as f:
        f.write(SPECIAL_JAVA)
    print("wrote SpecialContacts.java")

    if not os.path.exists(DIALOGS):
        fail("DialogsActivity.java not found at " + DIALOGS)
    with open(DIALOGS, "r", encoding="utf-8") as f:
        src = f.read()

    if MARKER in src:
        print("DialogsActivity already patched, nothing to do")
        return

    # 1) import
    imp = re.compile(r"(import\s+org\.telegram\.messenger\.ApplicationLoader;)")
    if len(imp.findall(src)) != 1:
        fail("import anchor (ApplicationLoader) not found exactly once")
    if "import org.telegram.messenger.SpecialContacts;" not in src:
        src = imp.sub(r"\1\nimport org.telegram.messenger.SpecialContacts;", src, count=1)

    # 2) menu items: special contacts before Calls, downloads and files after Calls
    calls = re.compile(
        r"(io\.add\(\s*R\.drawable\.msg_calls\s*,\s*getString\(\s*R\.string\.Calls\s*\)\s*,\s*\(\)\s*->\s*\{\s*"
        r"presentFragment\(\s*new\s+CallLogActivity\(\)\s*\)\s*;\s*\}\s*\)\s*;)"
    )
    if len(calls.findall(src)) != 1:
        fail("Calls menu block not found exactly once (code changed after sync?)")
    src = calls.sub(
        lambda m: MARKER + "\n" + SPECIAL_ITEM + m.group(1) + AFTER_CALLS,
        src, count=1)

    with open(DIALOGS, "w", encoding="utf-8") as f:
        f.write(src)
    print("DialogsActivity patched OK")


main()
