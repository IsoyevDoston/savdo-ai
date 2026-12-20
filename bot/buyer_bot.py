"""Buyer-facing Telegram bot (Telethon, bot token).

Commands:
  /start            what Savdo AI does
  /find <item> <budget>   search marketplaces, e.g. /find iPhone 15 Pro Max 500
  /new              create a haggle task (item, max price, seller, language)
  /status           list your tasks and their state
  /cancel <id>      cancel an open task

Plain text works too: "iPhone 15 Pro Max $500" runs a search, and
"Haggle on #1" starts negotiating the chosen listing.

When a task is created, `on_task_created` (provided by main.py) starts
the seller chat. The bot itself only talks to buyers; seller chats run
from the user-account client in seller.py.

Buyer UI language: Uzbek by default (the home market). A buyer's
first clear Russian or English message switches their UI language,
detected with the shared trilingual detector in engine/humanizer.py
(`detect_language`); neutral text (commands, product names, numbers)
never locks anyone into the default. Commands stay language-neutral.
Uzbek UI text is clean Uzbek; seller-chat slang lives only in
engine/humanizer.py and never appears here.
"""

from __future__ import annotations

import asyncio
import os
import re

from engine import fmt, parse_price
from engine.humanizer import detect_language
from search import parse_find_command, present_results, search_market
from search.normalize import uzs_per_usd
from search.requests import BuyerRequest, parse_budget_uzs

from .seller import buyer_ping_text, normalize_seller_target
from .store import HaggleTask, TaskStatus, TaskStore

# Every buyer-facing string, in Uzbek, Russian and English. The three
# languages say the same thing with the same numbers and the same
# {placeholders}; tests/test_buyer_bot_i18n.py enforces the parity.
# STRINGS keeps the fee-on texts verbatim (10% of savings, PAY unlocks
# the contact). With FEE_MODE=off (the default, lead-gen pivot) Savdo
# is free for buyers and t() serves _FEE_OFF_STRINGS instead: no
# commission mention, no PAY instruction, the seller contact is shown
# directly. With FEE_MODE=on the old texts and flow return unchanged.
STRINGS = {
    "uz": {
        "welcome": (
            "Salom! Men Savdo AI, xarid agentingizman.\n\n"
            "Mashina, telefon yoki kvartirani xususiyatlari bilan bir marta "
            "tasvirlang. Men Telegram kanallari va OLXni kuzataman, "
            "xususiyatlaringiz bo'yicha filtrlayman, yetishmayotganini "
            "sotuvchidan so'rayman, o'zbekcha yoki ruscha savdolashaman va "
            "natija kartalarini olib kelaman. Byudjetingizdan hech qachon "
            "oshirmayman. Tejamkorlikning 10%ini faqat muvaffaqiyatda "
            "to'laysiz. Tejamkorlik bo'lmasa, komissiya 0.\n\n"
            "/new - tuzilgan so'rov (mashina, telefon, ijara)\n"
            "/find iPhone 15 Pro Max 500 - tez bozor qidiruvi\n"
            "/status - vazifalaringiz\n"
            "/cancel <id> - vazifani bekor qilish"
        ),
        "status_pending": "boshlanishi kutilmoqda",
        "status_negotiating": "hozir savdolashmoqda",
        "status_accepted": "kelishuv tayyor",
        "status_walked_away": "kelishuv yo'q, sotuvchi maksimal narxingizdan yuqori qoldi",
        "status_filter_fail": "xususiyatlar mos kelmadi, savdodan oldin chiqildi",
        "status_handoff": "sotuvchi savol berdi, javobingiz kerak",
        "status_cancelled": "bekor qilingan",
        "task_max_seller": "  maksimal {price} | sotuvchi @{seller}",
        "task_status": "  holat: {status}",
        "task_best_price": "  sotuvchining eng yaxshi narxi: {price}",
        "task_request": "  so'rov: {summary}",
        "task_agreed": "  kelishilgan: {price}",
        "task_savings": "  tejamkorlik {savings} · komissiya (10%) {commission}",
        "task_paid": " · to'langan",
        "task_pay_hint": " · kontaktni ochish uchun PAY deb yozing",
        "task_seller_asks": "  sotuvchi so'raydi: {question}",
        "budget_set": "byudjet belgilangan",
        "no_tasks": "Hozircha vazifalar yo'q. /new birinchi savdoni boshlaydi.",
        "cancel_usage": "Ishlatish: /cancel <vazifa id>. Idlarni /status da ko'ring.",
        "cancel_not_found": "Bu id bilan ochiq vazifa yo'q.",
        "cancelled": "Bekor qilindi: {item} [{id}].",
        "searching": "{item} uchun OLX, Birbir va Telegram kanallari qidirilmoqda...",
        "need_budget": "Avval byudjetingiz kerak. /find <mahsulot> <byudjet> ni ishga tushiring.",
        "haggle_started": (
            "Savdo boshlandi [{id}]: {title}\n"
            "Maksimal {price} ({usd}), sotuvchi @{seller}.\n"
            "E'lon: {url}\n"
            "Kelishuv byudjetingizda yoki undan past bo'lganda sizga yozaman."
        ),
        "find_usage": "Ishlatish: /find iPhone 15 Pro Max 500 (mahsulot, keyin byudjet USD da)",
        "haggle_first": "Avval /find ni ishga tushiring, keyin 'Savdo #1' deb yozing.",
        "no_seller_contact": (
            "{idx}-variant: {title}\n{url}\n"
            "Bu e'londa sotuvchining Telegram kontakti yo'q. E'lonni oching, "
            "sotuvchining Telegram nomini bosing va menga yuboring "
            "(@username). Savdoni darhol boshlayman."
        ),
        "new_category": "Nima sotib olasiz? Yozing: mashina, telefon yoki ijara.",
        "new_category_retry": "Iltimos, /new ni qayta ishga tushiring va mashina, telefon yoki ijara deb yozing.",
        "new_car_make": "Marka va modeli? (masalan: Chevrolet Cobalt)",
        "new_car_years": "Yil oralig'i? (masalan: 2019-2022)",
        "new_car_mileage": "Maksimal probeg? (masalan: 80 000 km)",
        "new_car_gearbox": "Uzatma: avtomat yoki mexanika?",
        "new_car_fuel": "Yoqilg'i: benzin, dizel, gaz yoki har qanday?",
        "new_car_paint": "Kraska: kraska yo'q yoki har qanday?",
        "new_phone_model": "Telefon modeli? (masalan: iPhone 13)",
        "new_phone_storage": "Xotira GB? (64, 128, 256, 512 yoki har qanday)",
        "new_phone_battery": "Batareya kamida %? (masalan: 85)",
        "new_phone_repair": "Ta'mir: ochilmagan yoki har qanday?",
        "new_rent_rooms": "Nechta xona? (masalan: 2)",
        "new_city": "Shahar? (masalan: Toshkent)",
        "new_budget": "Byudjet so'mda? (120 mln, 3.5 mln yoki 120000000, hammasi ishlaydi)",
        "new_budget_bad": "Bu byudjetni o'qiy olmadim. /new ni qayta ishga tushiring.",
        "new_seller": "Sotuvchi nomi yoki e'lon havolasi? (@seller yoki t.me/seller)",
        "new_chat_lang": "Chat tili: uz, ru, en yoki auto (sotuvchiga moslash)?",
        "new_created": (
            "So'rov yaratildi [{id}]: {summary}.\n"
            "Sotuvchi @{seller}. Avval xususiyatlarni sotuvchi bilan "
            "tekshiraman, mos kelmasa savdodan oldin chiqaman, keyin "
            "savdolashaman. Tejamkorlikning 10%ini faqat muvaffaqiyatda "
            "to'laysiz."
        ),
        "pay_success": "Demo to'lov muvaffaqiyatli (Click/Payme simulyatsiyasi, haqiqiy pul yo'q).",
        "no_unpaid_deal": "To'lanmagan kelishuv kutilmayapti. Kelishuvlar savdodan keyin shu yerda chiqadi.",
        "plain_help": (
            "Menga mahsulot va byudjet yuboring, masalan: iPhone 15 Pro Max $500\n"
            "Yoki /find, /new, /status dan foydalaning."
        ),
    },
    "ru": {
        "welcome": (
            "Здравствуйте! Я Savdo AI, ваш агент по покупкам.\n\n"
            "Опишите машину, телефон или квартиру один раз, с "
            "характеристиками. Я смотрю каналы Telegram и OLX, фильтрую по "
            "вашим характеристикам, спрашиваю продавца о недостающем, "
            "торгуюсь на узбекском или русском и приношу карточки "
            "результатов. Я никогда не предлагаю выше вашего бюджета. Вы "
            "платите 10% от экономии, только при успехе. Нет экономии, "
            "комиссия 0.\n\n"
            "/new - структурированный запрос (машина, телефон, аренда)\n"
            "/find iPhone 15 Pro Max 500 - быстрый поиск по рынку\n"
            "/status - ваши задачи\n"
            "/cancel <id> - отменить задачу"
        ),
        "status_pending": "ожидает начала",
        "status_negotiating": "торг идёт сейчас",
        "status_accepted": "сделка готова",
        "status_walked_away": "сделки нет, продавец остался выше вашего максимума",
        "status_filter_fail": "характеристики не подходят, вышли до торга",
        "status_handoff": "продавец задал вопрос, нужен ваш ответ",
        "status_cancelled": "отменено",
        "task_max_seller": "  максимум {price} | продавец @{seller}",
        "task_status": "  статус: {status}",
        "task_best_price": "  лучшая цена продавца: {price}",
        "task_request": "  запрос: {summary}",
        "task_agreed": "  согласовано: {price}",
        "task_savings": "  экономия {savings} · комиссия (10%) {commission}",
        "task_paid": " · оплачено",
        "task_pay_hint": " · ответьте PAY, чтобы открыть контакт",
        "task_seller_asks": "  продавец спрашивает: {question}",
        "budget_set": "бюджет задан",
        "no_tasks": "Задач пока нет. /new начинает ваш первый торг.",
        "cancel_usage": "Использование: /cancel <id задачи>. Id смотрите в /status.",
        "cancel_not_found": "Открытой задачи с таким id нет.",
        "cancelled": "Отменено: {item} [{id}].",
        "searching": "Ищу {item} в OLX, Birbir и каналах Telegram...",
        "need_budget": "Сначала нужен ваш бюджет. Запустите /find <товар> <бюджет>.",
        "haggle_started": (
            "Торг начат [{id}]: {title}\n"
            "Максимум {price} ({usd}), продавец @{seller}.\n"
            "Объявление: {url}\n"
            "Напишу вам, когда сделка будет в вашем бюджете или ниже."
        ),
        "find_usage": "Использование: /find iPhone 15 Pro Max 500 (товар, затем бюджет в USD)",
        "haggle_first": "Сначала запустите /find, затем ответьте 'Торг #1'.",
        "no_seller_contact": (
            "Вариант {idx}: {title}\n{url}\n"
            "У этого объявления нет контакта продавца в Telegram. Откройте "
            "его, нажмите имя продавца в Telegram и пришлите его мне "
            "(@username). Я сразу начну торг."
        ),
        "new_category": "Что покупаете? Ответьте: машина, телефон или аренда.",
        "new_category_retry": "Запустите /new ещё раз и ответьте: машина, телефон или аренда.",
        "new_car_make": "Марка и модель? (например: Chevrolet Cobalt)",
        "new_car_years": "Диапазон лет? (например: 2019-2022)",
        "new_car_mileage": "Максимальный пробег? (например: 80 000 км)",
        "new_car_gearbox": "Коробка: автомат или механика?",
        "new_car_fuel": "Топливо: бензин, дизель, газ или любое?",
        "new_car_paint": "Краска: без краски или любая?",
        "new_phone_model": "Модель телефона? (например: iPhone 13)",
        "new_phone_storage": "Память GB? (64, 128, 256, 512 или любая)",
        "new_phone_battery": "Батарея минимум %? (например: 85)",
        "new_phone_repair": "Ремонт: не вскрывался или любой?",
        "new_rent_rooms": "Сколько комнат? (например: 2)",
        "new_city": "Город? (например: Ташкент)",
        "new_budget": "Бюджет в сумах? (120 млн, 3.5 млн или 120000000, всё работает)",
        "new_budget_bad": "Не смог прочитать этот бюджет. Запустите /new ещё раз.",
        "new_seller": "Имя продавца или ссылка на объявление? (@seller или t.me/seller)",
        "new_chat_lang": "Язык чата: uz, ru, en или auto (зеркалить продавца)?",
        "new_created": (
            "Запрос создан [{id}]: {summary}.\n"
            "Продавец @{seller}. Сначала проверяю характеристики с "
            "продавцом, выхожу до торга, если они не подходят, затем "
            "торгуюсь. Вы платите 10% от экономии только при успехе."
        ),
        "pay_success": "Демо-оплата успешна (симуляция Click/Payme, настоящих денег нет).",
        "no_unpaid_deal": "Неоплаченной сделки не ждёт. Сделки появляются здесь после торга.",
        "plain_help": (
            "Пришлите мне товар и бюджет, например: iPhone 15 Pro Max $500\n"
            "Или используйте /find, /new, /status."
        ),
    },
    "en": {
        "welcome": (
            "Hello! I am Savdo AI, your buying agent.\n\n"
            "Describe the car, phone or flat once, with characteristics. I "
            "watch Telegram channels and OLX, filter by your "
            "characteristics, ask the seller about anything missing, "
            "haggle in Uzbek or Russian, and bring you result cards. I "
            "never offer above your budget. You pay 10% of savings, only "
            "on success. No savings, commission 0.\n\n"
            "/new - structured request (car, phone, rent)\n"
            "/find iPhone 15 Pro Max 500 - quick market search\n"
            "/status - your tasks\n"
            "/cancel <id> - cancel a task"
        ),
        "status_pending": "waiting to start",
        "status_negotiating": "haggling now",
        "status_accepted": "deal done",
        "status_walked_away": "no deal, seller stayed above your max",
        "status_filter_fail": "characteristics do not fit, exited before haggle",
        "status_handoff": "seller asked a question, needs you",
        "status_cancelled": "cancelled",
        "task_max_seller": "  max {price} | seller @{seller}",
        "task_status": "  status: {status}",
        "task_best_price": "  best seller price: {price}",
        "task_request": "  request: {summary}",
        "task_agreed": "  agreed: {price}",
        "task_savings": "  savings {savings} · commission (10%) {commission}",
        "task_paid": " · paid",
        "task_pay_hint": " · reply PAY to reveal contact",
        "task_seller_asks": "  seller asks: {question}",
        "budget_set": "budget set",
        "no_tasks": "No tasks yet. /new starts your first haggle.",
        "cancel_usage": "Usage: /cancel <task id>. See /status for ids.",
        "cancel_not_found": "No open task with that id.",
        "cancelled": "Cancelled: {item} [{id}].",
        "searching": "Searching OLX, Birbir and Telegram channels for {item}...",
        "need_budget": "I need your budget first. Run /find <item> <budget>.",
        "haggle_started": (
            "Haggle started [{id}]: {title}\n"
            "Max {price} ({usd}), seller @{seller}.\n"
            "Listing: {url}\n"
            "I ping you when the deal is at or under your budget."
        ),
        "find_usage": "Usage: /find iPhone 15 Pro Max 500 (item, then budget in USD)",
        "haggle_first": "Run /find first, then reply 'Haggle on #1'.",
        "no_seller_contact": (
            "Option {idx}: {title}\n{url}\n"
            "This listing has no Telegram seller contact. Open it, tap the "
            "seller's Telegram username, and send it to me (@username). "
            "I start the haggle right away."
        ),
        "new_category": "What are you buying? Reply: car, phone, or rent.",
        "new_category_retry": "Please run /new again and reply car, phone, or rent.",
        "new_car_make": "Make and model? (for example: Chevrolet Cobalt)",
        "new_car_years": "Year range? (for example: 2019-2022)",
        "new_car_mileage": "Max mileage? (for example: 80 000 km)",
        "new_car_gearbox": "Gearbox: automatic or manual?",
        "new_car_fuel": "Fuel: petrol, diesel, gas, or any?",
        "new_car_paint": "Paint: no paint or any?",
        "new_phone_model": "Phone model? (for example: iPhone 13)",
        "new_phone_storage": "Storage GB? (64, 128, 256, 512, or any)",
        "new_phone_battery": "Battery at least %? (for example: 85)",
        "new_phone_repair": "Repair: never opened or any?",
        "new_rent_rooms": "How many rooms? (for example: 2)",
        "new_city": "City? (for example: Tashkent)",
        "new_budget": "Budget in so'm? (120 mln, 3.5 mln, or 120000000 all work)",
        "new_budget_bad": "I could not read that budget. Run /new again.",
        "new_seller": "Seller username or listing link? (@seller or t.me/seller)",
        "new_chat_lang": "Chat language: uz, ru, en, or auto (mirror the seller)?",
        "new_created": (
            "Request created [{id}]: {summary}.\n"
            "Seller @{seller}. I check the characteristics with the seller "
            "first, exit before haggling if they do not fit, then haggle. "
            "You pay 10% of savings only on success."
        ),
        "pay_success": "Demo payment successful (Click/Payme simulation, no real money).",
        "no_unpaid_deal": "No unpaid deal waiting. Deals appear here after a haggle.",
        "plain_help": (
            "Send me an item and budget, for example: iPhone 15 Pro Max $500\n"
            "Or use /find, /new, /status."
        ),
    },
}

# Fee-off overrides (FEE_MODE=off, the default): Savdo is free for
# buyers, partners pay Savdo. These replace the STRINGS entries of the
# same key in t(); keys not listed here are unchanged. "pay_free" is
# fee-off only (the PAY reply when there is nothing to pay). The three
# languages keep the same numbers and {placeholders} per key, like
# STRINGS; tests/test_buyer_bot_i18n.py enforces that too.
_FEE_OFF_STRINGS = {
    "uz": {
        "welcome": (
            "Salom! Men Savdo AI, xarid agentingizman.\n\n"
            "Mashina, telefon yoki kvartirani xususiyatlari bilan bir marta "
            "tasvirlang. Men Telegram kanallari va OLXni kuzataman, "
            "xususiyatlaringiz bo'yicha filtrlayman, yetishmayotganini "
            "sotuvchidan so'rayman, o'zbekcha yoki ruscha savdolashaman va "
            "natija kartalarini olib kelaman. Byudjetingizdan hech qachon "
            "oshirmayman. Savdo xaridorlar uchun bepul. Hamkorlar Savdoga "
            "to'laydi, siz hech narsa to'lamaysiz.\n\n"
            "/new - tuzilgan so'rov (mashina, telefon, ijara)\n"
            "/find iPhone 15 Pro Max 500 - tez bozor qidiruvi\n"
            "/status - vazifalaringiz\n"
            "/cancel <id> - vazifani bekor qilish"
        ),
        "task_savings": "  tejamkorlik {savings}",
        "task_pay_hint": " · sotuvchi kontakti: @{seller}",
        "new_created": (
            "So'rov yaratildi [{id}]: {summary}.\n"
            "Sotuvchi @{seller}. Avval xususiyatlarni sotuvchi bilan "
            "tekshiraman, mos kelmasa savdodan oldin chiqaman, keyin "
            "savdolashaman. Savdo xaridorlar uchun bepul, siz hech narsa "
            "to'lamaysiz."
        ),
        "pay_free": (
            "Savdo xaridorlar uchun bepul, to'lov kerak emas. Hamkorlar "
            "Savdoga to'laydi, siz hech narsa to'lamaysiz. Sotuvchi "
            "kontakti kelishuv kartasida to'g'ridan-to'g'ri ko'rsatilgan."
        ),
    },
    "ru": {
        "welcome": (
            "Здравствуйте! Я Savdo AI, ваш агент по покупкам.\n\n"
            "Опишите машину, телефон или квартиру один раз, с "
            "характеристиками. Я смотрю каналы Telegram и OLX, фильтрую по "
            "вашим характеристикам, спрашиваю продавца о недостающем, "
            "торгуюсь на узбекском или русском и приношу карточки "
            "результатов. Я никогда не предлагаю выше вашего бюджета. "
            "Savdo бесплатен для покупателей. Партнёры платят Savdo, вы "
            "ничего не платите.\n\n"
            "/new - структурированный запрос (машина, телефон, аренда)\n"
            "/find iPhone 15 Pro Max 500 - быстрый поиск по рынку\n"
            "/status - ваши задачи\n"
            "/cancel <id> - отменить задачу"
        ),
        "task_savings": "  экономия {savings}",
        "task_pay_hint": " · контакт продавца: @{seller}",
        "new_created": (
            "Запрос создан [{id}]: {summary}.\n"
            "Продавец @{seller}. Сначала проверяю характеристики с "
            "продавцом, выхожу до торга, если они не подходят, затем "
            "торгуюсь. Savdo бесплатен для покупателей, вы ничего не "
            "платите."
        ),
        "pay_free": (
            "Savdo бесплатен для покупателей, платить ничего не нужно. "
            "Партнёры платят Savdo, вы ничего не платите. Контакт "
            "продавца показан прямо в карточке сделки."
        ),
    },
    "en": {
        "welcome": (
            "Hello! I am Savdo AI, your buying agent.\n\n"
            "Describe the car, phone or flat once, with characteristics. I "
            "watch Telegram channels and OLX, filter by your "
            "characteristics, ask the seller about anything missing, "
            "haggle in Uzbek or Russian, and bring you result cards. I "
            "never offer above your budget. Savdo is free for buyers. "
            "Partners pay Savdo, you pay nothing.\n\n"
            "/new - structured request (car, phone, rent)\n"
            "/find iPhone 15 Pro Max 500 - quick market search\n"
            "/status - your tasks\n"
            "/cancel <id> - cancel a task"
        ),
        "task_savings": "  savings {savings}",
        "task_pay_hint": " · seller contact: @{seller}",
        "new_created": (
            "Request created [{id}]: {summary}.\n"
            "Seller @{seller}. I check the characteristics with the seller "
            "first, exit before haggling if they do not fit, then haggle. "
            "Savdo is free for buyers, you pay nothing."
        ),
        "pay_free": (
            "Savdo is free for buyers, so there is nothing to pay. "
            "Partners pay Savdo, you pay nothing. The seller contact is "
            "shown directly in your deal card."
        ),
    },
}


def _fee_mode() -> str:
    """'on' only when FEE_MODE=on; the default is 'off' (free buyers)."""
    try:
        from engine.money import fee_mode

        mode = fee_mode()
    except Exception:
        mode = os.environ.get("FEE_MODE", "off")
    return "on" if str(mode).strip().lower() == "on" else "off"


def _fee_on() -> bool:
    return _fee_mode() == "on"


# Back-compat aliases (English); handlers use t() with the buyer language.
WELCOME = STRINGS["en"]["welcome"]

_STATUS_KEYS = {
    TaskStatus.PENDING: "status_pending",
    TaskStatus.NEGOTIATING: "status_negotiating",
    TaskStatus.ACCEPTED: "status_accepted",
    TaskStatus.WALKED_AWAY: "status_walked_away",
    TaskStatus.FILTER_FAIL: "status_filter_fail",
    TaskStatus.HANDOFF: "status_handoff",
    TaskStatus.CANCELLED: "status_cancelled",
}

STATUS_LABEL = {status: STRINGS["en"][key] for status, key in _STATUS_KEYS.items()}

# buyer_id -> (ranked results, budget_usd, query) from their last /find
_LAST_SEARCH: dict[int, tuple] = {}
# buyer_id -> (listing, budget_usd) waiting for a seller username
_PENDING_HAGGLE: dict[int, tuple] = {}
# buyer_id -> UI language ("uz" | "ru" | "en"). The task store keeps
# tasks, not buyer profiles, so the UI language lives here in memory;
# a buyer's task `lang` is the seller-chat language, a different thing.
_BUYER_LANG: dict[int, str] = {}

# /new answers accepted in every UI language (the prompt asks in the
# buyer's language, so the parser must understand the answer).
_CATEGORY_WORDS = {
    "car": "car", "mashina": "car", "avto": "car",
    "машина": "car", "авто": "car",
    "phone": "phone", "telefon": "phone", "телефон": "phone",
    "rent": "rent", "ijara": "rent", "arenda": "rent", "kvartira": "rent",
    "аренда": "rent", "квартира": "rent",
}

_CHAT_LANG_WORDS = {
    "uz": "uz", "o'zbek": "uz", "uzbek": "uz", "узбекский": "uz",
    "ru": "ru", "rus": "ru", "russian": "ru", "русский": "ru",
    "en": "en", "ingliz": "en", "english": "en", "английский": "en",
    "auto": "auto", "avto": "auto", "авто": "auto",
}

# Demo-payment trigger words (PAY stays the neutral keyword in every
# language; the localized words work too).
_PAY_WORDS = ("pay", "pay 10%", "оплатить", "оплата", "to'lash", "tolash", "to'la")


def t(lang: str, key: str, **kw) -> str:
    """Localized buyer string; unknown languages fall back to Uzbek.

    With FEE_MODE=off the _FEE_OFF_STRINGS override wins for its keys;
    with FEE_MODE=on the STRINGS text is served exactly as before.
    """
    lang = lang if lang in STRINGS else "uz"
    if not _fee_on() and key in _FEE_OFF_STRINGS[lang]:
        template = _FEE_OFF_STRINGS[lang][key]
    elif key in STRINGS[lang]:
        template = STRINGS[lang][key]
    else:  # fee-off-only keys (pay_free) stay resolvable in any mode
        template = _FEE_OFF_STRINGS[lang][key]
    return template.format(**kw) if kw else template


def _clear_lang(text: str) -> str | None:
    """Detected language only when `text` carries a clear signal.

    `detect_language` falls back to its `default` on neutral text
    (commands, product names, numbers), so a result that is the same
    for every default is a real signal; anything else is neutral and
    must not lock the buyer into the Uzbek default.
    """
    if not text or not text.strip():
        return None
    # Usernames and links carry no language signal ("@seller" would
    # otherwise trip the detector's "sell" marker and flip the buyer
    # to English for sending a seller contact).
    cleaned = re.sub(r"@\w+|t\.me/\S+|https?://\S+", " ", text)
    if not cleaned.strip():
        return None
    found = {detect_language(cleaned, default=d) for d in ("uz", "ru", "en")}
    return found.pop() if len(found) == 1 else None


def buyer_lang(sender_id: int, text: str | None = None) -> str:
    """The buyer's UI language: stored, else detected, else Uzbek.

    A clear uz/ru/en signal in `text` updates the stored language;
    neutral text keeps the stored language (Uzbek when none is stored).
    """
    if text:
        clear = _clear_lang(text)
        if clear:
            _BUYER_LANG[sender_id] = clear
            return clear
    return _BUYER_LANG.get(sender_id, "uz")


def format_task(task: HaggleTask, lang: str = "uz") -> str:
    lines = [
        f"[{task.id}] {task.item}",
        t(lang, "task_max_seller", price=fmt(task.max_price),
          seller=normalize_seller_target(task.seller)),
        t(lang, "task_status", status=t(lang, _STATUS_KEYS[task.status])),
    ]
    if task.best_seller_price:
        lines.append(t(lang, "task_best_price", price=fmt(task.best_seller_price)))
    if task.request:
        lines.append(t(lang, "task_request", summary=task.request.get("summary", "")))
    if task.agreed_price:
        lines.append(t(lang, "task_agreed", price=fmt(task.agreed_price)))
        from search.funnel import commission_uzs

        savings, commission = commission_uzs(task.listing_price, task.agreed_price)
        if _fee_on():
            lines.append(t(lang, "task_savings", savings=fmt(savings),
                           commission=fmt(commission))
                         + (t(lang, "task_paid") if task.paid else t(lang, "task_pay_hint")))
        else:
            # Free for buyers: savings only, seller contact shown
            # directly, no PAY instruction and no paid state.
            lines.append(t(lang, "task_savings", savings=fmt(savings))
                         + t(lang, "task_pay_hint",
                             seller=normalize_seller_target(task.seller)))
    if task.handoff_question:
        lines.append(t(lang, "task_seller_asks", question=task.handoff_question))
    return "\n".join(lines)


def parse_max_price_input(text: str) -> int | None:
    """Buyer typed a max price: '3500000', '3 500 000', '3.5 mln'."""
    return parse_price(text)


def fmt_usd_note(budget_usd, lang: str = "uz") -> str:
    return f"${budget_usd:,.0f}" if budget_usd else t(lang, "budget_set")


def register_handlers(client, store: TaskStore, on_task_created) -> None:
    """Attach buyer-bot handlers to a Telethon client.

    `on_task_created(task)` is an async callable that starts the seller
    chat for a fresh task.
    """
    from telethon import events

    @client.on(events.NewMessage(pattern=r"^/start"))
    async def start(event):
        await event.respond(t(buyer_lang(event.sender_id, event.raw_text), "welcome"))

    @client.on(events.NewMessage(pattern=r"^/help"))
    async def help_cmd(event):
        await event.respond(t(buyer_lang(event.sender_id, event.raw_text), "welcome"))

    @client.on(events.NewMessage(pattern=r"^/status"))
    async def status(event):
        lang = buyer_lang(event.sender_id, event.raw_text)
        tasks = store.for_buyer(event.sender_id)
        if not tasks:
            await event.respond(t(lang, "no_tasks"))
            return
        await event.respond("\n\n".join(format_task(task, lang) for task in tasks))

    @client.on(events.NewMessage(pattern=r"^/cancel(?:\s+(\S+))?"))
    async def cancel(event):
        lang = buyer_lang(event.sender_id, event.raw_text)
        task_id = (event.pattern_match.group(1) or "").strip()
        if not task_id:
            await event.respond(t(lang, "cancel_usage"))
            return
        task = store.cancel(task_id, event.sender_id)
        if task is None:
            await event.respond(t(lang, "cancel_not_found"))
        else:
            await event.respond(t(lang, "cancelled", item=task.item, id=task.id))

    async def run_search(event, item: str, budget_usd, lang: str):
        await event.respond(t(lang, "searching", item=item))
        ranked, _counts = await asyncio.to_thread(search_market, item, budget_usd)
        _LAST_SEARCH[event.sender_id] = (ranked, budget_usd, item)
        # Result cards come from search.present_results; the buyer-bot
        # messages around them are localized here.
        await event.respond(present_results(ranked, item, budget_usd, lang=lang))

    async def start_haggle(event, listing, budget_usd, seller_raw: str, lang: str):
        max_price = int(round(budget_usd * uzs_per_usd())) if budget_usd else 0
        if not max_price:
            await event.respond(t(lang, "need_budget"))
            return
        # Structured request from the search query, so the seller chat
        # clarifies missing characteristics before haggling.
        request = BuyerRequest.parse_free_text(listing.title)
        request.budget_uzs = max_price
        task = store.create(
            buyer_id=event.sender_id, item=listing.title[:80],
            max_price=max_price, seller=seller_raw, lang="auto",
            request=request.to_dict(), listing_text=listing.text,
            listing_price=listing.price_uzs,
        )
        await event.respond(t(
            lang, "haggle_started", id=task.id, title=listing.title,
            price=fmt(task.max_price), usd=fmt_usd_note(budget_usd, lang),
            seller=normalize_seller_target(seller_raw), url=listing.url))
        await on_task_created(task)

    @client.on(events.NewMessage(pattern=r"^/find(?:@\w+)?\s+.+"))
    async def find_cmd(event):
        lang = buyer_lang(event.sender_id, event.raw_text)
        parsed = parse_find_command(event.raw_text)
        if not parsed:
            await event.respond(t(lang, "find_usage"))
            return
        item, budget_usd = parsed
        await run_search(event, item, budget_usd, lang)

    # The haggle trigger works in every UI language; the localized
    # "haggle_first" hint names the word for the buyer's language.
    @client.on(events.NewMessage(pattern=r"(?i)^(?:haggle|savdo|торг)\s+(?:on\s+)?#?(\d+)"))
    async def haggle_on(event):
        lang = buyer_lang(event.sender_id, event.raw_text)
        idx = int(event.pattern_match.group(1))
        last = _LAST_SEARCH.get(event.sender_id)
        if not last or not (1 <= idx <= len(last[0])):
            await event.respond(t(lang, "haggle_first"))
        else:
            ranked, budget_usd, _query = last
            listing = ranked[idx - 1].listing
            if listing.seller_contact:
                await start_haggle(event, listing, budget_usd, listing.seller_contact, lang)
            else:
                _PENDING_HAGGLE[event.sender_id] = (listing, budget_usd)
                await event.respond(t(lang, "no_seller_contact", idx=idx,
                                      title=listing.title, url=listing.url))
        # plain_text would also match this text; stop dispatch so the
        # buyer gets one reply, not haggle-started plus help.
        _stop = getattr(events, "StopPropagation", None)
        if _stop is not None:
            raise _stop

    @client.on(events.NewMessage(pattern=r"^/new"))
    async def new_task(event):
        """Structured request (deck slide 3): characteristics first."""
        ui_lang = buyer_lang(event.sender_id, event.raw_text)
        async with client.conversation(event.chat_id, timeout=600) as conv:
            async def ask(key: str) -> str:
                nonlocal ui_lang
                await conv.send_message(t(ui_lang, key))
                answer = (await conv.get_response()).raw_text.strip()
                # A clear-language answer switches the rest of the flow.
                clear = _clear_lang(answer)
                if clear:
                    ui_lang = clear
                    _BUYER_LANG[event.sender_id] = clear
                return answer

            category = _CATEGORY_WORDS.get((await ask("new_category")).lower())
            if category is None:
                await conv.send_message(t(ui_lang, "new_category_retry"))
                return
            req = BuyerRequest(category=category)

            if category == "car":
                make_model = await ask("new_car_make")
                parsed = BuyerRequest.parse_free_text(make_model)
                req.make, req.model = parsed.make, parsed.model or make_model
                years = await ask("new_car_years")
                year_parsed = BuyerRequest.parse_free_text(years)
                req.year_min, req.year_max = year_parsed.year_min, year_parsed.year_max
                mileage = await ask("new_car_mileage")
                req.max_mileage_km = BuyerRequest.parse_free_text(mileage).max_mileage_km
                trans = (await ask("new_car_gearbox")).lower()
                req.transmission = "automatic" if any(
                    w in trans for w in ("avtomat", "автомат", "automat")) else \
                    "manual" if any(
                        w in trans for w in ("mexan", "механ", "manual")) else ""
                fuel = (await ask("new_car_fuel")).lower()
                req.fuel = {"benzin": "petrol", "бензин": "petrol", "petrol": "petrol",
                            "gasoline": "petrol", "dizel": "diesel",
                            "дизель": "diesel", "diesel": "diesel",
                            "gaz": "gas", "газ": "gas", "gas": "gas"}.get(fuel, "")
                paint = (await ask("new_car_paint")).lower()
                req.paint = "no_paint" if "no" in paint or "yo" in paint or \
                    "без" in paint or "нет" in paint else "any"
            elif category == "phone":
                req.model = await ask("new_phone_model")
                storage = await ask("new_phone_storage")
                # Parse with the model as context: a bare "128 GB" has no
                # phone signal and the parser drops the storage.
                req.storage_gb = BuyerRequest.parse_free_text(
                    f"{req.model} {storage} GB").storage_gb
                battery = await ask("new_phone_battery")
                digits = "".join(ch for ch in battery if ch.isdigit())
                req.battery_min_pct = int(digits) if digits else None
                repair = (await ask("new_phone_repair")).lower()
                req.repair = "never_opened" if "never" in repair or "ochil" in repair or \
                    "не" in repair or "вскры" in repair else "any"
            else:
                rooms = await ask("new_rent_rooms")
                digits = "".join(ch for ch in rooms if ch.isdigit())
                req.rooms = int(digits) if digits else None

            req.city = await ask("new_city")
            budget_raw = await ask("new_budget")
            req.budget_uzs = parse_budget_uzs(budget_raw)
            if not req.budget_uzs:
                await conv.send_message(t(ui_lang, "new_budget_bad"))
                return
            seller = await ask("new_seller")
            chat_lang = _CHAT_LANG_WORDS.get((await ask("new_chat_lang")).lower(), "auto")
            req.lang = chat_lang if chat_lang in ("uz", "ru", "en") else "uz"

            task = store.create(
                buyer_id=event.sender_id, item=req.item_name,
                max_price=req.budget_uzs, seller=seller, lang=chat_lang,
                request=req.to_dict(),
            )
            await conv.send_message(t(
                ui_lang, "new_created", id=task.id,
                summary=req.summary(lang=ui_lang),
                seller=normalize_seller_target(task.seller)))
            await on_task_created(task)

    @client.on(events.NewMessage(incoming=True, func=lambda e: bool(e.raw_text) and not e.raw_text.startswith("/")))
    async def plain_text(event):
        text = event.raw_text.strip()
        lang = buyer_lang(event.sender_id, text)
        # Demo payment: reveal the seller contact after PAY. With
        # FEE_MODE=off there is nothing to pay: PAY just confirms
        # Savdo is free and re-shows the deal card with the contact.
        if text.lower() in _PAY_WORDS:
            if not _fee_on():
                deals = [task for task in store.for_buyer(event.sender_id)
                         if task.status is TaskStatus.ACCEPTED]
                reply = t(lang, "pay_free")
                if deals:
                    reply += "\n" + buyer_ping_text(deals[-1], None, lang=lang)
                await event.respond(reply)
                return
            accepted = [task for task in store.for_buyer(event.sender_id)
                        if task.status is TaskStatus.ACCEPTED and not task.paid]
            if accepted:
                task = accepted[-1]
                task.paid = True
                store.save()
                # The deal card text comes from bot.seller.buyer_ping_text;
                # the payment line above it is localized here.
                await event.respond(t(lang, "pay_success") + "\n" + buyer_ping_text(task, None, lang=lang))
            else:
                await event.respond(t(lang, "no_unpaid_deal"))
            return
        # Pending haggle: buyer sends the seller's @username.
        pending = _PENDING_HAGGLE.get(event.sender_id)
        if pending and (text.startswith("@") or "t.me/" in text):
            listing, budget_usd = pending
            del _PENDING_HAGGLE[event.sender_id]
            await start_haggle(event, listing, budget_usd, text, lang)
            return
        # Natural search: "iPhone 15 Pro Max $500"
        parsed = parse_find_command(text)
        if parsed:
            item, budget_usd = parsed
            await run_search(event, item, budget_usd, lang)
            return
        await event.respond(t(lang, "plain_help"))
