# شطرنج آنلاین (Flask)

## اجرا
```bash
python -m venv venv
source venv/bin/activate        # ویندوز: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```
سپس http://127.0.0.1:5000 را باز کنید. برای آزمایش دو نفره، دو مرورگر جدا (یا یک پنجره‌ی ناشناس) باز کنید و دو حساب بسازید.

برای دسترسی از دستگاه‌های دیگر در همان شبکه: `HOST=0.0.0.0 python app.py`

## امکانات
- ثبت‌نام و ورود
- اتاق خصوصی با کد، حریف تصادفی، بات (آسان، متوسط، سخت)
- حرکت و چت بلادرنگ با Socket.IO؛ مهره‌های شما همیشه پایین صفحه
- ذخیره‌ی بازی، حرکت‌ها و چت در SQLite با Flask-SQLAlchemy (`instance/chess.db`)
- دکمه‌ی راهنمای نامحدود در بازی با بات
- رتبه‌بندی Elo (بازی با بات روی امتیاز اثر ندارد)
- درخواست بازی و پیام خصوصی از صفحه‌ی رتبه‌بندی
- تساوی، تسلیم، قلعه (شاه را دو خانه ببرید، روی رخ بزنید، یا از دکمه‌ی قلعه استفاده کنید)، آن‌پاسان، ارتقا، پات و تکرار سه‌باره

## فایل‌ها
- `app.py` مسیرها و رویدادهای بلادرنگ
- `models.py` جدول‌ها
- `rules.py` قوانین شطرنج (با کتابخانه‌ی python-chess)
- `bot.py` هوش بات
- `templates/`, `static/` رابط کاربری

## نکته‌ها
- کتابخانه‌ی کلاینت Socket.IO از CDN (jsdelivr یا cdnjs) بارگذاری می‌شود. اگر در دسترس نیست، فایل `socket.io.min.js` (نسخه‌ی 4.8.1) را در `static/` بگذارید؛ خودکار استفاده می‌شود.
- ساعت بازی ندارد.
- سرور داخلی برای توسعه و استفاده‌ی کوچک است و باید با یک پردازه اجرا شود. برای انتشار عمومی، پشت HTTPS و با سرور مناسب اجرا کنید و محدودیت نرخ درخواست و محافظت CSRF اضافه کنید.

## اگر وارد نمی‌شوید
- سایت را در مرورگر معمولی باز کنید (نه پیش‌نمایش داخلی ویرایشگر؛ کوکی ممکن است مسدود شود).
- اگر صفحه‌ی خطا دیدید، متن خطای ترمینال را بررسی کنید.
- برای شروع از نو، سرور را ببندید و `instance/chess.db` را حذف کنید.

## Railway
Deploy this folder as the repository root. Set SECRET_KEY to a persistent random value. For persistent SQLite, attach a volume at /data and set DATABASE_URL=sqlite:////data/chess.db. Use one replica. Railway supplies PORT automatically. For local LAN access the server binds to 0.0.0.0 by default.
