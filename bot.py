import asyncio
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from scheduler import load_existing_reminders, scheduler, send_reminder
from db import add_reminder, get_reminders_by_user, delete_reminder, delete_expired_reminders, set_user_timezone, get_user_timezone
from config import TOKEN
from zoneinfo import ZoneInfo
import datetime

EUROPE_CITIES = {
    "Берлин": "Europe/Berlin",
    "Париж": "Europe/Paris",
    "Мадрид": "Europe/Madrid",
    "Рим": "Europe/Rome",
    "Варшава": "Europe/Warsaw",
    "Прага": "Europe/Prague",
    "Вена": "Europe/Vienna",
    "Будапешт": "Europe/Budapest",
    "Киев": "Europe/Kiev",
    "Москва": "Europe/Moscow",
    "Минск": "Europe/Minsk",
    "Стокгольм": "Europe/Stockholm",
    "Осло": "Europe/Oslo",
    "Хельсинки": "Europe/Helsinki",
    "Копенгаген": "Europe/Copenhagen",
    "Амстердам": "Europe/Amsterdam",
    "Брюссель": "Europe/Brussels",
    "Лиссабон": "Europe/Lisbon",
    "Дублин": "Europe/Dublin",
    "Лондон": "Europe/London"
}

# FSM для пошагового ввода (напоминание -> время)
class ReminderForm(StatesGroup):
    waiting_for_text = State()
    waiting_for_time = State()
    waiting_for_city = State()

bot = Bot(token=TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# /start
@dp.message(Command("start"))
async def start(message: types.Message):
    await message.answer(
        "Привет! Я бот-напоминалка.\n"
        "Используй /city для выбора города (часового пояса).\n"
        "Используй /add, чтобы создать напоминание! \n"
        "Используй /help для списка команд."
    )

# /city — выбор города (часового пояса)
@dp.message(Command("city"))
async def cmd_city(message: types.Message, state: FSMContext):
    cities_list = "\n".join(EUROPE_CITIES.keys())
    await state.set_state(ReminderForm.waiting_for_city)
    await message.answer(
        f"Выберите ваш город из списка или напишите его:\n{cities_list}"
    )

# Обработка выбора города (только в состоянии выбора города)

@dp.message(ReminderForm.waiting_for_city)
async def process_city(message: types.Message, state: FSMContext):
    city = message.text.strip()
    if city in EUROPE_CITIES:
        timezone = EUROPE_CITIES[city]
        # сохраняем в БД, а не в память
        await set_user_timezone(message.from_user.id, timezone)
        await message.answer(
            f"Ваш часовой пояс установлен на {timezone}. Все напоминания будут в этом часовом поясе."
        )
        await state.clear()
    else:
        await message.answer("Город не найден...")
# /add — старт ввода
@dp.message(Command("add"))
async def cmd_add(message: types.Message, state: FSMContext):
    await state.set_state(ReminderForm.waiting_for_text)
    await message.answer("Введите текст напоминания:")

# Шаг 1 — текст
@dp.message(ReminderForm.waiting_for_text)
async def process_text(message: types.Message, state: FSMContext):
    await state.update_data(reminder_text=message.text)
    await state.set_state(ReminderForm.waiting_for_time)
    await message.answer("Теперь введите время (формат: YYYY-MM-DD HH:MM)")

# Шаг 2 — время + добавление в БД
@dp.message(ReminderForm.waiting_for_time)
async def process_time(message: types.Message, state: FSMContext):
    try:
        # Получаем часовой пояс из БД (а не из локального словаря)
        tz_name = await get_user_timezone(message.from_user.id)
        if not tz_name:
            await message.answer("Пожалуйста, выберите город командой /city перед созданием напоминания.")
            return

        remind_time = datetime.datetime.strptime(message.text, "%Y-%m-%d %H:%M")
        data = await state.get_data()
        reminder_text = data["reminder_text"]

        try:
            user_tz = ZoneInfo(tz_name)
        except Exception:
            user_tz = datetime.timezone.utc
            tz_name = "UTC"

        remind_time = remind_time.replace(tzinfo=user_tz)
        remind_time_utc = remind_time.astimezone(datetime.timezone.utc)

        reminder_id = await add_reminder(
            message.from_user.id,
            reminder_text,
            remind_time_utc.strftime("%Y-%m-%d %H:%M")
        )

        scheduler.add_job(
            send_reminder,
            "date",
            run_date=remind_time_utc,
            args=[bot, message.from_user.id, reminder_text, reminder_id]
        )

        await message.answer(
            f"✅ Напоминание сохранено и сработает в {message.text} ({tz_name}), "
            f"что соответствует {remind_time_utc.strftime('%Y-%m-%d %H:%M')} UTC"
        )
        await state.clear()

    except ValueError:
        await message.answer("❌ Неверный формат времени! Используйте YYYY-MM-DD HH:MM")

# /my — список
@dp.message(Command("my"))
async def cmd_my(message: types.Message):
    reminders = await get_reminders_by_user(message.from_user.id)
    if not reminders:
        await message.answer("У вас нет напоминаний.")
        return

    tz_name = await get_user_timezone(message.from_user.id) or "UTC"
    try:
        user_tz = ZoneInfo(tz_name)
    except Exception:
        user_tz = datetime.timezone.utc

    text = "📋 Ваши напоминания:\n\n"
    for r in reminders:
        reminder_id, text_content, time_value = r
        # time_value хранится в UTC string, конвертируем в локальное время пользователя
        try:
            dt_utc = datetime.datetime.strptime(time_value, "%Y-%m-%d %H:%M").replace(tzinfo=datetime.timezone.utc)
            dt_local = dt_utc.astimezone(user_tz)
            time_display = dt_local.strftime("%Y-%m-%d %H:%M")
        except Exception:
            time_display = time_value
        text += f"ID: {reminder_id} | {text_content} — {time_display} ({tz_name})\n"
    await message.answer(text)

@dp.message(Command("delete"))
async def cmd_delete(message: types.Message):
    try:
        parts = message.text.split()
        if len(parts) < 2:
            raise ValueError
        reminder_id = int(parts[1])
        await delete_reminder(reminder_id)
        await message.answer(f"🗑 Напоминание ID {reminder_id} удалено!")
    except Exception:
        await message.answer("❌ Используйте: /delete <ID>")

@dp.message(Command("help"))
async def cmd_help(message: types.Message):
    help_text = (
        "🆘 Помощь по командам:\n"
        "/add - Установить новое напоминание\n"
        "/my - Показать все напоминания\n"
        "/delete <ID> - Удалить напоминание по ID\n"
    )
    await message.answer(help_text)

# === Запуск ===
async def main():
    scheduler.start()
    await delete_expired_reminders()
    await load_existing_reminders(bot)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())