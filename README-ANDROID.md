# Dehqondan Xaridorgacha

Ushbu loyiha Telegram bot, Flutter Android ilovasi va FastAPI serveridan iborat. Bot hamda Android bitta PostgreSQL bazasidagi foydalanuvchilar, mahsulotlar, savatlar, buyurtmalar va komissiyalar bilan ishlaydi.

## Telefonda boshlash

1. Serverlar ishga tushgach, Android ilovasidagi ⚙ sozlamaga mobil API xizmatining HTTPS manzilini kiriting. Agar yig‘ishda API_URL berilgan bo‘lsa, manzil tayyor bo‘ladi.
2. Shu loyihaning Telegram boti bilan **shaxsiy suhbatda** `/mobile` yuboring. O‘z kontaktingizni tasdiqlang. Javobdagi bir martalik kodni ilovaga kiriting. Kod 5 daqiqa amal qiladi. Yangi kirish shu hisobning oldingi mobil sessiyasini yopadi.
3. Mavjud foydalanuvchi o‘z kabinetiga kiradi. Yangi foydalanuvchi xaridor, sotuvchi yoki restoran/chakana biznes rolida ro‘yxatdan o‘tadi. Katalogni kirishdan oldin ham ko‘rish mumkin.

## Kabinetlar

| Kabinet | Amallar |
| --- | --- |
| Xaridor va biznes | Katalog va qidiruv, mahsulot rasmi, shikoyat, miqdor tanlash, savat, yetkazish manzili, buyurtma holati, yangi buyurtmani bekor qilish, buyurtma uchun to‘lov cheki |
| Sotuvchi | Tasdiqlanish, rasmli e’lon, nom/tavsif/narx/qoldiqni tahrirlash, olib tashlash, buyurtmani tasdiqlash yoki rad etish, yetkazilganini belgilash, statistika va komissiya |
| Administrator | Sotuvchini tasdiqlash, rad etish, bloklash yoki qayta ochish, mahsulot va shikoyat moderatsiyasi, savdo ko‘rsatkichlari, rekvizitlar, buyurtma cheklari va komissiya hisob-kitoblari |
| Umumiy | Profilni ko‘rish va tahrirlash, rol qo‘shish yoki almashtirish, oxirgi 50 ta savdo xabarnomasi |

## To‘lov tartibi

**Xaridor.** Administrator «Xaridor to‘lov rekvizitlari» bo‘limida mablag‘ qabul qiluvchi rekvizitlarni kiritadi. Xaridor tasdiqlangan yoki yetkazilgan buyurtmani ochib, «Buyurtmani to‘lash» tugmasini bosadi. U bank orqali ko‘rsatilgan summani o‘tkazib, rasm yoki PDF chek yuboradi. Administrator bankdagi tushumni tekshirib, «Buyurtma cheklari» bo‘limida qaror qabul qiladi. Natija xaridorning buyurtmasi va xabarnomalarida ko‘rinadi.

**Sotuvchi.** Yetkazilgan savdodan 5% komissiya hisoblanadi. Administrator «To‘lov rekvizitlari» bo‘limida komissiya uchun rekvizit kiritadi. Sotuvchi qarzini to‘liq yoki qisman o‘tkazadi va chek yuboradi. Tasdiqlangan summa qarzdan ayriladi. Rad etilgan chek o‘rniga yangisini yuborish mumkin. Buyurtma summasi va sotuvchi komissiyasi alohida jadvallarda yuritiladi.

Ilova JPG/PNG rasmlar va PDF cheklar uchun 8 MB gacha fayl qabul qiladi. Moslik uchun ilovadan yuborilgan fayl foydalanuvchining bot bilan shaxsiy chatiga ham tushadi. Admin PDF chekni telefondagi PDF o‘quvchida ochadi. Bank o‘tkazmasi tashqi bank ilovasida bajariladi, tasdiq qo‘lda beriladi.

## Mavjud bazaga ulash

Python 3.12 bilan loyiha ildizida quyidagini bajaring.

```sh
python -m pip install -r mobile_api/requirements.txt
```

Bot va mobil API xizmatlarining server muhitida bir xil uchta qiymatni sozlang.

| Muhit o‘zgaruvchisi | Qiymat |
| --- | --- |
| DATABASE_URL | Mavjud PostgreSQL xizmatining ulanish manzili |
| TELEGRAM_BOT_TOKEN | Mavjud botning BotFather tokeni |
| ADMIN_IDS | Administratorlarning vergul bilan ajratilgan raqamli Telegram ID raqamlari |

Ikki xizmatning boshlash buyruqlari quyidagicha.

```sh
# Telegram bot xizmati
python bot.py
# Alohida mobil API xizmati
uvicorn mobile_api.main:app --host 0.0.0.0 --port 8000 --workers 1
```

Mobil API uchun tashqi HTTPS domen ulang. Docker bilan API yig‘ishda loyiha ildizidan `docker build -f mobile_api/Dockerfile -t dehqondan-api .` ishlatiladi. Ikkala xizmat migratsiyalarni bir xil blokirovka orqali ishga tushiradi. Mavjud v1–v5 sxemasiga v6 migratsiyasi mobil sessiyalar, bog‘lash kodlari, xabarnomalar va xaridor to‘lovlari jadvallarini qo‘shadi. Bazaning zaxira nusxasini odatiy tartibda oling. Arxivdagi docker-compose.yml alohida mahalliy sinov bazasi uchundir.

Buyurtma va to‘lovlar PostgreSQL’da saqlanadi. Tugallanmagan forma holati xizmat xotirasida turadi. API qayta ishga tushsa, bo‘limni qayta oching. Telegram polling xizmatining bitta nusxasini ishga tushiring.

## Android yig‘ish

Flutter 3.24.5, JDK 17 va Android SDK 35 bilan:

```sh
cd mobile
flutter pub get
flutter analyze
flutter test
flutter build apk --debug
```

Sinov APK manzili: `mobile/build/app/outputs/flutter-apk/app-debug.apk`. Server manzilini yig‘ishda kiritish uchun `--dart-define=API_URL=https://SIZNING-DOMENINGIZ` parametrini qo‘shing. GitHub Actions jarayoni server testlarini va Flutter tekshiruvlarini bajaradi, so‘ng sinov APK sini yig‘adi. Do‘konda nashr qilish uchun o‘z reliz kalitingiz kerak.

## Server testlari

```sh
python -m pip install -r mobile_api/requirements.txt -r requirements-dev.txt
# TEST_PG — bazalar yaratish huquqiga ega ALOHIDA sinov PostgreSQL serveri
python -m pytest -q
```

Testlar har bir ssenariy uchun noyob nomli vaqtinchalik baza yaratadi va yakunda uni o‘chiradi. HTTP integratsiya testi mobil kod, rol, moderatsiya, savat, buyurtma, ikki turdagi to‘lov, PDF chek, qarz qoldig‘i va sessiyani yopishni tekshiradi. Telegram tarmog‘i va fayl uzatish testlarda taqlid qilinadi.
