# Android katalog MVP
Bu qo‘shimcha paket. Asl bot fayllarini almashtirmaydi. GitHub’da alohida branch yoki yangi private repo ishlating. ZIP ichidagi yashirin .github papkasini ham yuklang. Actions > Android APK > Run workflow. Natijadagi Artifacts bo‘limidan APK arxivini yuklang. Debug APK sinov uchun, Play Store uchun emas.

API ixtiyoriy: Railway’da alohida servis, root directory /mobile_api, DATABASE_URL uchun mavjud Postgres servisiga reference variable, public HTTPS domain. Botning start command yoki variables sozlamalarini o‘zgartirmang. Yangi servis xarajat keltirishi mumkin; avval tarifni tekshiring. API faqat tasdiqlangan mahsulotlarni o‘qiydi, migratsiya qilmaydi. API URL ni workflow input sifatida bering. Maxfiy token yoki DB URL ni APK ga kiritmang.

Hozirgi versiya: katalog va qidiruv. Rasm, login, buyurtma, sotuvchi va admin kabineti hali yo‘q. Flutter build va real DB sinovi bu muhitda bajarilmagan. API Python sintaksisi tekshirildi.
