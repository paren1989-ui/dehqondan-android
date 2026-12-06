# V2.1 dan V2.2 ga

| Qism | V2.1 | V2.2 |
| --- | --- | --- |
| Hisob ochish | Bot anketasi va /mobile kodi | Android anketasi, shaxsiy Telegram kontakti, olti xonali kod |
| Kirish | /mobile orqali bir martalik kod | Telefon/parol, parolni ko‘rsatish, sessiyani eslab qolish, eski /mobile |
| Tiklash | /mobile bilan yangi sessiya | Bog‘langan Telegram akkauntiga kod va yangi parol |
| Telefonni tasdiqlash | Bot bilan umumiy bog‘lash kodi | Ilovaga tegishli maxfiy sessiya va undan alohida bir martalik /start parametri; Telegram ID, kontakt egasi va +998 raqam tekshiriladi |
| Ilovaga qaytish | Qo‘lda qaytish | HTTPS App Link, brauzerdagi qaytish tugmasi va shifrlangan mahalliy sessiya holati |
| Katalog | Matnli qidirish | Matnli qidirish, xaridor katalogida va mehmon oynasida toifa bo‘yicha saralash |
| Sotuvchi | E’lon va tahrirlash | E’lon qo‘shilganda yoki “Mening mahsulotlarim”dan toifani belgilash |
| Ma’lumotlar bazasi | Migratsiyalar 1–6 | Qo‘shimcha V7; eski ID, savat, buyurtma va moliyaviy yozuvlar saqlanadi |
| Komissiya | Yetkazilgan sotuvdan 5% | Xuddi shu tartib; xaridor qo‘shimcha komissiya to‘lamaydi |
| Android | 2.1.0+3 | 2.2.0+4; oldingi release sertifikati va package ID |

**Hisobni himoyalash.** Parollar Argon2id bilan individual salt ishlatib xeshlanadi. Ma’lumotlar bazasida olti xonali kodning server siri bilan hisoblangan HMAC qiymati saqlanadi. Dasturda kodni tasdiqlash uchun Telegram havolasidan alohida vaqtinchalik sessiya ham kerak. Koddan bir marta foydalanish mumkin. Bitta so‘rovda beshta xato urinishdan so‘ng yangi tasdiqlash kerak. Qayta yuborish cheklovi telefon bo‘yicha turli sessiyalarda ham amal qiladi. Login xatosi telefon yoki parolning qaysi biri mos kelmaganini aytmaydi. Parolni tiklash so‘rovi tanish va notanish raqamlarga bir xil shaklda javob beradi.

**Moslik.** Bank rekvizitlari, rasm/PDF cheklar, administrator tekshiruvi, xaridor/sotuvchi/biznes rollari, buyurtma va komissiya tarixi avvalgi jadvallar bilan ishlaydi. Android ilovasida bank o‘tkazmasi V2.1 dagidek chek orqali tasdiqlanadi. Yanada eski V1.0 debug kalitiga nisbatan V2.1 hujjatida ko‘rsatilgan cheklov saqlanadi.
