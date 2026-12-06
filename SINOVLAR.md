# V2.2.0+4 sinov natijalari

Sinovlar vaqtinchalik PostgreSQL bazasida bajarildi. Telegram xabarlari, kontaktlar va fayl uzatish uchun sinov adapteri ishlatildi. HTTP tekshiruvi alohida ishga tushirilgan mahalliy API bilan bajarildi.

| Tekshiruv | Natija |
| --- | --- |
| flutter analyze | Muammo topilmadi |
| flutter test | 10 ta test o‘tdi |
| pytest | 30 ta server, bot va migratsiya testi o‘tdi |
| Mahalliy HTTP | Baza, katalog, autentifikatsiya marshrutlari, qaytish sahifasi va Android App Links sertifikat qiymati tekshirildi |
| flutter build apk --release | 47 047 876 baytli release APK yig‘ildi |
| apksigner verify --verbose --print-certs | V2.1 va V2.2 uchun v1 va v2 imzolari tasdiqlandi |
| aapt dump badging | Ikkalasida uz.dehqondan.dehqondan_xaridorgacha. Build 3 dan 4 ga oshdi. Minimal API 23. arm64-v8a, armeabi-v7a, x86_64 |
| actionlint | Ikkala GitHub Actions konfiguratsiyasi mahalliy tekshiruvdan o‘tdi |

## Funksional qamrov

| № | Jarayon | Sinovda kuzatilgan natija |
| --- | --- | --- |
| 1 | Ro‘yxatdan o‘tish | Ilova so‘rovi, Telegram tasdig‘i va OTP bilan hisob ochildi. Bazaga Argon2id xeshi yozildi. |
| 2 | Telegram deep link | Bir martalik parametr bot handleriga uzatildi. Ishlatilgan parametr boshqa hisob uchun rad etildi. |
| 3 | Telefonni tasdiqlash | Kontakt egasi va kiritilgan raqam tekshirildi. Mos kelmaganda kod berilmadi. |
| 4 | Kod yuborish va tekshirish | Sinov Telegram adapteri olgan kod API orqali tasdiqlandi. Erta takroriy yuborish cheklandi. |
| 5 | Xato va eskirgan kod | Xato urinishlar chegarasi va muddati o‘tgan kod tekshirildi. |
| 6 | Bir martalik foydalanish | Oldin ishlatilgan kod rad etildi. Parallel tasdiqlashda faqat bittasi bajarildi. |
| 7 | Telefon va parol | Mahalliy formatdagi raqam bilan kirish muvaffaqiyatli. Xato parol rad etildi. |
| 8 | Parolni tiklash | Bog‘langan akkauntga yuborilgan sinov kodi bilan parol almashtirildi. Eski parol va sessiya bekor bo‘ldi. |
| 9 | Avvalgi Telegram hisobi | Sotuvchining avvalgi ID raqami, tasdiqlangan holati va mahsulotga egaligi saqlandi. |
| 10 | Takroriy hisob | Boshqa Telegram egasi bilan mos telefonni birlashtirish rad etildi. Parallel tasdiqdan keyin bazada bitta foydalanuvchi qoldi. |
| 11 | Kabinetlar | Rollar menyusi, rol almashtirish va xaridorning administrator amallariga kirishi cheklangani tekshirildi. |
| 12 | Mahsulot va buyurtma | Sotuvchi mahsulot rasmini yukladi. Mahsulot katalogda topildi, xaridor buyurtma berdi. Toifa filtri tekshirildi. |
| 13 | Cheklar | PDF va JPEG namunasi API orqali yuborildi. Nomaqbul fayl rad etildi. |
| 14 | To‘lovni tasdiqlash | Administrator tasdiqlagach, xaridorning 20 000 so‘mlik to‘lovi bazada tasdiqlangan holatga o‘tdi. |
| 15 | Komissiya | Yetkazilgan 20 000 so‘mlik savdoda sotuvchiga 1 000 so‘m hisoblandi. 400 so‘m to‘langach 600 so‘m qoldi, keyingi to‘lovdan keyin qarz nol bo‘ldi. Takroriy hisoblash tekshirildi. |
| 16 | Sinxronizatsiya | Mobil API va bot bir xil PostgreSQL yozuvlarini o‘qidi. Botdagi mahsulot toifasi va API katalogi mos keldi. |
| 17 | Migratsiya | Eski sxema va V2.1 moliyaviy ma’lumotlari bilan migratsiya takrorlandi. Avvalgi sessiya va chek yozuvlarining saqlanishi tekshirildi. |

Flutter widget testlari orasida ilovani qayta ochganda tasdiqlash oynasini tiklash va takroriy parol mos kelmaganda so‘rovni to‘xtatish tekshiruvlari bor. Sinov kodlari mobile/test va tests papkalarida.

**V2.2 APK SHA-256**
d29357f7d2283ac3c137a6bb6dbe9cfa71328c58eb851b6677183baa98073934

**V2.1 va V2.2 uchun umumiy imzolash sertifikati SHA-256**
dc9c78f7b4880812bcfcddafdb1c2f16a5fb0ed96a9faf33bf8afb6743a9caae

**Sinov chegaralari.** Telefonga o‘rnatish, mavjud ilova ustiga amaliy yangilash, haqiqiy Telegram akkauntida Start bosish, kontakt yuborish va ilovaga qaytish qurilmada sinalmagan. APKlar darajasida sertifikat, package ID va build raqami mosligi tasdiqlandi. Bank orqali haqiqiy pul o‘tkazilmadi. GitHub Actions bulutda ishga tushirilmadi. Railway, GitHub va ishlab turgan bazaga o‘zgartirish kiritilmadi. Yangi hisob ochish, telefon/parol bilan kirish va tiklash uchun V2.2 server komponentlarini joylashtirish kerak.
