# نشر ZAYVOR TOOL BOT على VPS

## المتطلبات
- خادم Ubuntu 22.04/24.04 أو Debian حديث.
- صلاحية sudo/root.
- توكن البوت من @BotFather ورقم Telegram user ID للمشرف.
- اتصال إنترنت مستمر.

## الطريقة الأولى: systemd (موصى بها لخادم Linux بسيط)

1. ارفع ملف ZIP إلى الخادم وفكّه:

```bash
mkdir -p ~/deploy-zayvor
cd ~/deploy-zayvor
unzip ZAYVOR_TOOL_BOT_VPS.zip
cd ZAYVOR_TOOL_BOT
```

2. شغّل المثبّت:

```bash
sudo bash VPS_INSTALL_AR.sh
```

3. افتح إعدادات البيئة:

```bash
sudo nano /opt/ZAYVOR_TOOL_BOT/.env
```

واكتب القيم الحقيقية:

```env
BOT_TOKEN=ضع_توكن_BotFather
ADMIN_IDS=رقم_حسابك_الرقمي
```

احفظ الملف، ثم:

```bash
sudo chmod 600 /opt/ZAYVOR_TOOL_BOT/.env
sudo chown zayvor:zayvor /opt/ZAYVOR_TOOL_BOT/.env
sudo systemctl enable --now zayvor-bot
sudo systemctl status zayvor-bot
```

لمشاهدة السجل المباشر:

```bash
sudo journalctl -u zayvor-bot -f
```

إيقاف/تشغيل/إعادة تشغيل:

```bash
sudo systemctl stop zayvor-bot
sudo systemctl start zayvor-bot
sudo systemctl restart zayvor-bot
```

## الطريقة الثانية: Docker Compose

ثبّت Docker وملحق Compose من مستودع نظامك، ثم داخل مجلد المشروع:

```bash
cp .env.example .env
nano .env
docker compose up -d --build
docker compose logs -f
```

قاعدة البيانات محفوظة في `./data` حتى لا تضيع عند إعادة إنشاء الحاوية. لا تشغّل نسخة systemd ونسخة Docker في الوقت نفسه باستخدام التوكن نفسه.

## Telegram Stars

يستخدم المشروع العملة `XTR` وفاتورة Stars مباشرة دون مزود دفع خارجي. السعر الافتراضي لتحديث السورس 1⭐ ويمكن تغييره من داخل البوت للمشرف عبر `/setprice 1`. اختبر الدفع في البوت قبل إتاحته للمستخدمين.

## الأمان والنسخ الاحتياطي
- لا ترسل التوكن لأي شخص ولا تضعه في مستودع Git.
- احتفظ بنسخة احتياطية دورية من مجلد `data/`، خصوصاً `bot.sqlite3`.
- اسمح باتصالات SSH الضرورية فقط واستخدم تحديثات النظام.
- لا تشغّل ملفات Lua التي يرسلها المستخدمون؛ فحص الصياغة لا يعني تنفيذها.

## حدود النسخة الحالية
هذه حزمة نشر VPS للنسخة التأسيسية. القائمة تعرض ثمانية أزرار، لكن بعض الأدوات ما زالت واجهات غير مفعّلة؛ الوظائف الفعلية الحالية تشمل فحص Lua وفحص ZIP ومسار نصي. فحص ZIP لا يعادل تحليل أو إعادة بناء تنسيق PAK خاص. لا تتضمن الحزمة حقن ملفات في الألعاب أو تجاوز الحماية.
