import os
import re
import io
import json
import zipfile
import sqlite3
import logging
import tempfile
import subprocess
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()  # Load .env for local/VPS runs; systemd/Docker may also inject env vars.
from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup, LabeledPrice
)
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, MessageHandler,
    PreCheckoutQueryHandler, ContextTypes, filters
)

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_IDS = {
    int(x.strip()) for x in os.getenv("ADMIN_IDS", "").split(",")
    if x.strip().isdigit()
}
DB_PATH = Path(os.getenv("DB_PATH", "data/bot.sqlite3"))
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
DEFAULT_UPDATE_PRICE = 1
CURRENCY = "XTR"  # Telegram Stars

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO
)
log = logging.getLogger("zayvor")

TOOLS = [
    ("lua_check", "🧩 فحص ملف Lua"),
    ("pak_rebuild", "📦 إعادة بناء PAK"),
    ("path_check", "📍 فحص المسار"),
    ("pak_extract", "📂 فحص/استخراج أرشيف"),
    ("pak_search", "🔎 البحث داخل الأرشيف"),
    ("pak_info", "🧭 فحص محتويات PAK"),
    ("lua_encrypt", "🔐 تشفير Lua"),
    ("lua_decrypt", "🔓 فك تشفير Lua"),
]

def db():
    con = sqlite3.connect(DB_PATH)
    con.execute("""CREATE TABLE IF NOT EXISTS settings
                   (key TEXT PRIMARY KEY, value TEXT NOT NULL)""")
    con.execute("""CREATE TABLE IF NOT EXISTS users
                   (user_id INTEGER PRIMARY KEY, username TEXT, first_seen TEXT DEFAULT CURRENT_TIMESTAMP)""")
    con.execute("""CREATE TABLE IF NOT EXISTS payments
                   (charge_id TEXT PRIMARY KEY, user_id INTEGER, amount INTEGER,
                    currency TEXT, purpose TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
    con.commit()
    return con

def get_price():
    with db() as con:
        row = con.execute("SELECT value FROM settings WHERE key='update_price'").fetchone()
        return int(row[0]) if row else DEFAULT_UPDATE_PRICE

def set_price(value):
    with db() as con:
        con.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('update_price',?)", (str(value),))

def register_user(user):
    with db() as con:
        con.execute("INSERT OR IGNORE INTO users(user_id,username) VALUES(?,?)",
                    (user.id, user.username or ""))

def is_admin(user_id):
    return user_id in ADMIN_IDS

def main_keyboard():
    rows = [
        [InlineKeyboardButton(TOOLS[0][1], callback_data="tool:lua_check"),
         InlineKeyboardButton(TOOLS[1][1], callback_data="tool:pak_rebuild")],
        [InlineKeyboardButton(TOOLS[2][1], callback_data="tool:path_check"),
         InlineKeyboardButton(TOOLS[3][1], callback_data="tool:pak_extract")],
        [InlineKeyboardButton(TOOLS[4][1], callback_data="tool:pak_search"),
         InlineKeyboardButton(TOOLS[5][1], callback_data="tool:pak_info")],
        [InlineKeyboardButton(TOOLS[6][1], callback_data="tool:lua_encrypt"),
         InlineKeyboardButton(TOOLS[7][1], callback_data="tool:lua_decrypt")],
        [InlineKeyboardButton("♻️ تحديث السورس • 1⭐", callback_data="buy:update")],
        [InlineKeyboardButton("💰 الرصيد / المساعدة", callback_data="account"),
         InlineKeyboardButton("👑 لوحة الإدارة", callback_data="admin")]
    ]
    return InlineKeyboardMarkup(rows)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    register_user(update.effective_user)
    msg = (
        "╔════════════════════╗\n"
        "       👑 ZAYVOR TOOL BOT\n"
        "╚════════════════════╝\n\n"
        "🟢 النظام جاهز للاستخدام\n"
        "🧰 أدوات فحص وإدارة ملفات Lua والأرشيفات\n"
        "⭐ الدفع عبر Telegram Stars\n\n"
        "اختر الأداة من القائمة:"
    )
    await update.message.reply_text(msg, reply_markup=main_keyboard())

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "أرسل /start لعرض الأدوات.\n"
        "لتحديث السورس: اضغط زر تحديث السورس، أكمل دفع النجمة، ثم أرسل ملف Lua أو ZIP.\n"
        "أوامر الإدارة: /admin و /setprice رقم (للمشرف فقط)."
    )

async def buy_update(query, context):
    price = get_price()
    await context.bot.send_invoice(
        chat_id=query.message.chat_id,
        title="♻️ تحديث السورس",
        description="فحص ملف Lua أو ZIP والتحقق من سلامته قبل إرجاع تقرير المعالجة.",
        payload=f"zayvor:update:{query.from_user.id}",
        provider_token="",
        currency=CURRENCY,
        prices=[LabeledPrice("تحديث السورس", price)],
    )

async def on_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    data = q.data or ""
    if data == "buy:update":
        await buy_update(q, context)
        return
    if data == "account":
        await q.message.reply_text(
            f"⭐ سعر تحديث السورس الحالي: {get_price()} نجمة.\n"
            "يتم الدفع لكل عملية عبر Telegram Stars."
        )
        return
    if data == "admin":
        if not is_admin(q.from_user.id):
            await q.message.reply_text("⛔ هذه القائمة للمشرف فقط.")
            return
        await q.message.reply_text(
            "👑 لوحة الإدارة\n"
            f"سعر تحديث السورس: {get_price()}⭐\n"
            "الأوامر:\n/setprice 1\n/stats\n/users"
        )
        return
    if data.startswith("tool:"):
        key = data.split(":", 1)[1]
        if key == "lua_check":
            context.user_data["mode"] = "lua_check"
            await q.message.reply_text("أرسل ملف .lua لفحص صياغته. إذا كانت أداة luac مثبتة فسيتم استخدامها.")
        elif key in ("pak_info", "pak_search", "pak_extract"):
            context.user_data["mode"] = key
            await q.message.reply_text(
                "أرسل أرشيفاً بصيغة ZIP لفحص سلامته ومحتوياته. "
                "ملفات PAK الخاصة بالألعاب قد تحتاج إلى أدوات رسمية ومرخصة؛ "
                "هذه النسخة لا تفك حماية PAK ولا تعدّل ملفات الألعاب."
            )
        elif key == "path_check":
            await q.message.reply_text("أرسل مساراً نصياً لفحص شكله فقط، دون الوصول إلى ملفات جهازك.")
            context.user_data["mode"] = "path_check"
        else:
            await q.message.reply_text(
                "هذه الوظيفة ظاهرة في القائمة، لكنها غير مفعّلة في النسخة الأساسية. "
                "لن ننفّذ حقناً داخل الألعاب أو تجاوزاً للحماية أو تشفيراً هدفه إخفاء سلوك ضار."
            )

async def precheckout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.pre_checkout_query
    expected = f"zayvor:update:{q.from_user.id}"
    if q.invoice_payload != expected or q.currency != CURRENCY or q.total_amount != get_price():
        await q.answer(ok=False, error_message="تعذر التحقق من الفاتورة. أعد المحاولة من البوت.")
        return
    await q.answer(ok=True)

async def successful_payment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    payment = update.message.successful_payment
    payload = payment.invoice_payload
    if not payload.startswith(f"zayvor:update:{update.effective_user.id}"):
        await update.message.reply_text("تم استلام الدفع، لكن تعذر مطابقة الطلب. تواصل مع المشرف.")
        return
    with db() as con:
        con.execute(
            "INSERT OR IGNORE INTO payments(charge_id,user_id,amount,currency,purpose) VALUES(?,?,?,?,?)",
            (payment.telegram_payment_charge_id, update.effective_user.id,
             payment.total_amount, payment.currency, "update")
        )
    context.user_data["awaiting_update_file"] = True
    await update.message.reply_text(
        "✅ تم تأكيد الدفع.\nأرسل الآن ملف .lua أو .zip حتى أفحصه."
    )

def lua_syntax_check(path: Path):
    # Use the Lua compiler if installed; do not execute the uploaded script.
    import shutil
    luac = shutil.which("luac") or shutil.which("luac5.4") or shutil.which("luac5.3")
    if luac:
        result = subprocess.run([luac, "-p", str(path)], capture_output=True, text=True, timeout=15)
        return result.returncode == 0, (result.stderr or result.stdout or "Lua syntax OK").strip()
    text = path.read_text(encoding="utf-8", errors="replace")
    if not text.strip():
        return False, "الملف فارغ."
    if "\x00" in text:
        return False, "الملف يحتوي على بيانات ثنائية وليس نص Lua واضحاً."
    return True, "تم استلام النص. لم يتم العثور على luac؛ لذلك لم يُجرَ تحليل نحوي كامل."

def inspect_zip(path: Path):
    try:
        with zipfile.ZipFile(path, "r") as zf:
            bad = zf.testzip()
            if bad:
                return False, f"الأرشيف تالف عند الملف: {bad}"
            names = zf.namelist()
            if len(names) > 5000:
                return False, "الأرشيف يحتوي عدداً كبيراً جداً من الملفات."
            total = sum(x.file_size for x in zf.infolist())
            if total > 100 * 1024 * 1024:
                return False, "الحجم بعد فك الضغط يتجاوز الحد الآمن 100MB."
            unsafe = [n for n in names if n.startswith(("/", "\\")) or ".." in Path(n).parts]
            if unsafe:
                return False, "الأرشيف يحتوي مسارات غير آمنة؛ تم إيقاف المعالجة."
            preview = "\n".join(names[:80]) or "(فارغ)"
            return True, f"عدد الملفات: {len(names)}\nالحجم بعد فك الضغط: {total} بايت\n\n{preview}"
    except zipfile.BadZipFile:
        return False, "الملف ليس ZIP صالحاً أو أنه ملف HTML أعيد تسميته إلى ZIP."

async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE):
    doc = update.message.document
    name = doc.file_name or "upload"
    suffix = Path(name).suffix.lower()
    mode = context.user_data.get("mode")
    paid = context.user_data.get("awaiting_update_file", False)
    if not (paid or mode):
        await update.message.reply_text("اختر أداة من القائمة أولاً عبر /start.")
        return
    if paid and suffix not in (".lua", ".zip"):
        await update.message.reply_text("بعد الدفع أرسل ملف .lua أو .zip فقط.")
        return
    if mode == "lua_check" and suffix != ".lua":
        await update.message.reply_text("هذه الأداة تقبل ملف .lua فقط.")
        return
    if mode in ("pak_info", "pak_search", "pak_extract") and suffix != ".zip":
        await update.message.reply_text("في النسخة الأساسية أرسل ZIP صالحاً للفحص.")
        return

    if doc.file_size and doc.file_size > 20 * 1024 * 1024:
        await update.message.reply_text("الحد الأقصى للملف في هذه النسخة 20MB.")
        return

    await update.message.reply_text("⏳ جارٍ فحص الملف...")
    tg_file = await context.bot.get_file(doc.file_id)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / Path(name).name
        await tg_file.download_to_drive(custom_path=str(path))
        if suffix == ".lua":
            ok, report = lua_syntax_check(path)
            result = ("✅ فحص Lua\n" if ok else "❌ فشل الفحص\n") + report
        elif suffix == ".zip":
            ok, report = inspect_zip(path)
            result = ("✅ فحص ZIP\n" if ok else "❌ فشل الفحص\n") + report
        else:
            ok, result = False, "صيغة الملف غير مدعومة."
        await update.message.reply_text(result[:3900])
    if paid:
        context.user_data["awaiting_update_file"] = False
        context.user_data["mode"] = None
        await update.message.reply_text("انتهت عملية الفحص. لم يتم تعديل ملفات الألعاب أو استبدال كلاساتها.")

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.user_data.get("mode") == "path_check":
        value = update.message.text or ""
        safe = bool(value.strip()) and len(value) <= 500 and "\x00" not in value
        await update.message.reply_text(
            "✅ المسار نصياً مقبول." if safe else "❌ المسار فارغ أو غير صالح."
        )
        context.user_data["mode"] = None
    else:
        await update.message.reply_text("استخدم /start لعرض القائمة الرئيسية.")

async def admin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ للمشرف فقط.")
        return
    await update.message.reply_text(
        f"👑 ZAYVOR ADMIN\nالسعر الحالي: {get_price()}⭐\n"
        "تغيير السعر: /setprice 2\nالإحصائيات: /stats\nالمستخدمون: /users"
    )

async def setprice_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ للمشرف فقط.")
        return
    try:
        value = int(context.args[0])
        if not 1 <= value <= 10000:
            raise ValueError
        set_price(value)
        await update.message.reply_text(f"✅ تم تغيير سعر تحديث السورس إلى {value}⭐.")
    except (IndexError, ValueError):
        await update.message.reply_text("استخدم: /setprice 1")

async def stats_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ للمشرف فقط.")
        return
    with db() as con:
        users = con.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        payments = con.execute("SELECT COUNT(*) FROM payments").fetchone()[0]
        stars = con.execute("SELECT COALESCE(SUM(amount),0) FROM payments").fetchone()[0]
    await update.message.reply_text(f"📊 الإحصائيات\nالمستخدمون: {users}\nالمدفوعات: {payments}\nالنجوم المسجلة: {stars}")

async def users_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ للمشرف فقط.")
        return
    with db() as con:
        count = con.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    await update.message.reply_text(f"👥 عدد المستخدمين المسجلين: {count}")

def main():
    if not BOT_TOKEN:
        raise SystemExit("ضع BOT_TOKEN داخل ملف .env ثم شغّل البوت.")
    db().close()
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("admin", admin_cmd))
    app.add_handler(CommandHandler("setprice", setprice_cmd))
    app.add_handler(CommandHandler("stats", stats_cmd))
    app.add_handler(CommandHandler("users", users_cmd))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(PreCheckoutQueryHandler(precheckout))
    app.add_handler(MessageHandler(filters.SUCCESSFUL_PAYMENT, successful_payment))
    app.add_handler(MessageHandler(filters.Document.ALL, handle_document))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    log.info("ZAYVOR TOOL BOT is running")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
