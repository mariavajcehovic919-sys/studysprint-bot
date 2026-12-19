import os, logging, datetime, threading, time
from http.server import BaseHTTPRequestHandler, HTTPServer
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, ContextTypes, filters

logging.basicConfig(level=logging.INFO)
TOKEN = os.environ.get("BOT_TOKEN", "")

PAIRS = ["1 пара (8:00–9:40)", "2 пара (9:50–11:30)", "3 пара (11:50–13:34)", "4 пара (13:40–15:20)"]
HOURS = [f"{h:02d}:00" for h in range(6, 24)]
WEEKDAYS = ["понедельник","вторник","среда","четверг","пятница","суббота","воскресенье"]

data = {}
sent_flags = {}  # (chat_id, date, type) -> True

# --- Веб-заглушка ---
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(b"OK")
    def do_HEAD(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
    def log_message(self, *args):
        pass

def run_web():
    port = int(os.environ.get("PORT", 10000))
    HTTPServer(("0.0.0.0", port), Handler).serve_forever()

# --- Пользователь и день ---
def user(chat_id):
    if chat_id not in data:
        data[chat_id] = {"mode": None, "days": {}}
    return data[chat_id]

def blank_day(chat_id, date=None):
    date = date or datetime.date.today()
    u = user(chat_id)
    key = date.isoformat()
    if key not in u["days"]:
        mode = u["mode"] or "study"
        d = {"mode": mode, "date": key, "score": "", "mood": ""}
        if mode == "study":
            d.update({
                "pairs": {p: "" for p in PAIRS},
                "pairs_done": {p: False for p in PAIRS},
                "goals": {str(i): "" for i in range(1, 4)},
                "goals_done": {str(i): False for i in range(1, 4)},
                "hours": {h: "" for h in HOURS},
                "hours_done": {h: False for h in HOURS},
                "habits": {str(i): "" for i in range(1, 6)},
                "habits_done": {str(i): False for i in range(1, 6)},
            })
        elif mode == "work":
            d.update({
                "deals": {str(i): "" for i in range(1, 6)},
                "deals_done": {str(i): False for i in range(1, 6)},
                "hours": {h: "" for h in HOURS},
                "hours_done": {h: False for h in HOURS},
                "habits": {str(i): "" for i in range(1, 6)},
                "habits_done": {str(i): False for i in range(1, 6)},
            })
        elif mode == "todo":
            d.update({
                "title": "",
                "items": {str(i): "" for i in range(1, 11)},
                "items_done": {str(i): False for i in range(1, 11)},
            })
        u["days"][key] = d
    return u["days"][key]

# --- Отображение ---
def render_day(chat_id, date=None):
    d = blank_day(chat_id, date)
    date_obj = datetime.date.fromisoformat(d["date"])
    wd = WEEKDAYS[date_obj.weekday()]
    mode = d["mode"]
    if mode == "study":
        parity = "Числитель" if date_obj.isocalendar()[1] % 2 == 0 else "Знаменатель"
        text = f"📅 {date_obj.strftime('%d.%m.%Y')}, {wd} — {parity}\n\n🎓 УЧЁБА\n"
        for p in PAIRS:
            mark = "☑" if d["pairs_done"].get(p) else "☐"
            val = d["pairs"].get(p) or "нет задач"
            text += f"{mark} {p}: {val}\n"
        text += "\n⭐ ГЛАВНЫЕ ДЕЛА (3)\n"
        for i in ["1","2","3"]:
            mark = "☑" if d["goals_done"].get(i) else "☐"
            val = d["goals"].get(i) or "—"
            text += f"{mark} {i}. {val}\n"
        text += "\n👤 ЛИЧНОЕ (6:00–23:00)\n"
        for h in HOURS:
            mark = "☑" if d["hours_done"].get(h) else "☐"
            val = d["hours"].get(h) or "нет задач"
            text += f"{mark} {h} — {val}\n"
        text += "\n🔁 ПРИВЫЧКИ\n"
        for i in ["1","2","3","4","5"]:
            mark = "☑" if d["habits_done"].get(i) else "☐"
            hab = d["habits"].get(i) or ("Привычка " + i)
            text += f"{mark} {hab}\n"
    elif mode == "work":
        text = f"📅 {date_obj.strftime('%d.%m.%Y')}, {wd} — 💼 РАБОЧИЙ\n\n⭐ ДЕЛА НА ДЕНЬ (5)\n"
        for i in ["1","2","3","4","5"]:
            mark = "☑" if d["deals_done"].get(i) else "☐"
            val = d["deals"].get(i) or "—"
            text += f"{mark} {i}. {val}\n"
        text += "\n👤 ЛИЧНОЕ (6:00–23:00)\n"
        for h in HOURS:
            mark = "☑" if d["hours_done"].get(h) else "☐"
            val = d["hours"].get(h) or "нет задач"
            text += f"{mark} {h} — {val}\n"
        text += "\n🔁 ПРИВЫЧКИ\n"
        for i in ["1","2","3","4","5"]:
            mark = "☑" if d["habits_done"].get(i) else "☐"
            hab = d["habits"].get(i) or ("Привычка " + i)
            text += f"{mark} {hab}\n"
    else:
        text = f"📅 {date_obj.strftime('%d.%m.%Y')}, {wd} — ✅ СПИСОК ДЕЛ\n"
        text += f"\n📌 {d.get('title') or 'Название списка'}\n\n"
        for i in [str(k) for k in range(1, 11)]:
            mark = "☑" if d["items_done"].get(i) else "☐"
            val = d["items"].get(i) or "—"
            text += f"{mark} {i}. {val}\n"
    text += f"\n📊 Оценка дня: {d.get('score') or '—'}/10   🙂 Настроение: {d.get('mood') or '—'}"
    return text

def main_kb(chat_id):
    mode = (user(chat_id).get("mode") or "study")
    if mode == "study":
        kb = [
            [InlineKeyboardButton("✏️ Пары", callback_data="edit_pairs"),
             InlineKeyboardButton("✏️ Главные дела", callback_data="edit_goals")],
            [InlineKeyboardButton("⏰ Часы", callback_data="edit_hours"),
             InlineKeyboardButton("🔁 Привычки", callback_data="edit_habits")],
            [InlineKeyboardButton("📊 Оценка/настроение", callback_data="edit_mood"),
             InlineKeyboardButton("✅ Отметить", callback_data="mark_menu")],
            [InlineKeyboardButton("🔄 Сменить режим", callback_data="choose_mode")],
        ]
    elif mode == "work":
        kb = [
            [InlineKeyboardButton("✏️ Дела (5)", callback_data="edit_deals"),
             InlineKeyboardButton("⏰ Часы", callback_data="edit_hours")],
            [InlineKeyboardButton("🔁 Привычки", callback_data="edit_habits"),
             InlineKeyboardButton("📊 Оценка/настроение", callback_data="edit_mood")],
            [InlineKeyboardButton("✅ Отметить", callback_data="mark_menu"),
             InlineKeyboardButton("🔄 Сменить режим", callback_data="choose_mode")],
        ]
    else:
        kb = [
            [InlineKeyboardButton("📌 Название списка", callback_data="edit_title"),
             InlineKeyboardButton("✏️ 10 пунктов", callback_data="edit_items")],
            [InlineKeyboardButton("📊 Оценка/настроение", callback_data="edit_mood"),
             InlineKeyboardButton("✅ Отметить", callback_data="mark_menu")],
            [InlineKeyboardButton("🔄 Сменить режим", callback_data="choose_mode")],
        ]
    return InlineKeyboardMarkup(kb)

def mode_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🎓 Учебный", callback_data="mode_study"),
         InlineKeyboardButton("💼 Рабочий", callback_data="mode_work")],
        [InlineKeyboardButton("✅ Список дел", callback_data="mode_todo")],
    ])

def mark_kb(chat_id):
    d = blank_day(chat_id)
    mode = d["mode"]
    kb = []
    if mode == "study":
        kb.append([InlineKeyboardButton(f"П{i+1}", callback_data=f"tog_pair_{i}") for i in range(4)])
        kb.append([InlineKeyboardButton(f"Д{i}", callback_data=f"tog_goal_{i}") for i in range(1,4)])
        kb.append([InlineKeyboardButton(f"Пр{i}", callback_data=f"tog_hab_{i}") for i in range(1,6)])
    elif mode == "work":
        kb.append([InlineKeyboardButton(f"Д{i}", callback_data=f"tog_deal_{i}") for i in range(1,6)])
        kb.append([InlineKeyboardButton(f"Пр{i}", callback_data=f"tog_hab_{i}") for i in range(1,6)])
    else:
        kb.append([InlineKeyboardButton(f"{i}", callback_data=f"tog_item_{i}") for i in range(1,6)])
        kb.append([InlineKeyboardButton(f"{i}", callback_data=f"tog_item_{i}") for i in range(6,11)])
    kb.append([InlineKeyboardButton("⬅️ Назад", callback_data="back")])
    return InlineKeyboardMarkup(kb)

# --- Хэндлеры ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user(chat_id)
    await update.message.reply_text(
        "Привет! Я твой планёр 📅\nВыберите, какой планёр вам нужен:",
        reply_markup=mode_kb()
    )

async def today(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if user(chat_id).get("mode") is None:
        await update.message.reply_text("Сначала выберите режим:", reply_markup=mode_kb())
        return
    await update.message.reply_text(render_day(chat_id), reply_markup=main_kb(chat_id))

async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    chat_id = q.message.chat_id
    d = blank_day(chat_id)
    if q.data.startswith("mode_"):
        mode = q.data.split("_")[1]
        user(chat_id)["mode"] = mode
        user(chat_id)["days"].pop(d["date"], None)
        d = blank_day(chat_id)
        await q.message.reply_text("Режим выбран! Вот ваш план на сегодня:")
        await q.message.reply_text(render_day(chat_id), reply_markup=main_kb(chat_id))
    elif q.data == "choose_mode":
        await q.message.reply_text("Выберите режим:", reply_markup=mode_kb())
    elif q.data == "mark_menu":
        await q.message.reply_text("Отметьте выполненное:", reply_markup=mark_kb(chat_id))
    elif q.data == "back":
        await q.message.reply_text(render_day(chat_id), reply_markup=main_kb(chat_id))
    elif q.data.startswith("tog_pair_"):
        i = int(q.data.split("_")[-1])
        d["pairs_done"][PAIRS[i]] = not d["pairs_done"][PAIRS[i]]
        await q.message.reply_text(render_day(chat_id), reply_markup=main_kb(chat_id))
    elif q.data.startswith("tog_goal_"):
        i = q.data.split("_")[-1]
        d["goals_done"][i] = not d["goals_done"][i]
        await q.message.reply_text(render_day(chat_id), reply_markup=main_kb(chat_id))
    elif q.data.startswith("tog_deal_"):
        i = q.data.split("_")[-1]
        d["deals_done"][i] = not d["deals_done"][i]
        await q.message.reply_text(render_day(chat_id), reply_markup=main_kb(chat_id))
    elif q.data.startswith("tog_hab_"):
        i = q.data.split("_")[-1]
        d["habits_done"][i] = not d["habits_done"][i]
        await q.message.reply_text(render_day(chat_id), reply_markup=main_kb(chat_id))
    elif q.data.startswith("tog_item_"):
        i = q.data.split("_")[-1]
        d["items_done"][i] = not d["items_done"][i]
        await q.message.reply_text(render_day(chat_id), reply_markup=main_kb(chat_id))
    elif q.data == "edit_pairs":
        context.user_data["edit"] = "pairs"
        await q.message.reply_text("Напишите в формате:\n1 пара: Биология — доклад\n2 пара: ...\n(или /cancel)")
    elif q.data == "edit_goals":
        context.user_data["edit"] = "goals"
        await q.message.reply_text("Напишите 3 главных дела, каждое с новой строки:")
    elif q.data == "edit_deals":
        context.user_data["edit"] = "deals"
        await q.message.reply_text("Напишите 5 дел, каждое с новой строки:")
    elif q.data == "edit_hours":
        context.user_data["edit"] = "hours"
        await q.message.reply_text("Напишите часы и задачи, например:\n7:00 подъём\n8:00 —\n(каждая строка)")
    elif q.data == "edit_habits":
        context.user_data["edit"] = "habits"
        await q.message.reply_text("Напишите 5 привычек, каждую с новой строки:")
    elif q.data == "edit_mood":
        context.user_data["edit"] = "mood"
        await q.message.reply_text("Напишите оценку (1–10) и настроение, например: 8 отличное")
    elif q.data == "edit_title":
        context.user_data["edit"] = "title"
        await q.message.reply_text("Напишите название списка:")
    elif q.data == "edit_items":
        context.user_data["edit"] = "items"
        await q.message.reply_text("Напишите 10 пунктов, каждый с новой строки:")

async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    txt = update.message.text
    if txt == "/cancel":
        context.user_data.pop("edit", None)
        await update.message.reply_text("Отменено.")
        return
    edit = context.user_data.get("edit")
    if not edit:
        await update.message.reply_text("Используйте /today или кнопки.")
        return
    d = blank_day(chat_id)
    lines = [l.strip() for l in txt.split("\n") if l.strip()]
    if edit == "pairs":
        for l in lines:
            if ":" in l:
                idx_part, val = l.split(":", 1)
                idx = idx_part.strip()[0]
                if idx in "1234":
                    d["pairs"][PAIRS[int(idx)-1]] = val.strip()
    elif edit == "goals":
        for i, l in enumerate(lines[:3], 1):
            d["goals"][str(i)] = l
    elif edit == "deals":
        for i, l in enumerate(lines[:5], 1):
            d["deals"][str(i)] = l
    elif edit == "hours":
        for l in lines:
            if ":" in l:
                h, val = l.split(":", 1)
                key = h.strip().zfill(2) + ":00"
                if key in d["hours"]:
                    d["hours"][key] = val.strip()
    elif edit == "habits":
        for i, l in enumerate(lines[:5], 1):
            d["habits"][str(i)] = l
            d["habits_done"][str(i)] = True
    elif edit == "mood":
        parts = txt.split()
        if parts:
            d["score"] = parts[0]
            d["mood"] = " ".join(parts[1:])
    elif edit == "title":
        d["title"] = txt.strip()
    elif edit == "items":
        for i, l in enumerate(lines[:10], 1):
            d["items"][str(i)] = l
    context.user_data.pop("edit", None)
    await update.message.reply_text("Сохранено! Обновлённый план:")
    await update.message.reply_text(render_day(chat_id), reply_markup=main_kb(chat_id))

# --- Расписание (без job_queue, отдельный поток) ---
def schedule_loop(app):
    while True:
        try:
            now = datetime.datetime.now()
            h, m = now.hour, now.minute
            # 6:00 — утренний план
            if h == 6 and m < 5:
                for chat_id, u in list(data.items()):
                    if u.get("mode") is None:
                        continue
                    flag = (chat_id, now.date().isoformat(), "morning")
                    if not sent_flags.get(flag):
                        sent_flags[flag] = True
                        app.loop.create_task(
                            app.bot.send_message(chat_id, "☀️ Доброе утро! План на сегодня:")
                        )
                        app.loop.create_task(
                            app.bot.send_message(chat_id, render_day(chat_id), reply_markup=main_kb(chat_id))
                        )
            # 22:00 — шаблон на завтра
            if h == 22 and m < 5:
                tomorrow = now.date() + datetime.timedelta(days=1)
                for chat_id, u in list(data.items()):
                    if u.get("mode") is None:
                        continue
                    flag = (chat_id, now.date().isoformat(), "evening")
                    if not sent_flags.get(flag):
                        sent_flags[flag] = True
                        blank_day(chat_id, tomorrow)
                        app.loop.create_task(
                            app.bot.send_message(
                                chat_id,
                                f"🌙 Шаблон на завтра ({tomorrow.strftime('%d.%m')}):"
                            )
                        )
                        app.loop.create_task(
                            app.bot.send_message(
                                chat_id,
                                render_day(chat_id, tomorrow),
                                reply_markup=main_kb(chat_id)
                            )
                        )
        except Exception as e:
            logging.error(f"schedule error: {e}")
        time.sleep(60)

def main():
    threading.Thread(target=run_web, daemon=True).start()
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("today", today))
    app.add_handler(CallbackQueryHandler(button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))
    threading.Thread(target=schedule_loop, args=(app,), daemon=True).start()
    app.run_polling()

if __name__ == "__main__":
    main()
