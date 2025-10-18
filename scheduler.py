from apscheduler.schedulers.asyncio import AsyncIOScheduler
from aiogram import Bot
import aiosqlite
import datetime
from db import ensure_table, delete_reminder

scheduler = AsyncIOScheduler()

async def send_reminder(bot: Bot, user_id, reminder_text, reminder_id):
    try:
        await bot.send_message(user_id, f"🔔 Напоминание: {reminder_text}")
    except Exception:
        # можно логировать
        pass

    # Запланировать удаление через 30 минут (UTC, timezone-aware)
    if reminder_id is not None:
        run_at = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=30)
        scheduler.add_job(
            delete_reminder,
            "date",
            run_date=run_at,
            args=[reminder_id]
        )

async def load_existing_reminders(bot: Bot):
    await ensure_table()
    now = datetime.datetime.now(datetime.timezone.utc)
    async with aiosqlite.connect("reminders.db") as db:
        cursor = await db.execute("SELECT id, user_id, reminder_text, remind_time FROM reminders")
        rows = await cursor.fetchall()
        for row in rows:
            rid, user_id, text, remind_time_str = row
            try:
                # remind_time stored as "YYYY-MM-DD HH:MM" UTC
                dt = datetime.datetime.strptime(remind_time_str, "%Y-%m-%d %H:%M")
                dt = dt.replace(tzinfo=datetime.timezone.utc)
                if dt > now:
                    scheduler.add_job(
                        send_reminder,
                        "date",
                        run_date=dt,
                        args=[bot, user_id, text, rid]
                    )
                else:
                    # опционально: удалить просроченные сразу или оставить до delete_expired_reminders
                    pass
            except Exception:
                # парсинг/данные могли быть некорректны
                pass