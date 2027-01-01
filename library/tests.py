import datetime
import io
import tempfile

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from .models import (
    DAILY_FINE_AMOUNT,
    MAX_ACTIVE_LOANS,
    RENEWAL_DAYS,
    Author,
    Book,
    Favorite,
    Genre,
    Loan,
    Notification,
    Profile,
    Reservation,
    Review,
)

User = get_user_model()


class LibraryModelsTest(TestCase):
    def setUp(self):
        self.reader = User.objects.create_user(username='reader1', password='password123')
        self.reader2 = User.objects.create_user(username='reader2', password='password123')
        self.librarian = User.objects.create_user(
            username='librarian1',
            password='password123',
            is_staff=True,
        )
        self.author = Author.objects.create(first_name='Abdulla', last_name='Qodiriy')
        self.genre = Genre.objects.create(name='Tarixiy roman')
        self.book = Book.objects.create(
            title="O'tkan kunlar",
            author=self.author,
            isbn='9789943000001',
            published_year=1926,
            total_copies=2,
            available_copies=2,
        )
        self.book.genres.add(self.genre)

    def test_slug_generation_and_string_representations(self):
        self.assertEqual(str(self.author), 'Abdulla Qodiriy')
        self.assertEqual(self.genre.slug, 'tarixiy-roman')
        self.assertEqual(self.book.slug, 'otkan-kunlar')
        self.assertTrue(self.book.is_available)

    def test_borrow_and_return_updates_available_copies(self):
        loan = Loan.borrow(book=self.book, reader=self.reader, librarian=self.librarian)
        self.book.refresh_from_db()
        self.assertEqual(self.book.available_copies, 1)
        self.assertEqual(loan.status, Loan.Status.BORROWED)
        self.assertTrue(loan.is_active)

        loan.return_book()
        self.book.refresh_from_db()
        self.assertEqual(self.book.available_copies, 2)
        self.assertEqual(loan.status, Loan.Status.RETURNED)
        self.assertIsNotNone(loan.returned_at)
        self.assertFalse(loan.is_active)

    def test_cannot_borrow_when_no_available_copies(self):
        single_copy_book = Book.objects.create(
            title='Mehrobdan chayon',
            author=self.author,
            isbn='9789943000002',
            total_copies=1,
            available_copies=1,
        )
        Loan.borrow(book=single_copy_book, reader=self.reader)
        single_copy_book.refresh_from_db()
        self.assertEqual(single_copy_book.available_copies, 0)

        with self.assertRaises(ValidationError):
            Loan.borrow(book=single_copy_book, reader=self.reader2)

    def test_reader_cannot_borrow_same_book_twice_simultaneously(self):
        loan = Loan.borrow(book=self.book, reader=self.reader)
        with self.assertRaises(ValidationError):
            Loan.borrow(book=self.book, reader=self.reader)

        loan.return_book()
        second_loan = Loan.borrow(book=self.book, reader=self.reader)
        self.assertTrue(second_loan.is_active)

    def test_overdue_detection(self):
        past_borrowed = timezone.now() - datetime.timedelta(days=20)
        past_due = timezone.localdate() - datetime.timedelta(days=5)
        loan = Loan.objects.create(
            book=self.book,
            reader=self.reader,
            borrowed_at=past_borrowed,
            due_date=past_due,
        )
        self.assertTrue(loan.is_overdue)

        loan.return_book()
        self.assertFalse(loan.is_overdue)

    def test_book_available_copies_validation(self):
        invalid_book = Book(
            title='Invalid',
            author=self.author,
            isbn='9789943000003',
            total_copies=1,
            available_copies=3,
        )
        with self.assertRaises(ValidationError):
            invalid_book.full_clean()


class LibraryViewsTest(TestCase):
    def setUp(self):
        self.reader = User.objects.create_user(username='reader', password='password123')
        self.other_reader = User.objects.create_user(
            username='other_reader',
            password='password123',
        )
        self.librarian = User.objects.create_user(
            username='librarian',
            password='password123',
            is_staff=True,
        )
        self.group_librarian = User.objects.create_user(
            username='group_librarian',
            password='password123',
        )
        librarian_group = Group.objects.create(name='Librarian')
        self.group_librarian.groups.add(librarian_group)

        self.author1 = Author.objects.create(first_name='Abdulla', last_name='Qodiriy')
        self.author2 = Author.objects.create(first_name='Chingiz', last_name='Aytmatov')

        self.genre_history = Genre.objects.create(name='Tarixiy')
        self.genre_drama = Genre.objects.create(name='Drama')

        self.book1 = Book.objects.create(
            title="O'tkan kunlar",
            author=self.author1,
            isbn='9780000000001',
            published_year=1926,
            total_copies=2,
            available_copies=2,
        )
        self.book1.genres.add(self.genre_history)

        self.book2 = Book.objects.create(
            title='Jamila',
            author=self.author2,
            isbn='9780000000002',
            published_year=1958,
            total_copies=1,
            available_copies=0,
        )
        self.book2.genres.add(self.genre_drama)

    def test_auth_pages_render_and_register_creates_user(self):
        login_resp = self.client.get(reverse('login'))
        self.assertEqual(login_resp.status_code, 200)
        self.assertContains(login_resp, 'Tizimga kirish')

        reg_url = reverse('library:register')
        self.assertEqual(self.client.get(reg_url).status_code, 200)

        resp = self.client.post(
            reg_url,
            {
                'username': 'new_reader',
                'first_name': 'Ali',
                'last_name': 'Valiyev',
                'email': 'ali@example.com',
                'password1': 'StrongPass123!',
                'password2': 'StrongPass123!',
            },
        )
        self.assertRedirects(resp, reverse('login'))
        self.assertTrue(User.objects.filter(username='new_reader').exists())

    def test_book_list_search_and_filters(self):
        url = reverse('library:book_list')

        response = self.client.get(url, {'q': 'Jamila'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context['books']), [self.book2])
        self.assertContains(response, 'Jamila')

        response = self.client.get(url, {'q': 'Qodiriy'})
        self.assertEqual(list(response.context['books']), [self.book1])

        response = self.client.get(url, {'q': 'Drama'})
        self.assertEqual(list(response.context['books']), [self.book2])

        response = self.client.get(url, {'genre': self.genre_history.slug})
        self.assertEqual(list(response.context['books']), [self.book1])

        response = self.client.get(url, {'author': self.author2.pk})
        self.assertEqual(list(response.context['books']), [self.book2])

        response = self.client.get(url, {'available': '1'})
        self.assertEqual(list(response.context['books']), [self.book1])

    def test_book_list_pagination(self):
        for i in range(15):
            Book.objects.create(
                title=f'Kitob {i:02d}',
                author=self.author1,
                isbn=f'97800000010{i:02d}',
                total_copies=1,
                available_copies=1,
            )

        url = reverse('library:book_list')
        page1 = self.client.get(url)
        self.assertEqual(page1.status_code, 200)
        self.assertEqual(len(page1.context['books']), 12)
        self.assertTrue(page1.context['is_paginated'])
        self.assertContains(page1, 'page=2')

        page2 = self.client.get(url, {'page': 2})
        self.assertEqual(page2.status_code, 200)
        self.assertEqual(len(page2.context['books']), 5)

    def test_book_author_and_genre_detail_views(self):
        book_resp = self.client.get(
            reverse('library:book_detail', kwargs={'slug': self.book1.slug})
        )
        self.assertEqual(book_resp.status_code, 200)
        self.assertEqual(book_resp.context['book'], self.book1)

        author_resp = self.client.get(
            reverse('library:author_detail', kwargs={'pk': self.author1.pk})
        )
        self.assertEqual(author_resp.status_code, 200)
        self.assertEqual(list(author_resp.context['books']), [self.book1])

        genre_resp = self.client.get(
            reverse('library:genre_detail', kwargs={'slug': self.genre_drama.slug})
        )
        self.assertEqual(genre_resp.status_code, 200)
        self.assertEqual(list(genre_resp.context['books']), [self.book2])

    def test_borrow_book_flow_and_constraints(self):
        borrow_url = reverse('library:borrow_book', kwargs={'slug': self.book1.slug})

        resp = self.client.post(borrow_url)
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/accounts/login/', resp.url)

        self.client.force_login(self.reader)

        resp = self.client.post(borrow_url)
        self.assertRedirects(resp, reverse('library:my_loans'))
        self.book1.refresh_from_db()
        self.assertEqual(self.book1.available_copies, 1)
        self.assertEqual(Loan.objects.filter(reader=self.reader, book=self.book1).count(), 1)

        resp = self.client.post(borrow_url)
        self.assertRedirects(resp, reverse('library:book_detail', kwargs={'slug': self.book1.slug}))
        self.book1.refresh_from_db()
        self.assertEqual(self.book1.available_copies, 1)

        resp = self.client.post(
            reverse('library:borrow_book', kwargs={'slug': self.book2.slug})
        )
        self.assertRedirects(resp, reverse('library:book_detail', kwargs={'slug': self.book2.slug}))
        self.assertFalse(Loan.objects.filter(reader=self.reader, book=self.book2).exists())

        extra_books = []
        for idx in range(3):
            b = Book.objects.create(
                title=f'Extra {idx}',
                author=self.author1,
                isbn=f'978000000200{idx}',
                total_copies=2,
                available_copies=2,
            )
            extra_books.append(b)

        for b in extra_books[:2]:
            self.client.post(reverse('library:borrow_book', kwargs={'slug': b.slug}))

        self.assertEqual(
            Loan.objects.filter(reader=self.reader, returned_at__isnull=True).count(),
            MAX_ACTIVE_LOANS,
        )

        fourth = extra_books[2]
        resp = self.client.post(reverse('library:borrow_book', kwargs={'slug': fourth.slug}))
        self.assertRedirects(resp, reverse('library:book_detail', kwargs={'slug': fourth.slug}))
        fourth.refresh_from_db()
        self.assertEqual(fourth.available_copies, 2)
        self.assertEqual(
            Loan.objects.filter(reader=self.reader, returned_at__isnull=True).count(),
            MAX_ACTIVE_LOANS,
        )

    def test_return_loan_librarian_only(self):
        loan = Loan.borrow(book=self.book1, reader=self.reader)
        self.book1.refresh_from_db()
        self.assertEqual(self.book1.available_copies, 1)

        return_url = reverse('library:return_loan', kwargs={'pk': loan.pk})

        self.client.force_login(self.reader)
        resp = self.client.post(return_url)
        self.assertEqual(resp.status_code, 403)

        self.client.force_login(self.group_librarian)
        resp = self.client.post(return_url)
        self.assertRedirects(resp, reverse('library:active_loans'))

        loan.refresh_from_db()
        self.book1.refresh_from_db()
        self.assertEqual(loan.status, Loan.Status.RETURNED)
        self.assertIsNotNone(loan.returned_at)
        self.assertEqual(loan.librarian, self.group_librarian)
        self.assertEqual(self.book1.available_copies, 2)

    def test_overdue_and_active_loans_views_librarian_only(self):
        overdue_loan = Loan.objects.create(
            book=self.book1,
            reader=self.reader,
            borrowed_at=timezone.now() - datetime.timedelta(days=20),
            due_date=timezone.localdate() - datetime.timedelta(days=3),
        )
        Loan.objects.create(
            book=self.book1,
            reader=self.other_reader,
            due_date=timezone.localdate() + datetime.timedelta(days=5),
        )

        overdue_url = reverse('library:overdue_loans')
        active_url = reverse('library:active_loans')

        self.client.force_login(self.reader)
        self.assertEqual(self.client.get(overdue_url).status_code, 403)
        self.assertEqual(self.client.get(active_url).status_code, 403)

        self.client.force_login(self.librarian)
        resp = self.client.get(overdue_url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(list(resp.context['loans']), [overdue_loan])

        active_resp = self.client.get(active_url)
        self.assertEqual(active_resp.status_code, 200)
        self.assertEqual(len(active_resp.context['loans']), 2)

    def test_my_loans_view(self):
        active = Loan.objects.create(
            book=self.book1,
            reader=self.reader,
            due_date=timezone.localdate() + datetime.timedelta(days=7),
        )
        returned = Loan.objects.create(
            book=self.book2,
            reader=self.reader,
            returned_at=timezone.now(),
            status=Loan.Status.RETURNED,
        )
        Loan.objects.create(book=self.book1, reader=self.other_reader)

        self.client.force_login(self.reader)
        resp = self.client.get(reverse('library:my_loans'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(list(resp.context['active_loans']), [active])
        self.assertEqual(list(resp.context['returned_loans']), [returned])
        self.assertEqual(resp.context['active_loans_count'], 1)
        self.assertEqual(resp.context['remaining_borrow_limit'], 2)

    def test_book_create_update_delete_librarian_only(self):
        create_url = reverse('library:book_create')
        update_url = reverse('library:book_update', kwargs={'slug': self.book1.slug})
        delete_url = reverse('library:book_delete', kwargs={'slug': self.book1.slug})

        self.client.force_login(self.reader)
        self.assertEqual(self.client.get(create_url).status_code, 403)
        self.assertEqual(self.client.get(update_url).status_code, 403)
        self.assertEqual(self.client.get(delete_url).status_code, 403)

        self.client.force_login(self.librarian)
        self.assertEqual(self.client.get(create_url).status_code, 200)
        self.assertEqual(self.client.get(update_url).status_code, 200)
        self.assertEqual(self.client.get(delete_url).status_code, 200)

        resp = self.client.post(
            create_url,
            {
                'title': 'Mehrobdan chayon',
                'author': self.author1.pk,
                'genres': [self.genre_history.pk],
                'isbn': '9780000009999',
                'description': 'Roman',
                'published_year': 1929,
                'total_copies': 3,
                'available_copies': 3,
            },
        )
        created = Book.objects.get(isbn='9780000009999')
        self.assertRedirects(resp, created.get_absolute_url())

        resp = self.client.post(
            update_url,
            {
                'title': "O'tkan kunlar (Yangi nashr)",
                'author': self.author1.pk,
                'genres': [self.genre_history.pk],
                'isbn': self.book1.isbn,
                'description': 'Yangilangan tavsif',
                'published_year': 1926,
                'total_copies': 4,
                'available_copies': 4,
            },
        )
        self.book1.refresh_from_db()
        self.assertEqual(self.book1.title, "O'tkan kunlar (Yangi nashr)")
        self.assertEqual(self.book1.total_copies, 4)
        self.assertRedirects(resp, self.book1.get_absolute_url())

    def test_profile_view_stats_for_reader_and_librarian(self):
        profile_url = reverse('library:profile')

        # Unauthenticated redirects to login
        resp = self.client.get(profile_url)
        self.assertEqual(resp.status_code, 302)

        # Create loans for reader: 1 active overdue, 1 returned on time
        Loan.objects.create(
            book=self.book1,
            reader=self.reader,
            librarian=self.librarian,
            borrowed_at=timezone.now() - datetime.timedelta(days=20),
            due_date=timezone.localdate() - datetime.timedelta(days=4),
        )
        Loan.objects.create(
            book=self.book2,
            reader=self.reader,
            librarian=self.librarian,
            borrowed_at=timezone.now() - datetime.timedelta(days=10),
            due_date=timezone.localdate() + datetime.timedelta(days=4),
            returned_at=timezone.now() - datetime.timedelta(days=2),
            status=Loan.Status.RETURNED,
        )

        self.client.force_login(self.reader)
        resp = self.client.get(profile_url)
        self.assertEqual(resp.status_code, 200)
        stats = resp.context['stats']
        self.assertEqual(stats['total_loans_count'], 2)
        self.assertEqual(stats['active_loans_count'], 1)
        self.assertEqual(stats['returned_loans_count'], 1)
        self.assertEqual(stats['on_time_returned_count'], 1)
        self.assertEqual(stats['overdue_loans_count'], 1)
        self.assertEqual(stats['remaining_borrow_limit'], 2)

        # Librarian sees librarian stats too
        self.client.force_login(self.librarian)
        lib_resp = self.client.get(profile_url)
        self.assertEqual(lib_resp.status_code, 200)
        self.assertEqual(lib_resp.context['stats']['managed_loans_count'], 2)
        self.assertEqual(lib_resp.context['stats']['library_total_books'], 2)

    def test_profile_edit_and_avatar_upload(self):
        edit_url = reverse('library:profile_edit')
        self.client.force_login(self.reader)

        self.assertEqual(self.client.get(edit_url).status_code, 200)

        buffer = io.BytesIO()
        Image.new('RGB', (40, 40), color='blue').save(buffer, format='PNG')
        avatar_file = SimpleUploadedFile(
            'avatar.png',
            buffer.getvalue(),
            content_type='image/png',
        )

        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                resp = self.client.post(
                    edit_url,
                    {
                        'first_name': 'Sardor',
                        'last_name': 'Karimov',
                        'email': 'sardor@example.com',
                        'phone': '+998 90 555 44 33',
                        'address': 'Toshkent',
                        'bio': 'Kitobxon',
                        'avatar': avatar_file,
                    },
                )
                self.assertRedirects(resp, reverse('library:profile'))

                self.reader.refresh_from_db()
                profile = Profile.objects.get(user=self.reader)
                self.assertEqual(self.reader.first_name, 'Sardor')
                self.assertEqual(self.reader.last_name, 'Karimov')
                self.assertEqual(self.reader.email, 'sardor@example.com')
                self.assertEqual(profile.phone, '+998 90 555 44 33')
                self.assertEqual(profile.address, 'Toshkent')
                self.assertEqual(profile.bio, 'Kitobxon')
                self.assertTrue(bool(profile.avatar.name))

    def test_language_switching_uz_en_ru(self):
        catalog_url = reverse('library:book_list')
        set_lang_url = reverse('set_language')

        # Default Uzbek
        uz_resp = self.client.get(catalog_url)
        self.assertContains(uz_resp, 'Kitoblar katalogi')
        self.assertContains(uz_resp, 'lang="uz"')

        # Switch to English
        resp = self.client.post(set_lang_url, {'language': 'en', 'next': catalog_url})
        self.assertRedirects(resp, catalog_url)
        en_resp = self.client.get(catalog_url)
        self.assertContains(en_resp, 'Book Catalog')
        self.assertContains(en_resp, 'lang="en"')

        # Switch to Russian
        resp = self.client.post(set_lang_url, {'language': 'ru', 'next': catalog_url})
        self.assertRedirects(resp, catalog_url)
        ru_resp = self.client.get(catalog_url)
        self.assertContains(ru_resp, 'Каталог книг')
        self.assertContains(ru_resp, 'lang="ru"')

        # Switch back to Uzbek
        resp = self.client.post(set_lang_url, {'language': 'uz', 'next': catalog_url})
        self.assertRedirects(resp, catalog_url)
        uz_again = self.client.get(catalog_url)
        self.assertContains(uz_again, 'Kitoblar katalogi')
        self.assertContains(uz_again, 'lang="uz"')

    def test_book_cover_upload(self):
        self.client.force_login(self.librarian)
        buffer = io.BytesIO()
        Image.new('RGB', (80, 120), color='navy').save(buffer, format='PNG')
        cover_file = SimpleUploadedFile(
            'cover.png',
            buffer.getvalue(),
            content_type='image/png',
        )

        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                resp = self.client.post(
                    reverse('library:book_create'),
                    {
                        'title': 'Muqovali kitob',
                        'author': self.author1.pk,
                        'genres': [self.genre_history.pk],
                        'isbn': '9780000099991',
                        'description': 'Muqovali',
                        'published_year': 2025,
                        'total_copies': 2,
                        'available_copies': 2,
                        'cover': cover_file,
                    },
                )
                created = Book.objects.get(isbn='9780000099991')
                self.assertRedirects(resp, created.get_absolute_url())
                self.assertTrue(bool(created.cover.name))

    def test_loan_renewal_and_limits(self):
        loan = Loan.borrow(book=self.book1, reader=self.reader)
        original_due = loan.due_date

        self.client.force_login(self.reader)
        renew_url = reverse('library:renew_loan', kwargs={'pk': loan.pk})

        # 1st renewal succeeds (+7 days)
        resp = self.client.post(renew_url)
        self.assertRedirects(resp, reverse('library:my_loans'))
        loan.refresh_from_db()
        self.assertEqual(loan.due_date, original_due + datetime.timedelta(days=RENEWAL_DAYS))
        self.assertEqual(loan.renewed_count, 1)

        # 2nd renewal is blocked (MAX_RENEWALS = 1)
        self.client.post(renew_url)
        loan.refresh_from_db()
        self.assertEqual(loan.due_date, original_due + datetime.timedelta(days=RENEWAL_DAYS))
        self.assertEqual(loan.renewed_count, 1)

        # Overdue loan cannot be renewed
        overdue_loan = Loan.objects.create(
            book=self.book2,
            reader=self.reader,
            borrowed_at=timezone.now() - datetime.timedelta(days=20),
            due_date=timezone.localdate() - datetime.timedelta(days=3),
        )
        self.client.post(reverse('library:renew_loan', kwargs={'pk': overdue_loan.pk}))
        overdue_loan.refresh_from_db()
        self.assertEqual(overdue_loan.renewed_count, 0)

    def test_reservation_queue_and_auto_notify_on_return(self):
        # book2 has 0 available copies -> reader reserves it
        self.client.force_login(self.reader)
        reserve_url = reverse('library:reserve_book', kwargs={'slug': self.book2.slug})
        resp = self.client.post(reserve_url)
        self.assertRedirects(resp, self.book2.get_absolute_url())

        res = Reservation.objects.get(book=self.book2, reader=self.reader)
        self.assertEqual(res.status, Reservation.Status.WAITING)
        self.assertEqual(res.queue_position, 1)

        # Suppose other_reader currently holds book2 and librarian marks it returned
        active_loan = Loan.objects.create(book=self.book2, reader=self.other_reader)
        self.client.force_login(self.librarian)
        self.client.post(reverse('library:return_loan', kwargs={'pk': active_loan.pk}))

        res.refresh_from_db()
        self.assertEqual(res.status, Reservation.Status.NOTIFIED)
        self.assertIsNotNone(res.notified_at)

        # Reader borrows book2 -> reservation becomes FULFILLED
        self.client.force_login(self.reader)
        self.client.post(reverse('library:borrow_book', kwargs={'slug': self.book2.slug}))
        res.refresh_from_db()
        self.assertEqual(res.status, Reservation.Status.FULFILLED)

    def test_reviews_and_average_rating(self):
        review_url = reverse('library:book_review', kwargs={'slug': self.book1.slug})

        self.client.force_login(self.reader)
        self.client.post(review_url, {'rating': 5, 'comment': 'Ajoyib!'})
        self.client.force_login(self.other_reader)
        self.client.post(review_url, {'rating': 4, 'comment': 'Yaxshi.'})

        self.assertEqual(self.book1.reviews_count, 2)
        self.assertEqual(self.book1.average_rating, 4.5)

        # Updating own review replaces rather than duplicates
        self.client.post(review_url, {'rating': 5, 'comment': 'Juda yaxshi!'})
        self.assertEqual(self.book1.reviews_count, 2)
        self.assertEqual(self.book1.average_rating, 5.0)

        # Delete own review
        review = Review.objects.get(book=self.book1, reader=self.other_reader)
        self.client.post(reverse('library:review_delete', kwargs={'pk': review.pk}))
        self.assertEqual(self.book1.reviews_count, 1)

    def test_favorites_toggle_and_list(self):
        self.client.force_login(self.reader)
        toggle_url = reverse('library:toggle_favorite', kwargs={'slug': self.book1.slug})

        # Add favorite
        self.client.post(toggle_url)
        self.assertTrue(Favorite.objects.filter(book=self.book1, reader=self.reader).exists())

        fav_resp = self.client.get(reverse('library:favorites'))
        self.assertEqual(fav_resp.status_code, 200)
        self.assertEqual(len(fav_resp.context['favorites']), 1)

        # Toggle again removes favorite
        self.client.post(toggle_url)
        self.assertFalse(Favorite.objects.filter(book=self.book1, reader=self.reader).exists())

    def test_overdue_fine_calculation_and_mark_paid(self):
        loan = Loan.objects.create(
            book=self.book1,
            reader=self.reader,
            borrowed_at=timezone.now() - datetime.timedelta(days=20),
            due_date=timezone.localdate() - datetime.timedelta(days=5),
        )
        self.assertEqual(loan.overdue_days, 5)
        self.assertEqual(loan.fine_amount, 5 * DAILY_FINE_AMOUNT)
        self.assertFalse(loan.fine_paid)

        paid_url = reverse('library:mark_fine_paid', kwargs={'pk': loan.pk})

        # Reader forbidden
        self.client.force_login(self.reader)
        self.assertEqual(self.client.post(paid_url).status_code, 403)

        # Librarian marks fine paid
        self.client.force_login(self.librarian)
        self.client.post(paid_url)
        loan.refresh_from_db()
        self.assertTrue(loan.fine_paid)

    def test_librarian_dashboard_permissions_and_analytics(self):
        dashboard_url = reverse('library:librarian_dashboard')

        # Reader forbidden
        self.client.force_login(self.reader)
        self.assertEqual(self.client.get(dashboard_url).status_code, 403)

        Loan.objects.create(
            book=self.book1,
            reader=self.reader,
            due_date=timezone.localdate() + datetime.timedelta(days=2),
        )
        Loan.objects.create(
            book=self.book2,
            reader=self.other_reader,
            borrowed_at=timezone.now() - datetime.timedelta(days=20),
            due_date=timezone.localdate() - datetime.timedelta(days=4),
        )

        self.client.force_login(self.librarian)
        resp = self.client.get(dashboard_url)
        self.assertEqual(resp.status_code, 200)
        kpi = resp.context['kpi']
        self.assertEqual(kpi['total_books'], 2)
        self.assertEqual(kpi['active_loans_count'], 2)
        self.assertEqual(kpi['overdue_loans_count'], 1)
        self.assertEqual(kpi['due_soon_count'], 1)
        self.assertEqual(kpi['total_unpaid_fines'], 4 * DAILY_FINE_AMOUNT)
        self.assertTrue(len(resp.context['top_books']) >= 1)
        self.assertTrue(len(resp.context['top_readers']) >= 1)

    def test_author_crud_librarian_only(self):
        list_url = reverse('library:author_manage_list')
        create_url = reverse('library:author_create')

        self.client.force_login(self.reader)
        self.assertEqual(self.client.get(list_url).status_code, 403)
        self.assertEqual(self.client.get(create_url).status_code, 403)

        self.client.force_login(self.librarian)
        self.assertEqual(self.client.get(list_url).status_code, 200)

        # Create author
        resp = self.client.post(
            create_url,
            {
                'first_name': 'Erkin',
                'last_name': 'Vohidov',
                'birth_date': '1936-12-28',
                'death_date': '2016-05-30',
                'bio': 'Shoir',
            },
        )
        self.assertRedirects(resp, list_url)
        author = Author.objects.get(first_name='Erkin', last_name='Vohidov')

        # Update author
        resp = self.client.post(
            reverse('library:author_update', kwargs={'pk': author.pk}),
            {
                'first_name': 'Erkin',
                'last_name': 'Vohidov',
                'birth_date': '1936-12-28',
                'death_date': '2016-05-30',
                'bio': "O'zbekiston Qahramoni",
            },
        )
        self.assertRedirects(resp, list_url)
        author.refresh_from_db()
        self.assertEqual(author.bio, "O'zbekiston Qahramoni")

        # Delete author without books succeeds
        resp = self.client.post(
            reverse('library:author_delete', kwargs={'pk': author.pk})
        )
        self.assertRedirects(resp, list_url)
        self.assertFalse(Author.objects.filter(pk=author.pk).exists())

        # Delete author with books is blocked gracefully (ProtectedError)
        resp = self.client.post(
            reverse('library:author_delete', kwargs={'pk': self.author1.pk})
        )
        self.assertRedirects(resp, list_url)
        self.assertTrue(Author.objects.filter(pk=self.author1.pk).exists())

    def test_genre_crud_librarian_only(self):
        list_url = reverse('library:genre_manage_list')
        create_url = reverse('library:genre_create')

        self.client.force_login(self.reader)
        self.assertEqual(self.client.get(list_url).status_code, 403)
        self.assertEqual(self.client.get(create_url).status_code, 403)

        self.client.force_login(self.librarian)
        resp = self.client.post(
            create_url,
            {'name': 'Detektiv', 'description': 'Sarguzasht va detektiv asarlar'},
        )
        self.assertRedirects(resp, list_url)
        genre = Genre.objects.get(name='Detektiv')

        resp = self.client.post(
            reverse('library:genre_update', kwargs={'slug': genre.slug}),
            {'name': 'Detektiv va triller', 'description': 'Yangilangan'},
        )
        self.assertRedirects(resp, list_url)
        genre.refresh_from_db()
        self.assertEqual(genre.name, 'Detektiv va triller')

        resp = self.client.post(
            reverse('library:genre_delete', kwargs={'slug': genre.slug})
        )
        self.assertRedirects(resp, list_url)
        self.assertFalse(Genre.objects.filter(pk=genre.pk).exists())

    def test_export_loans_csv_librarian_only(self):
        export_url = reverse('library:export_loans_csv')

        Loan.objects.create(
            book=self.book1,
            reader=self.reader,
            due_date=timezone.localdate() + datetime.timedelta(days=5),
        )
        Loan.objects.create(
            book=self.book2,
            reader=self.other_reader,
            borrowed_at=timezone.now() - datetime.timedelta(days=20),
            due_date=timezone.localdate() - datetime.timedelta(days=4),
        )

        # Reader forbidden
        self.client.force_login(self.reader)
        self.assertEqual(self.client.get(export_url).status_code, 403)

        # Librarian exports active & overdue CSV
        self.client.force_login(self.librarian)
        active_resp = self.client.get(export_url, {'scope': 'active'})
        self.assertEqual(active_resp.status_code, 200)
        self.assertIn('text/csv', active_resp['Content-Type'])
        self.assertIn('attachment; filename="loans_active_', active_resp['Content-Disposition'])
        csv_text = active_resp.content.decode('utf-8-sig')
        self.assertIn("O'tkan kunlar", csv_text)
        self.assertIn('Jamila', csv_text)

        overdue_resp = self.client.get(export_url, {'scope': 'overdue'})
        self.assertEqual(overdue_resp.status_code, 200)
        overdue_text = overdue_resp.content.decode('utf-8-sig')
        self.assertIn('Jamila', overdue_text)
        self.assertNotIn("O'tkan kunlar", overdue_text)

    def test_book_list_sorting(self):
        url = reverse('library:book_list')

        # Reverse alphabetical (-title): O'tkan kunlar before Jamila
        resp = self.client.get(url, {'sort': '-title'})
        self.assertEqual(list(resp.context['books']), [self.book1, self.book2])

        # Published year descending (1958 before 1926)
        resp = self.client.get(url, {'sort': 'year_desc'})
        self.assertEqual(list(resp.context['books']), [self.book2, self.book1])

        # Popularity (book2 has 1 loan, book1 has 0)
        Loan.objects.create(book=self.book2, reader=self.reader)
        resp = self.client.get(url, {'sort': 'popular'})
        self.assertEqual(list(resp.context['books']), [self.book2, self.book1])

        # Highest rating (book1 rated 5, book2 rated 3)
        Review.objects.create(book=self.book1, reader=self.reader, rating=5)
        Review.objects.create(book=self.book2, reader=self.reader, rating=3)
        resp = self.client.get(url, {'sort': 'rating'})
        self.assertEqual(list(resp.context['books']), [self.book1, self.book2])

    def test_password_change_from_profile(self):
        pwd_url = reverse('library:password_change')

        # Unauthenticated redirects to login
        self.assertEqual(self.client.get(pwd_url).status_code, 302)

        self.client.force_login(self.reader)
        self.assertEqual(self.client.get(pwd_url).status_code, 200)

        resp = self.client.post(
            pwd_url,
            {
                'old_password': 'password123',
                'new_password1': 'NewStrongPass456!',
                'new_password2': 'NewStrongPass456!',
            },
        )
        self.assertRedirects(resp, reverse('library:profile'))
        self.reader.refresh_from_db()
        self.assertTrue(self.reader.check_password('NewStrongPass456!'))

    def test_notifications_and_send_loan_reminders_command(self):
        # Create 1 due-soon loan and 1 overdue loan
        due_soon = Loan.objects.create(
            book=self.book1,
            reader=self.reader,
            due_date=timezone.localdate() + datetime.timedelta(days=1),
        )
        overdue = Loan.objects.create(
            book=self.book2,
            reader=self.other_reader,
            borrowed_at=timezone.now() - datetime.timedelta(days=20),
            due_date=timezone.localdate() - datetime.timedelta(days=4),
            status=Loan.Status.BORROWED,
        )

        out = io.StringIO()
        call_command('send_loan_reminders', days=2, stdout=out)

        overdue.refresh_from_db()
        self.assertEqual(overdue.status, Loan.Status.OVERDUE)
        self.assertEqual(Notification.objects.filter(user=self.reader).count(), 1)
        self.assertEqual(Notification.objects.filter(user=self.other_reader).count(), 1)

        # Running a second time on the same day does not duplicate notifications
        call_command('send_loan_reminders', days=2, stdout=io.StringIO())
        self.assertEqual(Notification.objects.filter(user=self.reader).count(), 1)

        # Reader views notifications page and marks all read
        self.client.force_login(self.reader)
        resp = self.client.get(reverse('library:notifications'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context['unread_notifications_count'], 1)

        self.client.post(reverse('library:notification_read_all'))
        self.assertEqual(
            Notification.objects.filter(user=self.reader, is_read=False).count(),
            0,
        )
        self.assertIsNotNone(due_soon.pk)

    def test_rest_api_endpoints(self):
        # Public read access to books list & detail
        list_resp = self.client.get('/api/books/', {'q': 'Jamila'})
        self.assertEqual(list_resp.status_code, 200)
        data = list_resp.json()
        self.assertEqual(data['count'], 1)
        self.assertEqual(data['results'][0]['title'], 'Jamila')

        # Reader cannot create a book via API (403)
        self.client.force_login(self.reader)
        forbidden = self.client.post(
            '/api/books/',
            {
                'title': 'Unauthorized Book',
                'author': self.author1.pk,
                'isbn': '9780000077771',
                'total_copies': 1,
                'available_copies': 1,
            },
            content_type='application/json',
        )
        self.assertEqual(forbidden.status_code, 403)

        # Reader borrows book1 via API
        borrow_resp = self.client.post(f'/api/books/{self.book1.slug}/borrow/')
        self.assertEqual(borrow_resp.status_code, 201)
        loan_id = borrow_resp.json()['id']
        self.book1.refresh_from_db()
        self.assertEqual(self.book1.available_copies, 1)

        # Reader renews own loan via API
        renew_resp = self.client.post(f'/api/loans/{loan_id}/renew/')
        self.assertEqual(renew_resp.status_code, 200)
        self.assertEqual(renew_resp.json()['renewed_count'], 1)

        # Reader views own profile via API
        profile_resp = self.client.get('/api/profile/')
        self.assertEqual(profile_resp.status_code, 200)
        self.assertEqual(profile_resp.json()['username'], 'reader')
        self.assertEqual(profile_resp.json()['stats']['active_loans'], 1)

        # Librarian marks loan returned via API
        self.client.force_login(self.librarian)
        ret_resp = self.client.post(f'/api/loans/{loan_id}/return/')
        self.assertEqual(ret_resp.status_code, 200)
        self.assertEqual(ret_resp.json()['status'], 'returned')
        self.book1.refresh_from_db()
        self.assertEqual(self.book1.available_copies, 2)
