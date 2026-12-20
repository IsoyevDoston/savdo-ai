"""Seller-facing content for Savdo AI: landing view + FAQ (uz/ru/en).

Plain dicts the web layer can render directly (pages.py / web.py).
Honesty rules baked into the copy:

- Savdo is a buyer-side agent. It writes because a real buyer asked
  it to check a listing and negotiate inside that buyer's budget.
- The agent never offers above the buyer's max, never asks for
  prepayment, card numbers, or codes, and never holds money.
- The buyer pays the seller directly, in person, after inspection.
- The seller pays Savdo nothing, and neither does the buyer:
  Savdo is free for buyers and earns from partners.
- One word stops everything: STOP / YO'Q / НЕТ. After that the
  agent sends one short polite closing and never writes again.
- Contact details come only from the seller's own public listing.

Live site: https://savdo-ai-production.up.railway.app
"""

from __future__ import annotations

SUPPORTED_LANGS = ("uz", "ru", "en")
DEFAULT_LANG = "uz"
SITE_URL = "https://savdo-ai-production.up.railway.app"

# One-word opt-outs taught to sellers. STOP works in every language;
# the FSM (engine/seller_fsm.py) also accepts phrases like
# "kerak emas" / "не надо" / "stop messaging".
OPT_OUT_WORDS = {
    "uz": "YO'Q",
    "ru": "НЕТ",
    "en": "STOP",
}
UNIVERSAL_OPT_OUT_WORD = "STOP"


def _lang(lang: str | None) -> str:
    return lang if lang in SUPPORTED_LANGS else DEFAULT_LANG


# ------------------------------------------------------------------ landing

SELLER_LANDING = {
    "uz": {
        "lang": "uz",
        "title": "Sotuvchi uchun: Savdo AI sizga yozdimi?",
        "subtitle": (
            "Savdo: xaridor nomidan yozadigan agent. Xaridor e'loningizni "
            "ko'rdi va Savdodan narxni so'rab, kelishib ko'rishni iltimos qildi."
        ),
        "what_is_savdo": [
            "Savdo AI xaridorlarga OLX va Telegramdan kerakli tovarni topish, "
            "holatini tekshirish va narx bo'yicha kelishishga yordam beradi.",
            "Agent xaridor belgilagan eng yuqori narxdan (byudjetdan) hech "
            "qachon oshmaydi. Kelishilgan narxda xaridor siz bilan o'zi "
            "uchrashadi, tovarni tekshiradi va pulni sizga to'g'ridan-to'g'ri beradi.",
            "Siz Savdoga hech narsa to'lamaysiz, xaridor ham to'lamaydi: "
            "Savdo xaridorlar uchun bepul, daromad hamkorlardan. Siz kelishilgan narxni to'liq olasiz.",
        ],
        "why_agent_writes": [
            "Xaridor e'loningizdagi tovarni olmoqchi, lekin avval narx va "
            "holatni aniqlashtirmoqchi.",
            "Agent avval holatni so'raydi (masalan, batareya, probeg, kraska), "
            "keyin xaridor byudjeti ichida narx taklif qiladi.",
            "Yetkazib berish, to'lov yoki uchrashuv kabi savollarga agent "
            "o'zi javob bermaydi, savolni xaridorga yuboradi va uning "
            "javobini sizga yetkazadi.",
        ],
        "what_you_can_do": [
            {
                "action": "Qabul qilish",
                "how": "Narxga rozi bo'lsangiz, «Kelishdik» deb yozing yoki kelishgan narxni yuboring.",
                "example": "Kelishdik, 3 400 000",
            },
            {
                "action": "Narx taklif qilish",
                "how": "O'z narxingizni yozing. Agent xaridor byudjeti ichida bo'lsa qabul qiladi, bo'lmasa qarshi taklif beradi.",
                "example": "Oxirgi narx 3 800 000",
            },
            {
                "action": "Savol berish",
                "how": "Yetkazib berish, uchrashuv joyi yoki to'lov haqida so'rang, agent savolni xaridorga yetkazadi.",
                "example": "Qayerda uchrashamiz?",
            },
            {
                "action": "Rad etish",
                "how": "Sotmoqchi bo'lmasangiz, shunday yozing. Agent rahmat aytib, suhbatni yopadi.",
                "example": "Yo'q, sotmayman",
            },
            {
                "action": "Yozishmalarni to'xtatish",
                "how": "Bitta so'z yozing: YO'Q (yoki STOP). Agent bitta qisqa xayrlashuv yozadi va boshqa hech qachon yozmaydi.",
                "example": "YO'Q",
            },
        ],
        "opt_out": {
            "word": OPT_OUT_WORDS["uz"],
            "also_accepted": ["STOP", "kerak emas", "yozmang"],
            "instruction": (
                "Yozishmalarni to'xtatish uchun bitta so'z yozing: YO'Q. "
                "Shundan keyin Savdo sizga boshqa yozmaydi."
            ),
        },
        "safety": [
            "Savdo hech qachon oldindan to'lov so'ramaydi.",
            "Savdo karta raqami, SMS-kod yoki parol so'ramaydi. Kim so'rasa, u Savdo emas, firibgar.",
            "Savdo pulni ushlab turmaydi va o'rtada pul o'tkazmaydi. Xaridor pulni sizga o'zi, uchrashuvda beradi.",
            "Tovarni berishdan oldin xaridor bilan uchrashing, tovar va hujjatlarni shaxsan tekshiring.",
            "Agent sizning aloqa ma'lumotingizni faqat o'zingiz e'longa qo'ygan ma'lumotdan oladi.",
            "Bezovta qilsa yoki shubhali xabar kelsa: YO'Q deb yozing va Telegram/OLXda hisobni shikoyat qiling.",
        ],
        "report_abuse": (
            "Agar xabarlar bezovta qilsa yoki firibgarlikka o'xshasa: avval "
            "YO'Q deb yozing (yozishmalar to'xtaydi), keyin Telegram yoki "
            "OLXda hisobni shikoyat qiling. Savdo hech qachon oldindan "
            "to'lov, karta raqami yoki kod so'ramaydi."
        ),
        "site_url": SITE_URL,
    },
    "ru": {
        "lang": "ru",
        "title": "Для продавца: вам написал Savdo AI?",
        "subtitle": (
            "Savdo: агент покупателя. Покупатель увидел ваше объявление и "
            "попросил Savdo уточнить цену и попробовать договориться."
        ),
        "what_is_savdo": [
            "Savdo AI помогает покупателям находить товары на OLX и в "
            "Telegram, проверять состояние и договариваться о цене.",
            "Агент никогда не предлагает выше максимальной цены "
            "(бюджета) покупателя. После договорённости покупатель "
            "встречается с вами сам, проверяет товар и платит вам напрямую.",
            "Вы ничего не платите Savdo, и покупатель тоже: Savdo "
            "бесплатен для покупателей и зарабатывает на партнёрах. Вы получаете согласованную "
            "цену полностью.",
        ],
        "why_agent_writes": [
            "Покупатель хочет купить товар из вашего объявления, но "
            "сначала хочет уточнить цену и состояние.",
            "Агент сначала спрашивает о состоянии (например, батарея, "
            "пробег, краска), затем предлагает цену в рамках бюджета покупателя.",
            "На вопросы о доставке, оплате или встрече агент сам не "
            "отвечает, он передаёт вопрос покупателю и приносит вам его ответ.",
        ],
        "what_you_can_do": [
            {
                "action": "Принять",
                "how": "Если цена устраивает, напишите «Договорились» или отправьте согласованную цену.",
                "example": "Договорились, 3 400 000",
            },
            {
                "action": "Предложить свою цену",
                "how": "Напишите вашу цену. Если она в бюджете покупателя, агент примет её, иначе сделает встречное предложение.",
                "example": "Последняя цена 3 800 000",
            },
            {
                "action": "Задать вопрос",
                "how": "Спросите о доставке, месте встречи или оплате, агент передаст вопрос покупателю.",
                "example": "Где встретимся?",
            },
            {
                "action": "Отказать",
                "how": "Если не хотите продавать, так и напишите. Агент поблагодарит и закроет разговор.",
                "example": "Нет, не продам",
            },
            {
                "action": "Остановить сообщения",
                "how": "Напишите одно слово: НЕТ (или STOP). Агент отправит одно короткое прощание и больше никогда не напишет.",
                "example": "НЕТ",
            },
        ],
        "opt_out": {
            "word": OPT_OUT_WORDS["ru"],
            "also_accepted": ["STOP", "не надо", "не пишите"],
            "instruction": (
                "Чтобы остановить сообщения, напишите одно слово: НЕТ. "
                "После этого Savdo вам больше не напишет."
            ),
        },
        "safety": [
            "Savdo никогда не просит предоплату.",
            "Savdo не просит номер карты, SMS-код или пароль. Кто просит, тот не Savdo, а мошенник.",
            "Savdo не держит деньги и не переводит их через себя. Покупатель платит вам сам, при встрече.",
            "Перед передачей товара встретьтесь с покупателем и проверьте товар и документы лично.",
            "Агент берёт ваши контакты только из данных, которые вы сами указали в объявлении.",
            "Если сообщения беспокоят или выглядят подозрительно: напишите НЕТ и пожалуйтесь на аккаунт в Telegram/OLX.",
        ],
        "report_abuse": (
            "Если сообщения беспокоят или похожи на мошенничество: "
            "сначала напишите НЕТ (сообщения прекратятся), затем "
            "пожалуйтесь на аккаунт в Telegram или OLX. Savdo никогда "
            "не просит предоплату, номер карты или код."
        ),
        "site_url": SITE_URL,
    },
    "en": {
        "lang": "en",
        "title": "For sellers: did Savdo AI message you?",
        "subtitle": (
            "Savdo is a buyer-side agent. A buyer saw your listing and "
            "asked Savdo to check the price and try to agree a deal."
        ),
        "what_is_savdo": [
            "Savdo AI helps buyers find items on OLX and Telegram, check "
            "their condition, and negotiate a price.",
            "The agent never offers above the buyer's maximum price "
            "(budget). Once a price is agreed, the buyer meets you in "
            "person, inspects the item, and pays you directly.",
            "You pay Savdo nothing, and neither does the buyer: Savdo is "
            "free for buyers and earns from partners. You receive the agreed price in full.",
        ],
        "why_agent_writes": [
            "The buyer wants the item in your listing but wants to "
            "confirm the price and condition first.",
            "The agent first asks about condition (for example battery, "
            "mileage, paint), then offers a price inside the buyer's budget.",
            "For questions about delivery, payment, or meeting, the "
            "agent does not guess, it passes your question to the buyer "
            "and brings back their answer.",
        ],
        "what_you_can_do": [
            {
                "action": "Accept",
                "how": "If the price works, reply “Deal” or send the agreed price.",
                "example": "Deal, 3 400 000",
            },
            {
                "action": "Counter with your price",
                "how": "Send your price. If it is inside the buyer's budget the agent accepts it; otherwise it counters.",
                "example": "My last price is 3 800 000",
            },
            {
                "action": "Ask a question",
                "how": "Ask about delivery, meeting place, or payment, the agent passes the question to the buyer.",
                "example": "Where can we meet?",
            },
            {
                "action": "Refuse",
                "how": "If you do not want to sell, say so. The agent thanks you and closes the conversation.",
                "example": "No, not selling",
            },
            {
                "action": "Stop the messages",
                "how": "Reply with one word: STOP. The agent sends one short polite closing and never writes again.",
                "example": "STOP",
            },
        ],
        "opt_out": {
            "word": OPT_OUT_WORDS["en"],
            "also_accepted": ["STOP", "stop messaging", "leave me alone"],
            "instruction": (
                "To stop the messages, reply with one word: STOP. "
                "After that, Savdo will not message you again."
            ),
        },
        "safety": [
            "Savdo never asks for prepayment.",
            "Savdo never asks for a card number, SMS code, or password. Anyone who does is not Savdo, it is a scammer.",
            "Savdo never holds money and never moves money through itself. The buyer pays you directly, at the meeting.",
            "Meet the buyer and check the item and documents in person before handing anything over.",
            "The agent only uses contact details from your own public listing.",
            "If messages bother you or look suspicious: reply STOP and report the account in Telegram/OLX.",
        ],
        "report_abuse": (
            "If the messages bother you or look like a scam: first reply "
            "STOP (messages end), then report the account in Telegram or "
            "OLX. Savdo never asks for prepayment, a card number, or a code."
        ),
        "site_url": SITE_URL,
    },
}


# ---------------------------------------------------------------------- FAQ

SELLER_FAQ = {
    "uz": [
        {
            "q": "Savdo AI nima?",
            "a": "Savdo: xaridorlarga tovar topish va narx kelishishda yordam beradigan agent. U xaridor nomidan sotuvchilarga yozadi, holatni so'raydi va xaridor byudjeti ichida narx taklif qiladi.",
        },
        {
            "q": "Nega menga odam emas, agent yozdi?",
            "a": "Xaridor e'loningizni ko'rdi va Savdodan narxni aniqlashtirishni so'radi. Agent xaridorning topshirig'i bilan yozadi; narx kelishilsa, xaridor siz bilan o'zi uchrashadi.",
        },
        {
            "q": "Bu haqiqiy xaridormi?",
            "a": "Ha, agent ortida aniq xaridor va uning byudjeti turadi. Agent byudjetdan yuqori narx taklif qila olmaydi, shuning uchun kelishuv faqat xaridor to'lay oladigan narxda bo'ladi.",
        },
        {
            "q": "Men Savdoga biror narsa to'laymanmi?",
            "a": "Yo'q. Sotuvchi hech narsa to'lamaydi, xaridor ham: Savdo xaridorlar uchun bepul va hamkorlardan daromad qiladi. Siz kelishilgan narxni to'liq olasiz.",
        },
        {
            "q": "Narxga rozi bo'lsam, nima qilaman?",
            "a": "«Kelishdik» deb yozing yoki kelishgan narxni yuboring. Agent xaridorga xabar beradi va uchrashuvni kelishasiz.",
        },
        {
            "q": "Narxim agent taklifidan yuqori bo'lsa-chi?",
            "a": "O'z narxingizni yozing. Agent xaridor byudjeti ichida qarshi taklif berishi mumkin. Narxingiz qat'iy bo'lsa, «oxirgi narx» deb yozing, agent rahmat aytib, bezovta qilmaydi.",
        },
        {
            "q": "Yozishmalarni qanday to'xtataman?",
            "a": "Bitta so'z yozing: YO'Q (STOP ham bo'ladi). Agent bitta qisqa xayrlashuv yozadi va boshqa yozmaydi. «Kerak emas» deb yozsangiz ham to'xtaydi.",
        },
        {
            "q": "Savdo oldindan to'lov so'raydimi?",
            "a": "Hech qachon. Savdo oldindan to'lov, karta raqami, SMS-kod yoki parol so'ramaydi. Bunday xabar kelsa, u Savdo emas, firibgar; hisobni shikoyat qiling.",
        },
        {
            "q": "Pulni kim va qachon beradi?",
            "a": "Xaridor o'zi, uchrashuvda, tovarni tekshirgandan keyin sizga to'g'ridan-to'g'ri beradi. Savdo pulni ushlab turmaydi.",
        },
        {
            "q": "Yetkazib berish yoki uchrashuv haqida so'rasam bo'ladimi?",
            "a": "Albatta. Bunday savollarni agent xaridorga yuboradi va uning javobini sizga yetkazadi; agent o'zi taxmin qilib javob bermaydi.",
        },
        {
            "q": "Savdo mening ma'lumotimni qayerdan oldi?",
            "a": "Faqat o'zingiz e'longa qo'ygan ma'lumotdan: e'lon matni va undagi aloqa. Savdo yopiq ma'lumotlardan foydalanmaydi.",
        },
        {
            "q": "Xabarlar bezovta qilsa yoki shubhali bo'lsa-chi?",
            "a": "YO'Q deb yozing, yozishmalar to'xtaydi. Keyin Telegram yoki OLXda hisobni shikoyat qiling.",
        },
    ],
    "ru": [
        {
            "q": "Что такое Savdo AI?",
            "a": "Savdo: агент, который помогает покупателям находить товары и договариваться о цене. Он пишет продавцам от имени покупателя, спрашивает о состоянии и предлагает цену в рамках бюджета покупателя.",
        },
        {
            "q": "Почему мне написал агент, а не человек?",
            "a": "Покупатель увидел ваше объявление и попросил Savdo уточнить цену. Агент пишет по заданию покупателя; если цена согласована, покупатель встречается с вами сам.",
        },
        {
            "q": "Это настоящий покупатель?",
            "a": "Да, за агентом стоит конкретный покупатель и его бюджет. Агент не может предложить выше бюджета, поэтому договорённость возможна только по цене, которую покупатель готов заплатить.",
        },
        {
            "q": "Я плачу Savdo что-нибудь?",
            "a": "Нет. Продавец ничего не платит, и покупатель тоже: Savdo бесплатен для покупателей и зарабатывает на партнёрах. Вы получаете согласованную цену полностью.",
        },
        {
            "q": "Что делать, если цена меня устраивает?",
            "a": "Напишите «Договорились» или отправьте согласованную цену. Агент сообщит покупателю, и вы договоритесь о встрече.",
        },
        {
            "q": "А если моя цена выше предложения агента?",
            "a": "Напишите вашу цену. Агент может сделать встречное предложение в рамках бюджета покупателя. Если цена твёрдая, напишите «последняя цена», агент поблагодарит и не будет беспокоить.",
        },
        {
            "q": "Как остановить сообщения?",
            "a": "Напишите одно слово: НЕТ (STOP тоже подойдёт). Агент отправит одно короткое прощание и больше не напишет. «Не надо» тоже останавливает сообщения.",
        },
        {
            "q": "Savdo просит предоплату?",
            "a": "Никогда. Savdo не просит предоплату, номер карты, SMS-код или пароль. Если пришло такое сообщение, это не Savdo, а мошенник; пожалуйтесь на аккаунт.",
        },
        {
            "q": "Кто и когда платит деньги?",
            "a": "Покупатель сам, при встрече, после проверки товара, платит вам напрямую. Savdo деньги не держит.",
        },
        {
            "q": "Можно спросить о доставке или встрече?",
            "a": "Конечно. Такие вопросы агент передаёт покупателю и приносит вам его ответ; сам агент не гадает и не отвечает наугад.",
        },
        {
            "q": "Откуда Savdo взял мои данные?",
            "a": "Только из данных, которые вы сами указали в объявлении: текст объявления и контакты в нём. Закрытые данные Savdo не использует.",
        },
        {
            "q": "Что делать, если сообщения беспокоят или подозрительны?",
            "a": "Напишите НЕТ, сообщения прекратятся. Затем пожалуйтесь на аккаунт в Telegram или OLX.",
        },
    ],
    "en": [
        {
            "q": "What is Savdo AI?",
            "a": "Savdo is an agent that helps buyers find items and agree a price. It writes to sellers on the buyer's behalf, asks about condition, and offers a price inside the buyer's budget.",
        },
        {
            "q": "Why did an agent write to me instead of a person?",
            "a": "A buyer saw your listing and asked Savdo to check the price. The agent writes on the buyer's task; once a price is agreed, the buyer meets you in person.",
        },
        {
            "q": "Is this a real buyer?",
            "a": "Yes, there is a specific buyer and budget behind the agent. The agent cannot offer above that budget, so a deal only happens at a price the buyer can actually pay.",
        },
        {
            "q": "Do I pay Savdo anything?",
            "a": "No. The seller pays nothing, and neither does the buyer: Savdo is free for buyers and earns from partners. You receive the agreed price in full.",
        },
        {
            "q": "What do I do if the price works for me?",
            "a": "Reply “Deal” or send the agreed price. The agent notifies the buyer and you arrange the meeting.",
        },
        {
            "q": "What if my price is higher than the agent's offer?",
            "a": "Send your price. The agent may counter inside the buyer's budget. If your price is firm, say “final price”, the agent thanks you and leaves you alone.",
        },
        {
            "q": "How do I stop the messages?",
            "a": "Reply with one word: STOP. The agent sends one short polite closing and never writes again. “Stop messaging” works too.",
        },
        {
            "q": "Does Savdo ask for prepayment?",
            "a": "Never. Savdo does not ask for prepayment, a card number, an SMS code, or a password. If you get such a message, it is not Savdo, it is a scammer; report the account.",
        },
        {
            "q": "Who pays me, and when?",
            "a": "The buyer pays you directly, at the meeting, after inspecting the item. Savdo never holds the money.",
        },
        {
            "q": "Can I ask about delivery or meeting?",
            "a": "Of course. The agent passes such questions to the buyer and brings back their answer; it never guesses on the buyer's behalf.",
        },
        {
            "q": "Where did Savdo get my details?",
            "a": "Only from what you put in your own public listing: the listing text and the contact in it. Savdo does not use private data.",
        },
        {
            "q": "What if the messages bother me or look suspicious?",
            "a": "Reply STOP and the messages end. Then report the account in Telegram or OLX.",
        },
    ],
}


# --------------------------------------------------------------- accessors

def get_seller_landing(lang: str | None = None) -> dict:
    """Seller landing dict for a language (falls back to Uzbek)."""
    return SELLER_LANDING[_lang(lang)]


def get_seller_faq(lang: str | None = None) -> list:
    """Seller FAQ list for a language (falls back to Uzbek)."""
    return SELLER_FAQ[_lang(lang)]


def get_seller_view(lang: str | None = None) -> dict:
    """Landing + FAQ combined, ready for a template to render."""
    code = _lang(lang)
    return {
        "lang": code,
        "landing": SELLER_LANDING[code],
        "faq": SELLER_FAQ[code],
        "opt_out_word": OPT_OUT_WORDS[code],
        "site_url": SITE_URL,
    }


__all__ = [
    "SUPPORTED_LANGS",
    "DEFAULT_LANG",
    "SITE_URL",
    "OPT_OUT_WORDS",
    "UNIVERSAL_OPT_OUT_WORD",
    "SELLER_LANDING",
    "SELLER_FAQ",
    "get_seller_landing",
    "get_seller_faq",
    "get_seller_view",
]
