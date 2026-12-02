
package com.phoneroute.app;

import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.database.sqlite.SQLiteOpenHelper;
import org.json.JSONObject;
import java.util.ArrayList;
import java.util.List;

final class LocationQueue extends SQLiteOpenHelper {
    static final class Item {
        final long id; final JSONObject payload;
        Item(long id, JSONObject payload) { this.id = id; this.payload = payload; }
    }

    LocationQueue(Context context) { super(context, "phoneroute_queue.db", null, 1); }
    @Override public void onCreate(SQLiteDatabase db) {
        db.execSQL("CREATE TABLE pending (id INTEGER PRIMARY KEY AUTOINCREMENT, payload TEXT NOT NULL, created_at INTEGER NOT NULL)");
    }
    @Override public void onUpgrade(SQLiteDatabase db, int oldVersion, int newVersion) { }

    synchronized void add(JSONObject payload) {
        SQLiteDatabase db = getWritableDatabase();
        ContentValues values = new ContentValues(); values.put("payload", payload.toString()); values.put("created_at", System.currentTimeMillis());
        db.insert("pending", null, values);
        db.execSQL("DELETE FROM pending WHERE id NOT IN (SELECT id FROM pending ORDER BY id DESC LIMIT 5000)");
    }

    synchronized List<Item> peek(int limit) {
        List<Item> result = new ArrayList<>();
        try (Cursor cursor = getReadableDatabase().rawQuery("SELECT id,payload FROM pending ORDER BY id ASC LIMIT ?", new String[]{String.valueOf(limit)})) {
            while (cursor.moveToNext()) {
                try { result.add(new Item(cursor.getLong(0), new JSONObject(cursor.getString(1)))); }
                catch (Exception ignored) { }
            }
        }
        return result;
    }

    synchronized void remove(long id) { getWritableDatabase().delete("pending", "id=?", new String[]{String.valueOf(id)}); }
    synchronized void clear() { getWritableDatabase().delete("pending", null, null); }
    synchronized int size() {
        try (Cursor cursor = getReadableDatabase().rawQuery("SELECT COUNT(*) FROM pending", null)) { return cursor.moveToFirst() ? cursor.getInt(0) : 0; }
    }
}

[executed on device: rnjy (11490d8c-d3dc-4cf6-8ae3-fd4afeecbc03)]