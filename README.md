# Kutubxona — Django loyihasi

Kutubxona katalogini yuritish, kitoblarni qidirish, o'quvchilarga qarzga berish va muddatida qaytarilishini nazorat qilish uchun yaratilgan Django veb-ilovasi.

## Imkoniyatlar

- **Kitoblar katalogi:** kitoblar ro'yxati, muqova rasmlari (`cover`), o'rtacha reyting, batafsil sahifa, muallif va janr bo'yicha ko'rish
- **Qidiruv, filtr va saralash:** sarlavha, muallif, janr va ISBN bo'yicha `Q` obyektlari yordamida qidirish, janr/muallif/mavjudlik filtrlari hamda alifbo, nashr yili, eng ko'p o'qilganlar va reyting bo'yicha saralash
- **Tungi rejim (Dark mode):** navigatsiyadagi tugma orqali yorug'/qorong'i mavzuga o'tish (`localStorage` da saqlanadi)
- **Xabarnomalar va eslatmalar:** sayt ichidagi xabarnomalar (`/notifications/`) hamda `python manage.py send_loan_reminders` buyrug'i (muddati yaqinlashgan va muddati o'tgan qarzlar uchun email + xabarnoma)
- **REST API (`/api/`):** Django REST Framework asosida kitoblar, mualliflar, janrlar, qarz olish/qaytarish/uzaytirish, sharhlar, profil va xabarnomalar uchun JSON API
- **Productionga tayyor sozlamalar:** `.env` (`.env.example`), `WhiteNoise` statik fayllari va `Dockerfile`
- **Sahifalash (Pagination):** katalog, muallif/janr kitoblari, sevimlilar va qarzlar ro'yxatini sahifalarga bo'lish (filtr parametrlarini saqlagan holda)
- **Qarzga olish va muddatni uzaytirish:** tizimga kirgan o'quvchi kitobni qarzga oladi (`transaction.atomic()` va `F()`); muddati o'tmagan qarzni yana **+7 kunga** (ko'pi bilan 1 marta, agar navbat bo'lmasa) uzaytirishi mumkin
- **Band qilish (Navbat / Reservation):** bo'sh nusxasi qolmagan kitobga navbatga yozilish; kutubxonachi kitobni qaytarilgan deb belgilaganda navbatdagi birinchi o'quvchi avtomatik xabardor qilinadi
- **Kechikish jarimasi (Fine):** muddati o'tgan har bir kun uchun **2 000 so'm** jarima avtomatik hisoblanadi; kutubxonachi jarima to'langanini belgilashi mumkin
- **Sharh va reytinglar:** o'quvchilar kitobga 1–5 yulduzli baho va izoh qoldirishi, tahrirlashi va o'chirishi mumkin
- **Sevimli kitoblar (Favorites):** kitoblarni sevimlilarga saqlash va `/favorites/` sahifasida ko'rish
- **Kutubxonachi paneli (Dashboard):** umumiy KPI ko'rsatkichlar, Top-5 eng ko'p o'qilgan kitoblar, Top-5 eng faol o'quvchilar, muddati yaqinlashayotgan qarzlar va faol band qilishlar
- **Muallif va janrlarni saytdan boshqarish (CRUD):** kutubxonachi `/manage/authors/` va `/manage/genres/` orqali qo'shadi, tahrirlaydi va o'chiradi
- **CSV eksport:** faol, muddati o'tgan yoki barcha qarzlarni Excel bilan mos UTF-8 CSV fayl sifatida yuklab olish (`/loans/export/`)
- **Cheklovlar:**
  - Bo'sh nusxa qolmagan kitobni qarzga olib bo'lmaydi
  - Bir o'quvchi bir vaqtning o'zida ko'pi bilan **3 ta** kitob qarzga olishi mumkin
  - Bitta o'quvchi ayni bir kitobni qaytarmasdan turib qayta qarzga ololmaydi
- **Qaytarish:** faqat kutubxonachi kitob qaytarilganini belgilaydi va mavjud nusxalar soni atomar tarzda tiklanadi
- **Muddati o'tgan va faol qarzlar:** kutubxonachi uchun alohida nazorat ro'yxatlari
- **Rollar:**
  - **O'quvchi:** katalogda qidiradi, kitobni qarzga oladi va shaxsiy sahifasida (`Mening qarzlarim`) faol, muddati o'tgan hamda qaytarilgan qarzlarini ko'radi
  - **Kutubxonachi (`is_staff`, `is_superuser` yoki `Librarian` guruhi):** kitob qo'shadi, tahrirlaydi, o'chiradi, faol va muddati o'tgan qarzlarni ko'radi hamda kitoblarni qaytarilgan deb belgilaydi
- **Autentifikatsiya va profil:** ro'yxatdan o'tish, tizimga kirish/chiqish, shaxsiy profil (foydalanuvchi ma'lumotlari, o'qish/kutubxonachi statistikasi, profil rasmini yuklash va tahrirlash)
- **Ko'p tillilik (i18n):** `UZ` (O'zbekcha), `EN` (English) va `RU` (Русский) tillari — navigatsiyadan tanlanganda sahifa darhol tanlangan tilga o'tadi (`python manage.py compile_locales` orqali `.mo` tarjimalarni yangilash mumkin)
- **Django admin paneli:** `Author`, `Genre`, `Book`, `Loan`, `Profile` modellari uchun qulay boshqaruv

## Modellar

- **`Author`** — muallif (`first_name`, `last_name`, `bio`, `birth_date`, `death_date`)
- **`Genre`** — janr (`name`, avtomatik unikal `slug`, `description`)
- **`Book`** — kitob (`title`, `slug`, `author`, `genres`, `isbn`, `description`, `published_year`, `total_copies`, `available_copies`)
- **`Loan`** — qarz yozuvi (`book`, `reader`, `librarian`, `borrowed_at`, `due_date`, `returned_at`, `status`, `notes`)
- **`Profile`** — foydalanuvchi profili (`user`, `avatar`, `bio`, `phone`, `address`)
- **`Reservation`** — bo'sh nusxasi yo'q kitoblar uchun navbat (`book`, `reader`, `status`, `created_at`, `notified_at`)
- **`Review`** — kitob sharhlari va 1–5 baho (`book`, `reader`, `rating`, `comment`)
- **`Favorite`** — o'quvchining sevimli kitoblari (`book`, `reader`)

## Asosiy URL manzillar

| Manzil | Tavsif | Ruxsat |
| --- | --- | --- |
| `/` | Kitoblar katalogi (qidiruv, filtr, pagination) | Hamma |
| `/books/<slug>/` | Kitob tafsiloti | Hamma |
| `/books/<slug>/borrow/` | Kitobni qarzga olish (`POST`) | Kirgan o'quvchi |
| `/authors/<id>/` | Muallif sahifasi va kitoblari | Hamma |
| `/genres/<slug>/` | Janr sahifasi va kitoblari | Hamma |
| `/profile/` | Shaxsiy profil va statistika | Kirgan foydalanuvchi |
| `/profile/edit/` | Profil ma'lumotlari va rasmni tahrirlash | Kirgan foydalanuvchi |
| `/profile/password/` | Parolni o'zgartirish | Kirgan foydalanuvchi |
| `/my-loans/` | O'quvchining shaxsiy qarzlar sahifasi | Kirgan o'quvchi |
| `/books/add/` | Yangi kitob qo'shish | Kutubxonachi |
| `/books/<slug>/edit/` | Kitobni tahrirlash | Kutubxonachi |
| `/books/<slug>/delete/` | Kitobni o'chirish | Kutubxonachi |
| `/dashboard/` | Kutubxonachi statistika paneli (Dashboard) | Kutubxonachi |
| `/manage/authors/` | Mualliflarni boshqarish (CRUD) | Kutubxonachi |
| `/manage/genres/` | Janrlarni boshqarish (CRUD) | Kutubxonachi |
| `/loans/active/` | Barcha faol qarzlar ro'yxati | Kutubxonachi |
| `/loans/overdue/` | Muddati o'tgan qarzlar ro'yxati | Kutubxonachi |
| `/loans/export/?scope=active\|overdue\|all` | Qarzlar hisobotini CSV eksport qilish | Kutubxonachi |
| `/loans/<id>/return/` | Qarzni qaytarilgan deb belgilash (`POST`) | Kutubxonachi |
| `/register/` | O'quvchi ro'yxatdan o'tishi | Hamma |
| `/accounts/login/` | Tizimga kirish | Hamma |
| `/notifications/` | Shaxsiy xabarnomalar | Kirgan foydalanuvchi |
| `/api/` | REST API (books, authors, genres, loans, profile, notifications) | Rol bo'yicha |
| `/admin/` | Django admin paneli | Admin / Staff |

## Ishga tushirish

Loyiha papkasiga o'ting:

```bash
cd "Django Loyhalar/library"
```

Virtual muhitni faollashtiring va kutubxonalarni o'rnating:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Migratsiyalarni bajaring, namuna ma'lumotlarni yuklang va serverni ishga tushiring:

```bash
python manage.py migrate
python manage.py seed_demo   # namuna kitoblar, mualliflar, janrlar, qarzlar va demo hisoblar
python manage.py runserver
```

Brauzerda oching: <http://127.0.0.1:8000/>

## Demo hisoblar

`python manage.py seed_demo` buyrug'i quyidagi hisoblarni yaratadi:

| Rol | Login | Parol |
| --- | --- | --- |
| Admin / Kutubxonachi (superuser) | `admin` | `admin12345` |
| Kutubxonachi (`Librarian` guruhi) | `librarian` | `librarian123` |
| O'quvchi | `reader` | `reader123` |
| O'quvchi | `ali` | `reader123` |

> **Eslatma:** Yangi foydalanuvchini kutubxonachi qilish uchun admin panelda unga **Staff status** bering yoki `Librarian` guruhiga qo'shing.

## Testlarni ishga tushirish

```bash
python manage.py test library -v 2
```

## Loyiha tuzilishi

```text
library/
├── manage.py
├── requirements.txt
├── README.md
├── db.sqlite3
├── config/                          # Django loyiha sozlamalari
│   ├── settings.py
│   ├── urls.py
│   ├── asgi.py
│   └── wsgi.py
└── library/                         # Asosiy ilova
    ├── models.py                    # Author, Genre, Book, Loan
    ├── views.py                     # Katalog, qidiruv, qarz olish/qaytarish, CRUD
    ├── forms.py                     # BookForm, RegisterForm
    ├── urls.py                      # Ilova marshrutlari
    ├── admin.py                     # Admin panel sozlamalari
    ├── tests.py                     # Model va view testlari
    ├── templatetags/
    │   └── library_tags.py          # query_transform, user_is_librarian
    └── templates/
        ├── base.html
        ├── registration/
        │   ├── login.html
        │   └── register.html
        └── library/
            ├── book_list.html
            ├── book_detail.html
            ├── author_detail.html
            ├── genre_detail.html
            ├── my_loans.html
            ├── active_loans.html
            ├── overdue_loans.html
            ├── book_form.html
            └── book_confirm_delete.html
```
