# Dehqondan Xaridorgacha V2.2 ni yangilash

**Telefon uchun** paket nomi `uz.dehqondan.dehqondan_xaridorgacha`, versiya `2.2.0+4`. Oldingi topshiriqda berilgan V2.1 release APK `2.1.0+3` bilan bir xil sertifikat ishlatilgan.

## Qaysi tartibda yangilash kerak?

**Avval API va botni, keyin telefon ilovasini yangilang.** Yangi ro‘yxatdan o‘tish uchun ikkala server xizmati ham V2.2 bo‘lishi kerak. Ishlab turgan xizmatlarga ushbu topshiriqda deploy qilinmadi.

| Server holati | Telefonda foydalanish |
| --- | --- |
| Bot va API V2.1 | Amaldagi sessiya, avvalgi “/mobile kodi bilan kirish”, katalog va savdo amallari davom etadi. Yangi anketa, telefon/parol, parol tiklash, kodni qayta yuborish va toifa filtri uchun V2.2 server kerak. Eski API toifa parametrini e’tiborsiz qoldirishi mumkin. |
| API V2.2, bot V2.1 | Yangi ro‘yxatdan o‘tish havolasini eski bot yakunlay olmaydi. Bot ham yangilangach yangi anketani boshlang. |
| API va bot V2.2 | Android anketasi, Telegram kontaktini tasdiqlash, telefon/parol, tiklash, toifalar va avvalgi savdo funksiyalari ishlashga tayyor. |

## 1. GitHub va sinov muhiti

1. ZIP’ni oching. `mobile/`, `mobile_api/`, `migrations/`, `tests/`, ildizdagi Python fayllari va yashirin `.github/` papkasi mavjudligini tekshiring.
2. Avval alohida branch va alohida Railway test muhitidan foydalaning. Test bot tokeni, test administratorlari va alohida PostgreSQL ulang. Ishlab turgan bot tokeni bilan ikkinchi polling nusxasini ishga tushirmang.
3. `paren1989-ui/dehqondan-android` uchun `mobile/`, `.github/workflows/build-apk.yml` va API uchun to‘liq server kodini joylang. `mobile_api/Dockerfile` loyiha ildizini build context sifatida oladi. Unga ildizdagi Python modullari, `requirements.txt` va `migrations/` ham kerak.
4. `paren1989-ui/dehqondan-xaridorgacha` bot reposiga ildizdagi barcha Python fayllari, `requirements.txt`, `migrations/` ni bir xil versiyada olib o‘ting. Server CI ishlatiladigan repoga `mobile_api/`, `tests/`, `pytest.ini`, `requirements-dev.txt` hamda `.github/workflows/server-tests.yml` ham kiriting.
5. Avtomatik deploy qaysi branchni kuzatishini Railway’da tekshiring. Test branchdagi ish tugagach, ishlab turgan branch va xizmatlarni yangilashni alohida tasdiqlang.

## 2. PostgreSQL va Railway supportive-trust

1. Ishlab turgan PostgreSQL xizmatining zaxira nusxasini oling va tiklanishini alohida bazada tekshiring. Hozirgi bot hamda API deployment versiyalarini qayd eting.
2. `dehqondan-android` va `dehqondan-xaridorgacha` xizmatlarida mavjud `DATABASE_URL`, `TELEGRAM_BOT_TOKEN` va `ADMIN_IDS` server sozlamalarini saqlang. Ikkala xizmat bitta bazaga va bitta botga ulanadi. Ro‘yxatdan o‘tish uchun SMS provayder kaliti talab qilinmaydi.
3. API build konteksti repo ildizi, Dockerfile yo‘li `mobile_api/Dockerfile`. Docker ishlatilmasa `python -m pip install -r mobile_api/requirements.txt` bilan o‘rnating. API start buyrug‘i quyida.

```sh
uvicorn mobile_api.main:app --host 0.0.0.0 --port "${PORT:-8000}" --workers 1
```

4. API’ni birinchi ishga tushiring. Start vaqtida `db.migrate` advisory lock oladi, `schema_migrations`ni tekshiradi va `migrations/007_android_accounts.sql`ni tranzaksiyada bir marta qo‘llaydi. V7 Android hisoblari, vaqtincha tasdiqlash sessiyalari, urinish hisoblagichlari va mahsulot toifasini qo‘shadi. Eski mahsulotlarga “Boshqa” qiymati beriladi. SQL faylini alohida qo‘lda bajarish talab qilinmaydi.
5. `/health` sahifasida `{"ok":true}`, `/openapi.json`da `/auth/begin`, `/auth/confirm`, `/auth/login`, `/auth/resend` va avvalgi `/session` yo‘llari borligini tekshiring. Quyidagi so‘rov faqat migratsiya tarixini o‘qiydi.

```sql
SELECT version, applied_at FROM schema_migrations ORDER BY version;
```

6. Bot xizmatida `python -m pip install -r requirements.txt`, start buyrug‘i `python bot.py`. Eski polling jarayoni bilan yangisini bir vaqtda ishlatmang. Bot va API’da Argon2 kutubxonasi ham o‘rnatilishi kerak.
7. Maxsus havola aynan `@DehqondanXaridorgacha_bot` uchun. “Ilovaga qaytish” tugmasi API domenidagi `/auth/return`ga olib boradi. `/.well-known/assetlinks.json` HTTPS orqali ochilishi va V2.1/V2.2 sertifikatini qaytarishi kerak. Android havolani bevosita ochmasa, veb-sahifadagi “Android ilovasini ochish” tugmasi yoki oxirgi ochilgan ilovalar orqali qaytiladi.
8. Muammo yuz bersa, avvalgi bot va API deploymentiga qayting va vaqtincha `/mobile`dan foydalaning. V7 ustunlari va jadvallarini qoldiring. Eski zaxirani jonli baza ustiga tiklash zaxira olinganidan keyingi savdolarni yo‘qotishi mumkin.

## 3. Telefonda

1. V2.1 release o‘rnatilgan telefonda APKni ochib **Yangilash**ni tanlang. Shu topshiriqdagi V2.1 va V2.2 imzolari mos. Boshqa sinov APKsi yoki boshqa kalit bilan yig‘ilgan nusxaga bu moslik tatbiq etilmaydi.
2. Telefon va parol bilan yangi hisob ochish uchun **Ro‘yxatdan o‘tish**ni bosing. Ism-familiya, +998 raqam, viloyat, tuman, parol, takroriy parol va rolni kiriting.
3. **Telegram orqali kod olish**ni bosing. Hisobingizdagi botni oching, so‘ralsa **Start**ni o‘zingiz bosing va **Telefonimni tasdiqlash** tugmasida o‘z kontaktingizni yuboring. Botga qaytadan anketa to‘ldirilmaydi.
4. **Ilovaga qaytish** orqali olti raqamli kodni kiriting. Telegramga o‘tishdan oldin ariza serverga saqlanadi. Ilova qayta ochilganda vaqtinchalik tasdiqlash bosqichi tiklanadi. Kod besh daqiqagacha, ariza 15 daqiqa amal qiladi. Qayta yuborish oralig‘i kamida 60 soniya.
5. Eski Telegram foydalanuvchisi avvalgi hisobiga telefon/parol qo‘shish uchun aynan o‘sha Telegram akkauntini va o‘sha telefonni tasdiqlaydi. Eski rol va tasdiqlangan sotuvchi holati saqlanadi. Qarama-qarshi eski yozuv aniqlansa, avtomatik birlashtirish amalga oshmaydi. Bunday vaziyatda vaqtincha eski `/mobile` bilan kiring va administrator orqali profilni tekshirtiring.
6. Keyingi kirishda telefon va parolni kiriting. **Meni eslab qolish** belgilansa, qurilmada himoyalangan sessiya tokeni saqlanadi. **Parolni unutdingizmi?** orqali telefon va yangi parolni kiriting. Kod avval bog‘langan Telegram akkauntiga keladi. Kod tasdiqlangach, eski mobil sessiyalar bekor qilinadi.

## 4. Yig‘ish va kalit

Flutter 3.24.5, Dart 3.5.4, JDK 17, Android SDK 34/35 va Build Tools 35.0.0 ishlatildi.

```sh
cd mobile
flutter pub get --enforce-lockfile
flutter analyze --no-pub
flutter test --no-pub
flutter build apk --release --no-pub
```

Release buyrug‘idan oldin **V2.1 shaxsiy imzolash to‘plami** asosida `ANDROID_KEYSTORE_PATH` (mutlaq .jks manzili), `ANDROID_STORE_PASSWORD`, `ANDROID_KEY_ALIAS` va `ANDROID_KEY_PASSWORD` muhit o‘zgaruvchilarini sozlang. GitHub Actions uchun V2.1 dagi `ANDROID_KEYSTORE_BASE64`, `ANDROID_STORE_PASSWORD`, `ANDROID_KEY_ALIAS`, `ANDROID_KEY_PASSWORD` repository secrets saqlanadi. Imzolash kaliti yoki parolni repoga qo‘shmang. CI’da kalit berilmasa alohida nomlangan debug sinov APKsi chiqadi. Ishlab chiqarish nusxasi uchun release faylini tanlang.

Server testlari uchun Python 3.12, PostgreSQL 16 va bazalar yaratish huquqli alohida test ulanishi ishlatiladi. `TEST_PG`ni test serverining `postgres` bazasiga sozlang, so‘ng repo ildizida:

```sh
python -m pip install -r mobile_api/requirements.txt -r requirements-dev.txt
python -m pytest -q
```
