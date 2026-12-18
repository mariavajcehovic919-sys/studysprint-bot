import os, logging, datetime, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, ContextTypes, filters

logging.basicConfig(level=logging.INFO)
TOKEN = os.environ.get("BOT_TOKEN", "")

PAIRS = ["1 пара (8:00–9:40)", "2 пара (9:50–11:30)", "3 пара (11:50–13:34)", "4 пара (13:40–15:20)"]
HOURS = [f"{h:02d}:00" for h in range(6, 24)]
WEEKDAYS = ["понедельник","вторник","среда","четверг","пятница","суббота","воскресенье"]

data = {}

# --- Веб-заглушка для Render ---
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
    server = HTTPServer(("0.0.0.0", port), Handler)
    server.serve_forever()

# --- Данные ---
def day_key(chat_id, date=None):
    date = date or datetime.date.today()
    return f"{chat_id}_{date.isoformat()}"

def blank_day(chat_id, date=None):
    date = date or datetime.date.today()
    k = day_key(chat_id, date)
    if k not in data:
        data[k] = {
            "pairs": {p: "" for p in PAIRS},
            "goals": {str(i): "" for i in range(1, 4)},
            "hours": {h: "" for h in HOURS},
            "habits": {str(i): "" for i in range(1, 6)},
            "habits_done": {str(i): False for i in range(1, 6)},
            "pairs_done": {p: False for p in PAIRS},
            "goals_done": {str(i): False for i in range(1, 4)},
            "hours_done": {h: False for h in HOURS},
            "score": "",
            "mood": "",
            "date": date.isoformat(),
        }
    return data[k]

def render_day(chat_id, date=None):
    d = blank_day(chat_id, date)
    date_obj = datetime.date.fromisoformat(d["date"])
    wd = WEEKDAYS[date_obj.weekday()]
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
    text += f"\n📊 Оценка дня: {d['score'] or '—'}/10   🙂 Настроение: {d['mood'] or '—'}"
    return text

def main_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("✏️ Пары", callback_data="edit_pairs"),
         InlineKeyboardButton("✏️ Главные дела", callback_data="edit_goals")],
        [InlineKeyboardButton("⏰ Часы", callback_data="edit_hours"),
         InlineKeyboardButton("🔁 Привычки", callback_data="edit_habits")],
        [InlineKeyboardButton("📊 Оценка/настроение", callback_data="edit_mood"),
         InlineKeyboardButton("✅ Отметить", callback_data="mark_menu")],
    ])

def mark_kb():
    kb = []
    # пары
    row = []
    for i, p in enumerate(PAIRS):
        row.append(InlineKeyboardButton(f"П{i+1}", callback_data=f"tog_pair_{i}"))
    kb.append(row)
    # дела
    kb.append([InlineKeyboardButton(f"Д{i}", callback_data=f"tog_goal_{i}") for i in range(1,4)])
    # привычки
    kb.append([InlineKeyboardButton(f"Пр{i}", callback_data=f"tog_hab_{i}") for i in range(1,6)])
    kb.append([InlineKeyboardButton("⬅️ Назад", callback_data="back")])
    return InlineKeyboardMarkup(kb)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    blank_day(chat_id)
    await update.message.reply_text("Привет! Я твой планёр 📅\nВот план на сегодня:")
    await update.message.reply_text(render_day(chat_id), reply_markup=main_kb())

async def today(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    await update.message.reply_text(render_day(chat_id), reply_markup=main_kb())

async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    chat_id = q.message.chat_id
    d = blank_day(chat_id)
    if q.data == "mark_menu":
        await q.message.reply_text("Отметьте выполненное:", reply_markup=mark_kb())
    elif q.data.startswith("tog_pair_"):
        i = int(q.data.split("_")[-1])
        d["pairs_done"][PAIRS[i]] = not d["pairs_done"][PAIRS[i]]
        await q.message.reply_text(render_day(chat_id), reply_markup=main_kb())
    elif q.data.startswith("tog_goal_"):
        i = q.data.split("_")[-1]
        d["goals_done"][i] = not d["goals_done"][i]
        await q.message.reply_text(render_day(chat_id), reply_markup=main_kb())
    elif q.data.startswith("tog_hab_"):
        i = q.data.split("_")[-1]
        d["habits_done"][i] = not d["habits_done"][i]
        await q.message.reply_text(render_day(chat_id), reply_markup=main_kb())
    elif q.data == "back":
        await q.message.reply_text(render_day(chat_id), reply_markup=main_kb())
    elif q.data == "edit_pairs":
        context.user_data["edit"] = "pairs"
        await q.message.reply_text("Напишите в формате:\n1 пара: Биология — доклад\n2 пара: ...\n(или /cancel)")
    elif q.data == "edit_goals":
        context.user_data["edit"] = "goals"
        await q.message.reply_text("Напишите 3 главных дела, каждое с новой строки:")
    elif q.data == "edit_hours":
        context.user_data["edit"] = "hours"
        await q.message.reply_text("Напишите часы и задачи, например:\n7:00 подъём\n8:00 —\n(каждая строка)")
    elif q.data == "edit_habits":
        context.user_data["edit"] = "habits"
        await q.message.reply_text("Напишите 5 привычек, каждую с новой строки:")
    elif q.data == "edit_mood":
        context.user_data["edit"] = "mood"
        await q.message.reply_text("Напишите оценку (1–10) и настроение, например: 8 отличное")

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
    context.user_data.pop("edit", None)
    await update.message.reply_text("Сохранено! Обновлённый план:")
    await update.message.reply_text(render_day(chat_id), reply_markup=main_kb())

async def scheduled(context: ContextTypes.DEFAULT_TYPE):
    chat_id = context.job.chat_id
    now = datetime.datetime.now()
    # утро 6:00 — план на сегодня
    if now.hour == 6 and now.minute < 5:
        await context.bot.send_message(chat_id, "☀️ Доброе утро! План на сегодня:")
        await context.bot.send_message(chat_id, render_day(chat_id), reply_markup=main_kb())
    # вечер 22:00 — шаблон на завтра
    if now.hour == 22 and now.minute < 5:
        tomorrow = datetime.date.today() + datetime.timedelta(days=1)
        blank_day(chat_id, tomorrow)
        await context.bot.send_message(chat_id, f"🌙 Шаблон на завтра ({tomorrow.strftime('%d.%m')}):")
        await context.bot.send_message(chat_id, render_day(chat_id, tomorrow), reply_markup=main_kb())

def main():
    threading.Thread(target=run_web, daemon=True).start()
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("today", today))
    app.add_handler(CallbackQueryHandler(button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler))
    # расписание: проверка каждые 5 минут
    app.job_queue.run_repeating(scheduled, interval=300, first=10)
    app.run_polling()

if __name__ == "__main__":
    main()
