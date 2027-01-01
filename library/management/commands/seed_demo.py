import datetime

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from library.models import Author, Book, Favorite, Genre, Loan, Reservation, Review

User = get_user_model()


class Command(BaseCommand):
    help = "Kutubxona uchun namuna ma'lumotlar (mualliflar, janrlar, kitoblar, qarzlar va demo hisoblar) yaratadi."

    @transaction.atomic
    def handle(self, *args, **options):
        librarian_group, _ = Group.objects.get_or_create(name='Librarian')

        # 1. Demo foydalanuvchilar
        admin_user, created = User.objects.get_or_create(
            username='admin',
            defaults={
                'email': 'admin@library.local',
                'first_name': 'Admin',
                'last_name': 'Kutubxona',
                'is_staff': True,
                'is_superuser': True,
            },
        )
        if created:
            admin_user.set_password('admin12345')
            admin_user.save()

        librarian_user, created = User.objects.get_or_create(
            username='librarian',
            defaults={
                'email': 'librarian@library.local',
                'first_name': 'Dilnoza',
                'last_name': 'Karimova',
            },
        )
        if created:
            librarian_user.set_password('librarian123')
            librarian_user.save()
        librarian_user.groups.add(librarian_group)

        reader_user, created = User.objects.get_or_create(
            username='reader',
            defaults={
                'email': 'reader@library.local',
                'first_name': 'Sardor',
                'last_name': 'Aliyev',
            },
        )
        if created:
            reader_user.set_password('reader123')
            reader_user.save()

        ali_user, created = User.objects.get_or_create(
            username='ali',
            defaults={
                'email': 'ali@library.local',
                'first_name': 'Ali',
                'last_name': 'Valiyev',
            },
        )
        if created:
            ali_user.set_password('reader123')
            ali_user.save()

        # 2. Janrlar
        genres_data = [
            ('Tarixiy roman', "Tarixiy davrlar va voqealar asosida yozilgan badiiy asarlar."),
            ('Badiiy adabiyot', "Jahon va o'zbek adabiyotining sara nasriy asarlari."),
            ('Drama', "Inson kechinmalari va hayotiy ziddiyatlarni aks ettiruvchi asarlar."),
            ('Fantastika', "Ilmiy-fantastik va antiutopik asarlar."),
            ("She'riyat", "Mumtoz va zamonaviy she'riy to'plamlar."),
            ('Dasturlash', "Dasturiy injiniring va dasturlash tillari bo'yicha qo'llanmalar."),
            ('Bolalar adabiyoti', "Yosh o'quvchilar va barcha yoshdagilar uchun qiziqarli qissalar."),
        ]
        genres = {}
        for name, description in genres_data:
            genre, _ = Genre.objects.get_or_create(
                name=name,
                defaults={'description': description},
            )
            genres[name] = genre

        # 3. Mualliflar
        authors_data = [
            (
                'Abdulla',
                'Qodiriy',
                datetime.date(1894, 4, 10),
                datetime.date(1938, 10, 4),
                "O'zbek romanchiligi maktabining asoschisi.",
            ),
            (
                'Abdulhamid',
                "Cho'lpon",
                datetime.date(1897, 1, 1),
                datetime.date(1938, 10, 4),
                "O'zbek adabiyotining yirik shoiri, adibi va tarjimoni.",
            ),
            (
                "O'tkir",
                'Hoshimov',
                datetime.date(1941, 8, 5),
                datetime.date(2013, 5, 24),
                "O'zbekiston xalq yozuvchisi, ko'plab mashhur roman va qissalar muallifi.",
            ),
            (
                'Said',
                'Ahmad',
                datetime.date(1920, 6, 10),
                datetime.date(2007, 12, 5),
                "O'zbekiston Qahramoni, xalq yozuvchisi va hajv ustasi.",
            ),
            (
                'Chingiz',
                'Aytmatov',
                datetime.date(1928, 12, 12),
                datetime.date(2008, 6, 10),
                "Jahon adabiyotining atoqli namoyandasi, qirg'iz yozuvchisi.",
            ),
            (
                'Alisher',
                'Navoiy',
                datetime.date(1441, 2, 9),
                datetime.date(1501, 1, 3),
                "Buyuk o'zbek shoiri, mutafakkir va davlat arbobi.",
            ),
            (
                'George',
                'Orwell',
                datetime.date(1903, 6, 25),
                datetime.date(1950, 1, 21),
                "Ingliz yozuvchisi va publitsisti, mashhur antiutopik romanlar muallifi.",
            ),
            (
                'Antoine',
                'de Saint-Exupery',
                datetime.date(1900, 6, 29),
                datetime.date(1944, 7, 31),
                "Fransuz yozuvchisi va uchuvchisi, 'Kichkina shahzoda' asari muallifi.",
            ),
            (
                'Robert',
                'Martin',
                datetime.date(1952, 12, 5),
                None,
                "Dasturiy ta'minot muhandisi va 'Clean Code' kitobi muallifi.",
            ),
            (
                'Fyodor',
                'Dostoyevskiy',
                datetime.date(1821, 11, 11),
                datetime.date(1881, 2, 9),
                "Rus adabiyotining buyuk psixologik romanlar muallifi.",
            ),
        ]
        authors = {}
        for first_name, last_name, birth_date, death_date, bio in authors_data:
            author, _ = Author.objects.get_or_create(
                first_name=first_name,
                last_name=last_name,
                defaults={
                    'birth_date': birth_date,
                    'death_date': death_date,
                    'bio': bio,
                },
            )
            authors[f'{first_name} {last_name}'] = author

        # 4. Kitoblar (16 ta — 2 sahifali pagination ko'rinishi uchun)
        books_data = [
            (
                "O'tkan kunlar",
                'Abdulla Qodiriy',
                '9789943010001',
                1926,
                4,
                "XIX asr o'rtalaridagi Toshkent va Marg'ilon hayoti, Otabek va Kumush muhabbati haqidagi birinchi o'zbek romani.",
                ['Tarixiy roman', 'Badiiy adabiyot'],
            ),
            (
                'Mehrobdan chayon',
                'Abdulla Qodiriy',
                '9789943010002',
                1929,
                3,
                "Qo'qon xonligi davridagi ijtimoiy hayot va Anvar hamda Ra'noning taqdiri haqidagi roman.",
                ['Tarixiy roman', 'Drama'],
            ),
            (
                'Kecha va kunduz',
                "Abdulhamid Cho'lpon",
                '9789943010003',
                1936,
                3,
                "Zebi taqdiri orqali XX asr boshidagi Turkiston jamiyatini yorituvchi mashhur roman.",
                ['Tarixiy roman', 'Drama'],
            ),
            (
                'Dunyoning ishlari',
                "O'tkir Hoshimov",
                '9789943010004',
                1982,
                5,
                "Ona mehri, bolalik xotiralari va insoniy qadriyatlar haqidagi samimiy qissa.",
                ['Badiiy adabiyot', 'Drama'],
            ),
            (
                'Ikki eshik orasi',
                "O'tkir Hoshimov",
                '9789943010005',
                1986,
                3,
                "Urush yillari va undan keyingi davrdagi insonlar matonati haqidagi roman.",
                ['Badiiy adabiyot', 'Drama'],
            ),
            (
                'Daftar hoshiyasidagi bitiklar',
                "O'tkir Hoshimov",
                '9789943010006',
                2001,
                4,
                "Hayotiy kuzatuvlar, hikmatli fikrlar va qisqa mulohazalar to'plami.",
                ['Badiiy adabiyot'],
            ),
            (
                'Ufq',
                'Said Ahmad',
                '9789943010007',
                1974,
                3,
                "Uch qismdan iborat keng ko'lamli trilogiya — urush va bunyodkorlik yillari tasviri.",
                ['Tarixiy roman', 'Badiiy adabiyot'],
            ),
            (
                'Jimjitlik',
                'Said Ahmad',
                '9789943010008',
                1988,
                2,
                "Inson vijdon va adolat oldidagi mas'uliyati haqidagi roman.",
                ['Drama', 'Badiiy adabiyot'],
            ),
            (
                'Jamila',
                'Chingiz Aytmatov',
                '9789943010009',
                1958,
                2,
                "Sevgi, erkinlik va inson qalbining go'zalligi haqidagi mashhur qissa.",
                ['Badiiy adabiyot', 'Drama'],
            ),
            (
                'Asrga tatigulik kun',
                'Chingiz Aytmatov',
                '9789943010010',
                1980,
                3,
                "Xotira, o'zlik va manqurtlik mavzusini ko'taruvchi falsafiy roman.",
                ['Badiiy adabiyot', 'Fantastika'],
            ),
            (
                'Oq kema',
                'Chingiz Aytmatov',
                '9789943010011',
                1970,
                1,
                "Bolaning pok orzulari va kattalar dunyosi to'qnashuvi haqidagi ta'sirli qissa.",
                ['Drama', 'Bolalar adabiyoti'],
            ),
            (
                'Xamsa',
                'Alisher Navoiy',
                '9789943010012',
                1485,
                4,
                "Besh buyuk dostondan iborat o'zbek mumtoz adabiyotining shoh asari.",
                ["She'riyat", 'Tarixiy roman'],
            ),
            (
                '1984',
                'George Orwell',
                '9789943010013',
                1949,
                3,
                "Totalitar nazorat, haqiqat va shaxs erkinligi haqidagi mashhur antiutopiya.",
                ['Fantastika', 'Drama'],
            ),
            (
                'Kichkina shahzoda',
                'Antoine de Saint-Exupery',
                '9789943010014',
                1943,
                4,
                "Do'stlik, mas'uliyat va qalb bilan ko'rish haqidagi falsafiy ertak-qissa.",
                ['Bolalar adabiyoti', 'Badiiy adabiyot'],
            ),
            (
                'Clean Code',
                'Robert Martin',
                '9789943010015',
                2008,
                3,
                "Toza, o'qilishi oson va barqaror dasturiy kod yozish tamoyillari haqida qo'llanma.",
                ['Dasturlash'],
            ),
            (
                'Jinoyat va jazo',
                'Fyodor Dostoyevskiy',
                '9789943010016',
                1866,
                2,
                "Raskolnikovning ichki ruhiy kurashi va vijdon azobi haqidagi psixologik roman.",
                ['Drama', 'Badiiy adabiyot'],
            ),
        ]

        books = {}
        for title, author_key, isbn, year, total_copies, description, genre_names in books_data:
            book, created = Book.objects.get_or_create(
                isbn=isbn,
                defaults={
                    'title': title,
                    'author': authors[author_key],
                    'published_year': year,
                    'total_copies': total_copies,
                    'available_copies': total_copies,
                    'description': description,
                },
            )
            if created:
                book.genres.set([genres[g] for g in genre_names])
            books[title] = book

        # 5. Namuna qarzlar (agar hali hech qanday qarz yaratilmagan bo'lsa)
        if not Loan.objects.exists():
            now = timezone.now()
            today = timezone.localdate()

            # reader: 1 ta faol (muddatida)
            b1 = books["O'tkan kunlar"]
            Loan.objects.create(
                book=b1,
                reader=reader_user,
                librarian=librarian_user,
                borrowed_at=now - datetime.timedelta(days=3),
                due_date=today + datetime.timedelta(days=11),
                status=Loan.Status.BORROWED,
            )
            b1.available_copies = max(0, b1.available_copies - 1)
            b1.save(update_fields=['available_copies'])

            # reader: 1 ta muddati o'tgan (Oq kema — 1 nusxa bo'lgani uchun endi 0 ta qoladi!)
            b2 = books['Oq kema']
            Loan.objects.create(
                book=b2,
                reader=reader_user,
                librarian=librarian_user,
                borrowed_at=now - datetime.timedelta(days=19),
                due_date=today - datetime.timedelta(days=5),
                status=Loan.Status.OVERDUE,
            )
            b2.available_copies = max(0, b2.available_copies - 1)
            b2.save(update_fields=['available_copies'])

            # reader: 1 ta qaytarilgan qarz tarixi
            b3 = books['Clean Code']
            Loan.objects.create(
                book=b3,
                reader=reader_user,
                librarian=librarian_user,
                borrowed_at=now - datetime.timedelta(days=25),
                due_date=today - datetime.timedelta(days=11),
                returned_at=now - datetime.timedelta(days=13),
                status=Loan.Status.RETURNED,
            )

            # ali: 1 ta muddati o'tgan qarz
            b4 = books['1984']
            Loan.objects.create(
                book=b4,
                reader=ali_user,
                librarian=admin_user,
                borrowed_at=now - datetime.timedelta(days=22),
                due_date=today - datetime.timedelta(days=8),
                status=Loan.Status.OVERDUE,
            )
            b4.available_copies = max(0, b4.available_copies - 1)
            b4.save(update_fields=['available_copies'])

        # 6. Namuna sharhlar, sevimlilar va navbat (band qilish)
        if not Review.objects.exists():
            Review.objects.create(
                book=books["O'tkan kunlar"],
                reader=reader_user,
                rating=5,
                comment="O'zbek adabiyotining eng go'zal va ta'sirli romanlaridan biri.",
            )
            Review.objects.create(
                book=books["O'tkan kunlar"],
                reader=ali_user,
                rating=5,
                comment="Har bir o'quvchi albatta o'qib chiqishi kerak bo'lgan asar.",
            )
            Review.objects.create(
                book=books['Clean Code'],
                reader=reader_user,
                rating=4,
                comment="Dasturchilar uchun juda foydali amaliy maslahatlar bor.",
            )
            Review.objects.create(
                book=books['1984'],
                reader=ali_user,
                rating=5,
                comment="Chuqur falsafiy va ogohlantiruvchi antiutopiya.",
            )

        if not Favorite.objects.exists():
            Favorite.objects.get_or_create(book=books["O'tkan kunlar"], reader=reader_user)
            Favorite.objects.get_or_create(book=books['Clean Code'], reader=reader_user)
            Favorite.objects.get_or_create(book=books['Kichkina shahzoda'], reader=reader_user)
            Favorite.objects.get_or_create(book=books['1984'], reader=ali_user)

        if not Reservation.objects.exists():
            oq_kema = books['Oq kema']
            if not oq_kema.is_available:
                Reservation.objects.get_or_create(
                    book=oq_kema,
                    reader=ali_user,
                    status=Reservation.Status.WAITING,
                )

        self.stdout.write(
            self.style.SUCCESS(
                f"Namuna ma'lumotlar tayyor: "
                f"{Author.objects.count()} muallif, "
                f"{Genre.objects.count()} janr, "
                f"{Book.objects.count()} kitob, "
                f"{Loan.objects.count()} qarz, "
                f"{Review.objects.count()} sharh, "
                f"{Favorite.objects.count()} sevimli, "
                f"{Reservation.objects.count()} band qilish."
            )
        )
