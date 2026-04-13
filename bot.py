import asyncio
import json
import logging
import sqlite3
from datetime import datetime
from zoneinfo import ZoneInfo
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

# Логирование
logging.basicConfig(level=logging.INFO)

# Загрузка config.json
with open('config.json', 'r') as f:
    config = json.load(f)

BOT_TOKEN = config['bot_token']
CHANNEL_ID = config['channel_id']
ADMIN_ID = int(config['admin_id'])
TIMEZONE = config['timezone']
GROUP_USERNAMES = config['group_usernames']
GROUPS = config['groups']
MIN_INVITES = config['min_invites']

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# Инициализация SQLite
conn = sqlite3.connect('invites.db')
cursor = conn.cursor()
cursor.execute('''CREATE TABLE IF NOT EXISTS invites
                 (user_id INTEGER PRIMARY KEY, invite_count INTEGER)''')
conn.commit()

# FSM для выбора языка
class LanguageForm(StatesGroup):
    language = State()

# Тексты на языках
texts = {
    'ru': {
        'language_choice': "Выберите язык:",
        'invalid_language': "Пожалуйста, выберите Русский или Қазақша.",
        'welcome': "Добро пожаловать в Crew! 🚀 Мы поможем найти всё для Астаны и области.\n\n⚠️ Все сделки на твой страх и риск — мы не отвечаем за мошенников!\nХочешь быть в курсе всех новостей? Подпишись на наш канал!\nВыбери, что хочешь: поиск, общение или переход в тематические группы!",
        'help': "📚 Помощь по боту Crew:\n/start - Начать работу\nПоиск - Найти товары/услуги на сайтах (Krisha, OLX и др.)\nОбщение - Дружеский чат с новостями и советами 😄\nГруппы - Перейти в 33 тематические группы Астаны",
        'search': "Введите запрос для поиска по сайтам Казахстана.",
        'chat': "Привет, друг! 😎 Что нового в Астане? Хочешь совет или свежие новости? 🚀",
        'groups': "Выбери категорию:",
        'more': "Что ещё интересует? 😊 Напиши или выбери!",
        'closed': "Группы закрыты с 00:00 до 08:00 по времени Астаны. 😴\nПодпишись на наш канал, чтобы быть в курсе новостей!"
    },
    'kz': {
        'language_choice': "Тілді таңдаңыз:",
        'invalid_language': "Өтінеміз, Русский немесе Қазақша таңдаңыз.",
        'welcome': "Crew-ке қош келдіңіз! 🚀 Астана және облыс үшін бәрін табуға көмектесеміз.\n\n⚠️ Барлық мәмілелер өз тәуекелінде — алаяқтар үшін жауап бермейміз!\nБарлық жаңалықтардан хабардар болғыңыз келе ме? Біздің каналға жазылыңыз!\nНе қалайсызды таңдаңыз: іздеу, сөйлесу немесе тақырыптық топтарға өту!",
        'help': "📚 Crew бот көмегі:\n/start - Жұмысты бастау\nІздеу - Товарлар/қызметтерді сайттардан табу (Krisha, OLX және т.б.)\nСөйлесу - Жаңалықтар мен кеңестермен дос сияқты чат 😄\nТоптар - Астананың 33 тақырыптық топтарына өту",
        'search': "Қазақстан сайттарынан іздеу үшін сұрауды енгізіңіз.",
        'chat': "Сәлем, дос! 😎 Астанада не жаңалық? Кеңес немесе жаңа жаңалықтар қалайсыз ба? 🚀",
        'groups': "Категорияны таңдаңыз:",
        'more': "Тағы не қызықтырады? 😊 Жазыңыз немесе таңдаңыз!",
        'closed': "Топтар Астана уақыты бойынша 00:00-ден 08:00-ге дейін жабық. 😴\nЖаңалықтардан хабардар болу үшін біздің каналға жазылыңыз!"
    }
}

# Детекция языка
def detect_language(text: str) -> str:
    kazakh_chars = set('әғқңөұүһіӘҒҚҢӨҰҮҺІ')
    if any(c in kazakh_chars for c in text):
        return 'kz'
    return 'ru'

# Удаление сообщения через delay
async def delete_after(chat_id: int, message_id: int, delay: int):
    await asyncio.sleep(delay)
    try:
        await bot.delete_message(chat_id=chat_id, message_id=message_id)
    except:
        pass

# Проверка количества приглашений
async def get_invite_count(user_id: int) -> int:
    cursor.execute("SELECT invite_count FROM invites WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()
    return result[0] if result else 0

async def increment_invite_count(user_id: int):
    cursor.execute("INSERT OR REPLACE INTO invites (user_id, invite_count) VALUES (?, COALESCE((SELECT invite_count + 1 FROM invites WHERE user_id = ?), 1))", (user_id, user_id))
    conn.commit()

async def grant_posting_permission(chat_id: int, user_id: int):
    try:
        await bot.restrict_chat_member(chat_id, user_id, permissions=types.ChatPermissions(can_send_messages=True))
    except:
        pass

# Клавиатура с "Подписаться"
def get_subscribe_keyboard():
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Подписаться на канал", url=f"https://t.me/{CHANNEL_ID.lstrip('@')}")]
    ])
    return keyboard

# Клавиатура с "Ещё"
def get_more_keyboard():
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Ещё", callback_data="more")]
    ])
    return keyboard

# Клавиатура для диалогов
def get_main_keyboard():
    keyboard = ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text="Поиск"), KeyboardButton(text="Общение")],
        [KeyboardButton(text="Группы")]
    ], resize_keyboard=True)
    return keyboard

# Клавиатура для групп
def get_groups_keyboard():
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=group['name'], url=group['link']) for group in GROUPS[:3]],
        [InlineKeyboardButton(text="Ещё", callback_data="more")] if len(GROUPS) > 3 else []
    ])
    return keyboard

# Отдельное сообщение с инлайн-кнопкой
async def send_subscribe_button(chat_id: int, language: str):
    await bot.send_message(chat_id, "Подпишись на канал для новостей!", reply_markup=get_subscribe_keyboard())

# /start
@dp.message(Command("start"))
async def start_handler(message: types.Message, state: FSMContext):
    data = await state.get_data()
    language = data.get('language', detect_language(message.text))
    current_state = await state.get_state()
    if current_state == LanguageForm.language.state:
        await message.answer(texts[language]['language_choice'], reply_markup=ReplyKeyboardMarkup(keyboard=[
            [KeyboardButton(text="Русский"), KeyboardButton(text="Қазақша")]
        ], resize_keyboard=True))
        return

    welcome_text = texts[language]['welcome']
    sent = await message.answer(welcome_text, reply_markup=get_main_keyboard())
    await send_subscribe_button(message.chat.id, language)
    asyncio.create_task(delete_after(sent.chat.id, sent.message_id, 60))

# Handler для выбора языка
@dp.message(LanguageForm.language)
async def process_language(message: types.Message, state: FSMContext):
    language = detect_language(message.text)
    if message.text == "Русский":
        language = 'ru'
    elif message.text == "Қазақша":
        language = 'kz'
    else:
        await message.answer(texts[language]['invalid_language'])
        return

    await state.update_data(language=language)
    await state.clear()

    welcome_text = texts[language]['welcome']
    sent = await message.answer(welcome_text, reply_markup=get_main_keyboard())
    await send_subscribe_button(message.chat.id, language)
    asyncio.create_task(delete_after(sent.chat.id, sent.message_id, 60))

# /help
@dp.message(Command("help"))
async def help_handler(message: types.Message, state: FSMContext):
    data = await state.get_data()
    language = data.get('language', detect_language(message.text))
    await message.answer(texts[language]['help'])

# Поиск
@dp.message(lambda message: message.text == "Поиск")
async def search_handler(message: types.Message, state: FSMContext):
    data = await state.get_data()
    language = data.get('language', detect_language(message.text))
    await message.answer(texts[language]['search'])

# Общение
@dp.message(lambda message: message.text == "Общение")
async def chat_handler(message: types.Message, state: FSMContext):
    data = await state.get_data()
    language = data.get('language', detect_language(message.text))
    await message.answer(texts[language]['chat'])

# Группы
@dp.message(lambda message: message.text == "Группы")
async def groups_handler(message: types.Message, state: FSMContext):
    data = await state.get_data()
    language = data.get('language', detect_language(message.text))
    user_id = message.from_user.id
    if is_groups_closed() and user_id != ADMIN_ID:
        await message.answer(texts[language]['closed'], reply_markup=get_subscribe_keyboard())
        return
    await message.answer(texts[language]['groups'], reply_markup=get_groups_keyboard())

# "Ещё"
@dp.callback_query(lambda c: c.data == "more")
async def more_callback(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    language = data.get('language', 'ru')
    await callback.message.answer(texts[language]['more'])
    await callback.answer()

# Handler для новых участников в группах
from aiogram.filters import ChatMemberUpdatedFilter
from aiogram.enums import ChatMemberStatus

@dp.chat_member(ChatMemberUpdatedFilter(
    member_status_changed=ChatMemberStatus.MEMBER
), lambda update: update.chat.type in ['group', 'supergroup'] and update.chat.username in GROUP_USERNAMES)
async def new_member_handler(update: types.ChatMemberUpdated, state: FSMContext):
    user = update.new_chat_member.user
    await bot.restrict_chat_member(update.chat.id, user.id, permissions=types.ChatPermissions(can_send_messages=False))

    inviter_id = update.inviter_user.id if update.inviter_user else None
    if inviter_id and inviter_id != user.id:
        await increment_invite_count(inviter_id)
        invite_count = await get_invite_count(inviter_id)
        if invite_count >= MIN_INVITES:
            for group in GROUP_USERNAMES:
                try:
                    await grant_posting_permission(f"@{group}", inviter_id)
                except:
                    pass

    data = await state.get_data()
    language = data.get('language', 'ru')
    welcome_text = texts[language]['welcome']
    sent = await update.chat.send_message(welcome_text)
    asyncio.create_task(delete_after(update.chat.id, sent.message_id, 60))

# Handler для выхода участников
@dp.chat_member(ChatMemberUpdatedFilter(
    member_status_changed=(ChatMemberStatus.LEFT, ChatMemberStatus.KICKED)
), lambda update: update.chat.type in ['group', 'supergroup'] and update.chat.username in GROUP_USERNAMES)
async def left_member_handler(update: types.ChatMemberUpdated):
    user = update.old_chat_member.user
    await update.chat.send_message(f"👋 {user.mention} покинул чат. До встречи!")

# Handler для закрепленных сообщений
@dp.message(lambda m: m.content_type == 'pinned_message' and m.chat.type in ['group', 'supergroup'] and m.chat.username in GROUP_USERNAMES)
async def pinned_message_handler(message: types.Message):
    await message.reply("📌 Сообщение закреплено! Пожалуйста, читайте внимательно!")

# Проверка времени (закрытие групп с 00:00 до 08:00)
def is_groups_closed():
    now = datetime.now(ZoneInfo(TIMEZONE))
    current_hour = now.hour
    return 0 <= current_hour < 8

# Закрытие базы данных
async def shutdown(dispatcher: Dispatcher):
    conn.close()

# Запуск
async def main():
    try:
        await dp.start_polling(bot)
    finally:
        await shutdown(dp)

if __name__ == "__main__":
    asyncio.run(main())