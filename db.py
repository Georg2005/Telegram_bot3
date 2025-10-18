import aiosqlite
import datetime

DB_PATH = "reminders.db"

async def ensure_table():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS reminders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                reminder_text TEXT NOT NULL,
                remind_time TEXT NOT NULL
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS user_timezones (
                user_id INTEGER PRIMARY KEY,
                timezone TEXT NOT NULL
            )
        """)
        await db.commit()

async def add_reminder(user_id, reminder_text, remind_time):
    await ensure_table()
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "INSERT INTO reminders (user_id, reminder_text, remind_time) VALUES (?, ?, ?)",
            (user_id, reminder_text, remind_time)
        )
        await db.commit()
        return cursor.lastrowid

async def get_reminders_by_user(user_id):
    await ensure_table()
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "SELECT id, reminder_text, remind_time FROM reminders WHERE user_id = ? ORDER BY remind_time",
            (user_id,)
        )
        rows = await cursor.fetchall()
        return rows

async def delete_reminder(reminder_id):
    await ensure_table()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM reminders WHERE id = ?", (reminder_id,))
        await db.commit()

async def delete_expired_reminders():
    await ensure_table()
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M")
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM reminders WHERE remind_time < ?", (now,))
        await db.commit()

# user_timezones
async def set_user_timezone(user_id, timezone):
    await ensure_table()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR REPLACE INTO user_timezones (user_id, timezone) VALUES (?, ?)",
            (user_id, timezone)
        )
        await db.commit()

async def get_user_timezone(user_id):
    await ensure_table()
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute("SELECT timezone FROM user_timezones WHERE user_id = ?", (user_id,))
        row = await cursor.fetchone()
        return row[0] if row else None