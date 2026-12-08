package org.telegram.ui.SpecialContacts;

import android.content.Context;
import android.content.SharedPreferences;
import org.telegram.messenger.ApplicationLoader;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.Set;

public class SpecialContactsController {

    private static SpecialContactsController Instance;
    private SharedPreferences preferences;
    private HashSet<Long> specialUsers = new HashSet<>();

    public static SpecialContactsController getInstance() {
        if (Instance == null) {
            Instance = new SpecialContactsController();
        }
        return Instance;
    }

    private SpecialContactsController() {
        preferences = ApplicationLoader.applicationContext.getSharedPreferences("special_contacts", Context.MODE_PRIVATE);
        load();
    }

    private void load() {
        Set<String> set = preferences.getStringSet("users", new HashSet<>());
        specialUsers.clear();
        for (String id : set) {
            try {
                specialUsers.add(Long.parseLong(id));
            } catch (Exception ignored) {}
        }
    }

    private void save() {
        Set<String> set = new HashSet<>();
        for (Long id : specialUsers) {
            set.add(String.valueOf(id));
        }
        preferences.edit().putStringSet("users", set).apply();
    }

    public boolean isSpecial(long userId) {
        return specialUsers.contains(userId);
    }

    public void addSpecial(long userId) {
        if (specialUsers.add(userId)) {
            save();
        }
    }

    public void removeSpecial(long userId) {
        if (specialUsers.remove(userId)) {
            save();
        }
    }

    public ArrayList<Long> getSpecialUsers() {
        return new ArrayList<>(specialUsers);
    }
}
