import csv
import datetime

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib.auth.views import PasswordChangeView
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count, F, ProtectedError, Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    TemplateView,
    UpdateView,
)

from .forms import (
    AuthorForm,
    BookForm,
    GenreForm,
    ProfileUpdateForm,
    RegisterForm,
    ReviewForm,
    UserUpdateForm,
)
from .models import (
    DAILY_FINE_AMOUNT,
    MAX_ACTIVE_LOANS,
    MAX_RENEWALS,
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


def is_librarian(user):
    """Foydalanuvchi kutubxonachi ekanligini tekshiradi."""
    return user.is_authenticated and (
        user.is_staff
        or user.is_superuser
        or user.groups.filter(name='Librarian').exists()
    )


class RegisterView(CreateView):
    """Yangi o'quvchi ro'yxatdan o'tishi."""

    form_class = RegisterForm
    template_name = 'registration/register.html'
    success_url = reverse_lazy('login')

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect('library:book_list')
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            _("Ro'yxatdan muvaffaqiyatli o'tdingiz! Endi tizimga kiring."),
        )
        return response



class LibrarianRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Faqat tizimga kirgan kutubxonachilarga ruxsat beradi."""

    def test_func(self):
        return is_librarian(self.request.user)

    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            return super().handle_no_permission()
        raise PermissionDenied(_("Bu sahifa faqat kutubxonachilar uchun ruxsat etilgan."))


class BookListView(ListView):
    """Kitoblar katalogi: qidiruv (Q), filtr va sahifalash (pagination)."""

    model = Book
    template_name = 'library/book_list.html'
    context_object_name = 'books'
    paginate_by = 12

    def get_queryset(self):
        queryset = (
            Book.objects.select_related('author')
            .prefetch_related('genres')
            .annotate(
                avg_rating=Avg('reviews__rating'),
                review_count=Count('reviews', distinct=True),
                loan_count=Count('loans', distinct=True),
            )
        )

        query = self.request.GET.get('q', '').strip()
        genre_slug = self.request.GET.get('genre', '').strip()
        author_id = self.request.GET.get('author', '').strip()
        available = self.request.GET.get('available', '').strip()
        sort_by = self.request.GET.get('sort', 'title').strip()

        if query:
            queryset = queryset.filter(
                Q(title__icontains=query)
                | Q(author__first_name__icontains=query)
                | Q(author__last_name__icontains=query)
                | Q(genres__name__icontains=query)
                | Q(isbn__icontains=query)
            ).distinct()

        if genre_slug:
            queryset = queryset.filter(genres__slug=genre_slug).distinct()

        if author_id.isdigit():
            queryset = queryset.filter(author_id=int(author_id))

        if available in {'1', 'true', 'yes', 'on'}:
            queryset = queryset.filter(available_copies__gt=0)

        sort_map = {
            'title': ('title',),
            '-title': ('-title',),
            'newest': ('-created_at', 'title'),
            'year_desc': (F('published_year').desc(nulls_last=True), 'title'),
            'year_asc': (F('published_year').asc(nulls_last=True), 'title'),
            'popular': ('-loan_count', 'title'),
            'rating': (F('avg_rating').desc(nulls_last=True), '-review_count', 'title'),
        }
        ordering = sort_map.get(sort_by, ('title',))
        return queryset.order_by(*ordering)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['authors'] = Author.objects.all()
        context['genres'] = Genre.objects.all()
        context['search_query'] = self.request.GET.get('q', '').strip()
        context['selected_genre'] = self.request.GET.get('genre', '').strip()
        context['selected_author'] = self.request.GET.get('author', '').strip()
        context['selected_sort'] = self.request.GET.get('sort', 'title').strip()
        context['only_available'] = self.request.GET.get('available', '').strip() in {
            '1',
            'true',
            'yes',
            'on',
        }
        context['is_librarian'] = is_librarian(self.request.user)
        if self.request.user.is_authenticated:
            context['favorite_book_ids'] = set(
                Favorite.objects.filter(reader=self.request.user).values_list(
                    'book_id',
                    flat=True,
                )
            )
        else:
            context['favorite_book_ids'] = set()
        return context


class BookDetailView(DetailView):
    """Kitob tafsiloti sahifasi."""

    model = Book
    template_name = 'library/book_detail.html'
    context_object_name = 'book'
    slug_field = 'slug'
    slug_url_kwarg = 'slug'

    def get_queryset(self):
        return (
            Book.objects.select_related('author')
            .prefetch_related('genres')
            .annotate(
                avg_rating=Avg('reviews__rating'),
                review_count=Count('reviews', distinct=True),
            )
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        book = self.object

        active_loan = None
        active_loans_count = 0
        can_borrow = False
        is_favorite = False
        user_reservation = None
        user_review = None

        if user.is_authenticated:
            user_active_loans = Loan.objects.filter(
                reader=user,
                returned_at__isnull=True,
            )
            active_loans_count = user_active_loans.count()
            active_loan = user_active_loans.filter(book=book).first()
            can_borrow = (
                book.is_available
                and active_loan is None
                and active_loans_count < MAX_ACTIVE_LOANS
            )
            is_favorite = Favorite.objects.filter(book=book, reader=user).exists()
            user_reservation = Reservation.objects.filter(
                book=book,
                reader=user,
                status__in=[Reservation.Status.WAITING, Reservation.Status.NOTIFIED],
            ).first()
            user_review = Review.objects.filter(book=book, reader=user).first()

        user_is_librarian = is_librarian(user)
        context['active_loan'] = active_loan
        context['active_loans_count'] = active_loans_count
        context['max_active_loans'] = MAX_ACTIVE_LOANS
        context['can_borrow'] = can_borrow
        context['is_favorite'] = is_favorite
        context['user_reservation'] = user_reservation
        context['can_reserve'] = (
            user.is_authenticated
            and not book.is_available
            and active_loan is None
            and user_reservation is None
        )
        context['waiting_reservations_count'] = book.reservations.filter(
            status=Reservation.Status.WAITING
        ).count()
        context['reviews'] = book.reviews.select_related('reader').all()
        context['user_review'] = user_review
        context['review_form'] = ReviewForm(instance=user_review) if user.is_authenticated else None
        context['is_librarian'] = user_is_librarian
        if user_is_librarian:
            context['active_book_loans'] = (
                book.loans.filter(returned_at__isnull=True)
                .select_related('reader', 'librarian')
                .order_by('due_date')
            )
            context['book_reservations'] = (
                book.reservations.filter(
                    status__in=[Reservation.Status.WAITING, Reservation.Status.NOTIFIED]
                )
                .select_related('reader')
                .order_by('created_at')
            )
        return context


class AuthorDetailView(DetailView):
    """Muallif va uning kitoblari ro'yxati (pagination bilan)."""

    model = Author
    template_name = 'library/author_detail.html'
    context_object_name = 'author'
    paginate_by = 12

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        books_qs = (
            self.object.books.select_related('author')
            .prefetch_related('genres')
            .order_by('title')
        )
        paginator = Paginator(books_qs, self.paginate_by)
        page_obj = paginator.get_page(self.request.GET.get('page'))
        context['page_obj'] = page_obj
        context['books'] = page_obj.object_list
        context['is_librarian'] = is_librarian(self.request.user)
        if self.request.user.is_authenticated:
            context['favorite_book_ids'] = set(
                Favorite.objects.filter(reader=self.request.user).values_list(
                    'book_id',
                    flat=True,
                )
            )
        else:
            context['favorite_book_ids'] = set()
        return context


class GenreDetailView(DetailView):
    """Janr va ushbu janrdagi kitoblar ro'yxati (pagination bilan)."""

    model = Genre
    template_name = 'library/genre_detail.html'
    context_object_name = 'genre'
    slug_field = 'slug'
    slug_url_kwarg = 'slug'
    paginate_by = 12

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        books_qs = (
            self.object.books.select_related('author')
            .prefetch_related('genres')
            .order_by('title')
        )
        paginator = Paginator(books_qs, self.paginate_by)
        page_obj = paginator.get_page(self.request.GET.get('page'))
        context['page_obj'] = page_obj
        context['books'] = page_obj.object_list
        context['is_librarian'] = is_librarian(self.request.user)
        if self.request.user.is_authenticated:
            context['favorite_book_ids'] = set(
                Favorite.objects.filter(reader=self.request.user).values_list(
                    'book_id',
                    flat=True,
                )
            )
        else:
            context['favorite_book_ids'] = set()
        return context


class BorrowBookView(LoginRequiredMixin, View):
    """Tizimga kirgan o'quvchi uchun kitobni qarzga olish (transaction.atomic + F())."""

    http_method_names = ['post']

    def post(self, request, slug):
        book = get_object_or_404(Book, slug=slug)

        try:
            with transaction.atomic():
                active_loans_qs = Loan.objects.filter(
                    reader=request.user,
                    returned_at__isnull=True,
                )

                if active_loans_qs.filter(book=book).exists():
                    messages.warning(
                        request,
                        _("Siz ushbu kitobni allaqachon qarzga olgansiz."),
                    )
                    return redirect('library:book_detail', slug=book.slug)

                if active_loans_qs.count() >= MAX_ACTIVE_LOANS:
                    messages.error(
                        request,
                        _("Siz bir vaqtning o'zida ko'pi bilan %(limit)d ta kitob qarzga olishingiz mumkin.")
                        % {'limit': MAX_ACTIVE_LOANS},
                    )
                    return redirect('library:book_detail', slug=book.slug)

                updated = Book.objects.filter(
                    pk=book.pk,
                    available_copies__gt=0,
                ).update(available_copies=F('available_copies') - 1)

                if not updated:
                    messages.error(
                        request,
                        _("Ushbu kitobdan hozirda bo'sh nusxa qolmagan."),
                    )
                    return redirect('library:book_detail', slug=book.slug)

                Loan.objects.create(book=book, reader=request.user)
                Reservation.objects.filter(
                    book=book,
                    reader=request.user,
                    status__in=[Reservation.Status.WAITING, Reservation.Status.NOTIFIED],
                ).update(status=Reservation.Status.FULFILLED)
        except IntegrityError:
            messages.warning(
                request,
                _("Siz ushbu kitobni allaqachon qarzga olgansiz."),
            )
            return redirect('library:book_detail', slug=book.slug)

        messages.success(
            request,
            _('"%(title)s" kitobi sizga qarzga berildi.') % {'title': book.title},
        )
        return redirect('library:my_loans')


class ReturnLoanView(LibrarianRequiredMixin, View):
    """Kutubxonachi qarzga berilgan kitob qaytarilganini belgilaydi."""

    http_method_names = ['post']

    def post(self, request, pk):
        with transaction.atomic():
            loan = get_object_or_404(
                Loan.objects.select_for_update().select_related('book', 'reader'),
                pk=pk,
            )

            if not loan.is_active:
                messages.info(request, _("Bu qarz allaqachon qaytarilgan."))
            else:
                loan.returned_at = timezone.now()
                loan.status = Loan.Status.RETURNED
                loan.librarian = request.user
                loan.save(update_fields=['returned_at', 'status', 'librarian'])

                Book.objects.filter(
                    pk=loan.book_id,
                    available_copies__lt=F('total_copies'),
                ).update(available_copies=F('available_copies') + 1)

                next_reservation = (
                    Reservation.objects.select_for_update()
                    .select_related('reader')
                    .filter(book_id=loan.book_id, status=Reservation.Status.WAITING)
                    .order_by('created_at')
                    .first()
                )
                if next_reservation is not None:
                    next_reservation.status = Reservation.Status.NOTIFIED
                    next_reservation.notified_at = timezone.now()
                    next_reservation.save(update_fields=['status', 'notified_at'])
                    Notification.objects.create(
                        user=next_reservation.reader,
                        title=_('Band qilingan kitob tayyor!'),
                        message=_(
                            '"%(title)s" kitobi kutubxonaga qaytarildi. Endi uni qarzga olishingiz mumkin.'
                        )
                        % {'title': loan.book.title},
                    )
                    messages.info(
                        request,
                        _('Navbatdagi o\'quvchi (%(reader)s) kitob tayyorligi haqida xabardor qilindi.')
                        % {'reader': next_reservation.reader.username},
                    )

                messages.success(
                    request,
                    _('"%(title)s" kitobi (%(reader)s) qaytarildi.')
                    % {'title': loan.book.title, 'reader': loan.reader},
                )

        next_url = request.POST.get('next') or request.GET.get('next')
        if next_url and url_has_allowed_host_and_scheme(
            url=next_url,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure(),
        ):
            return redirect(next_url)
        return redirect('library:active_loans')


class MyLoansView(LoginRequiredMixin, TemplateView):
    """O'quvchining shaxsiy sahifasi: faol, muddati o'tgan va qaytarilgan qarzlar."""

    template_name = 'library/my_loans.html'
    paginate_by = 10

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        today = timezone.localdate()

        base_qs = Loan.objects.filter(reader=user).select_related(
            'book',
            'book__author',
            'librarian',
        )
        active_loans = base_qs.filter(returned_at__isnull=True).order_by('due_date')
        overdue_loans = active_loans.filter(due_date__lt=today)
        returned_loans_qs = base_qs.filter(returned_at__isnull=False).order_by(
            '-returned_at'
        )

        paginator = Paginator(returned_loans_qs, self.paginate_by)
        returned_page_obj = paginator.get_page(self.request.GET.get('page'))
        active_count = active_loans.count()

        context['active_loans'] = active_loans
        context['overdue_loans'] = overdue_loans
        context['returned_loans'] = returned_page_obj.object_list
        context['returned_page_obj'] = returned_page_obj
        context['active_loans_count'] = active_count
        context['max_active_loans'] = MAX_ACTIVE_LOANS
        context['remaining_borrow_limit'] = max(0, MAX_ACTIVE_LOANS - active_count)
        context['max_renewals'] = MAX_RENEWALS
        context['renewal_days'] = RENEWAL_DAYS
        context['daily_fine_amount'] = DAILY_FINE_AMOUNT
        context['active_reservations'] = (
            Reservation.objects.filter(
                reader=user,
                status__in=[Reservation.Status.WAITING, Reservation.Status.NOTIFIED],
            )
            .select_related('book', 'book__author')
            .order_by('-status', 'created_at')
        )
        context['total_unpaid_fine'] = sum(
            loan.fine_amount
            for loan in base_qs
            if loan.fine_amount > 0 and not loan.fine_paid
        )
        context['is_librarian'] = is_librarian(user)
        return context


class ActiveLoanListView(LibrarianRequiredMixin, ListView):
    """Kutubxonachi uchun barcha faol qarzlar ro'yxati."""

    model = Loan
    template_name = 'library/active_loans.html'
    context_object_name = 'loans'
    paginate_by = 20

    def get_queryset(self):
        queryset = (
            Loan.objects.filter(returned_at__isnull=True)
            .select_related('book', 'book__author', 'reader', 'librarian')
            .order_by('due_date')
        )
        query = self.request.GET.get('q', '').strip()
        if query:
            queryset = queryset.filter(
                Q(book__title__icontains=query)
                | Q(book__isbn__icontains=query)
                | Q(reader__username__icontains=query)
                | Q(reader__first_name__icontains=query)
                | Q(reader__last_name__icontains=query)
            )
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('q', '').strip()
        context['today'] = timezone.localdate()
        return context


class OverdueLoanListView(LibrarianRequiredMixin, ListView):
    """Kutubxonachi uchun muddati o'tgan qarzlar ro'yxati."""

    model = Loan
    template_name = 'library/overdue_loans.html'
    context_object_name = 'loans'
    paginate_by = 20

    def get_queryset(self):
        today = timezone.localdate()
        return (
            Loan.objects.filter(
                returned_at__isnull=True,
                due_date__lt=today,
            )
            .select_related('book', 'book__author', 'reader', 'librarian')
            .order_by('due_date')
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['today'] = timezone.localdate()
        return context


class BookCreateView(LibrarianRequiredMixin, CreateView):
    """Faqat kutubxonachi yangi kitob qo'shishi mumkin."""

    model = Book
    form_class = BookForm
    template_name = 'library/book_form.html'

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            _('"%(title)s" kitobi muvaffaqiyatli qo\'shildi.') % {'title': self.object.title},
        )
        return response



class BookUpdateView(LibrarianRequiredMixin, UpdateView):
    """Faqat kutubxonachi kitob ma'lumotlarini o'zgartirishi mumkin."""

    model = Book
    form_class = BookForm
    template_name = 'library/book_form.html'
    slug_field = 'slug'
    slug_url_kwarg = 'slug'

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            _('"%(title)s" kitobi muvaffaqiyatli yangilandi.') % {'title': self.object.title},
        )
        return response



class BookDeleteView(LibrarianRequiredMixin, DeleteView):
    """Faqat kutubxonachi kitobni o'chirishi mumkin."""

    model = Book
    template_name = 'library/book_confirm_delete.html'
    slug_field = 'slug'
    slug_url_kwarg = 'slug'
    success_url = reverse_lazy('library:book_list')

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        title = self.object.title
        try:
            response = super().post(request, *args, **kwargs)
        except ProtectedError:
            messages.error(
                request,
                _('"%(title)s" kitobiga bog\'langan qarz yozuvlari borligi sababli o\'chirib bo\'lmaydi.')
                % {'title': title},
            )
            return redirect('library:book_detail', slug=self.object.slug)

        messages.success(
            request,
            _('"%(title)s" kitobi o\'chirildi.') % {'title': title},
        )
        return response



class ProfileView(LoginRequiredMixin, TemplateView):
    """Foydalanuvchi profili: shaxsiy ma'lumotlar, rasm va kutubxona statistikasi."""

    template_name = 'library/profile.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        profile, _created = Profile.objects.get_or_create(user=user)
        today = timezone.localdate()

        user_loans = Loan.objects.filter(reader=user).select_related(
            'book',
            'book__author',
        )
        active_loans = user_loans.filter(returned_at__isnull=True)
        returned_loans = list(user_loans.filter(returned_at__isnull=False))

        active_count = active_loans.count()
        overdue_count = active_loans.filter(due_date__lt=today).count()
        returned_count = len(returned_loans)
        on_time_count = sum(
            1
            for loan in returned_loans
            if timezone.localtime(loan.returned_at).date() <= loan.due_date
        )

        favorite_genre = (
            Genre.objects.filter(books__loans__reader=user)
            .annotate(loan_count=Count('books__loans', distinct=True))
            .order_by('-loan_count', 'name')
            .first()
        )

        user_is_librarian = is_librarian(user)
        stats = {
            'total_loans_count': user_loans.count(),
            'active_loans_count': active_count,
            'returned_loans_count': returned_count,
            'on_time_returned_count': on_time_count,
            'overdue_loans_count': overdue_count,
            'remaining_borrow_limit': max(0, MAX_ACTIVE_LOANS - active_count),
            'max_active_loans': MAX_ACTIVE_LOANS,
            'favorite_genre': favorite_genre,
            'favorites_count': Favorite.objects.filter(reader=user).count(),
            'reviews_count': Review.objects.filter(reader=user).count(),
            'active_reservations_count': Reservation.objects.filter(
                reader=user,
                status__in=[Reservation.Status.WAITING, Reservation.Status.NOTIFIED],
            ).count(),
            'total_unpaid_fine': sum(
                loan.fine_amount
                for loan in user_loans
                if loan.fine_amount > 0 and not loan.fine_paid
            ),
        }

        if user_is_librarian:
            stats['managed_loans_count'] = Loan.objects.filter(librarian=user).count()
            stats['library_total_books'] = Book.objects.count()
            stats['library_active_loans'] = Loan.objects.filter(
                returned_at__isnull=True
            ).count()
            stats['library_overdue_loans'] = Loan.objects.filter(
                returned_at__isnull=True,
                due_date__lt=today,
            ).count()

        context['profile'] = profile
        context['stats'] = stats
        context['recent_loans'] = user_loans.order_by('-borrowed_at')[:5]
        context['is_librarian'] = user_is_librarian
        return context


class ProfileUpdateView(LoginRequiredMixin, View):
    """Foydalanuvchi ma'lumotlari va profil rasmini tahrirlash."""

    template_name = 'library/profile_edit.html'

    def get(self, request):
        profile, _created = Profile.objects.get_or_create(user=request.user)
        user_form = UserUpdateForm(instance=request.user)
        profile_form = ProfileUpdateForm(instance=profile)
        return render(
            request,
            self.template_name,
            {
                'profile': profile,
                'user_form': user_form,
                'profile_form': profile_form,
            },
        )

    def post(self, request):
        profile, _created = Profile.objects.get_or_create(user=request.user)
        user_form = UserUpdateForm(request.POST, instance=request.user)
        profile_form = ProfileUpdateForm(
            request.POST,
            request.FILES,
            instance=profile,
        )

        if user_form.is_valid() and profile_form.is_valid():
            user_form.save()
            profile_form.save()
            messages.success(request, _("Profil ma'lumotlari muvaffaqiyatli yangilandi."))
            return redirect('library:profile')

        return render(
            request,
            self.template_name,
            {
                'profile': profile,
                'user_form': user_form,
                'profile_form': profile_form,
            },
        )


class LibraryPasswordChangeView(LoginRequiredMixin, PasswordChangeView):
    """Foydalanuvchi profilidan parolni o'zgartirish."""

    template_name = 'library/password_change.html'
    success_url = reverse_lazy('library:profile')

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, _("Parolingiz muvaffaqiyatli o'zgartirildi."))
        return response



def _safe_next_redirect(request, fallback_url_name, **kwargs):
    next_url = request.POST.get('next') or request.GET.get('next')
    if next_url and url_has_allowed_host_and_scheme(
        url=next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(next_url)
    return redirect(fallback_url_name, **kwargs)


class RenewLoanView(LoginRequiredMixin, View):
    """O'quvchi muddati o'tmagan qarzini qo'shimcha kunga uzaytiradi."""

    http_method_names = ['post']

    def post(self, request, pk):
        with transaction.atomic():
            loan = get_object_or_404(
                Loan.objects.select_for_update().select_related('book'),
                pk=pk,
                reader=request.user,
            )
            try:
                loan.renew()
            except ValidationError as exc:
                messages.error(request, exc.messages[0])
            else:
                messages.success(
                    request,
                    _('"%(title)s" kitobi muddati %(due_date)s gacha uzaytirildi.')
                    % {'title': loan.book.title, 'due_date': loan.due_date},
                )
        return _safe_next_redirect(request, 'library:my_loans')


class MarkFinePaidView(LibrarianRequiredMixin, View):
    """Kutubxonachi kechikish jarimasi to'langanini belgilaydi."""

    http_method_names = ['post']

    def post(self, request, pk):
        loan = get_object_or_404(Loan.objects.select_related('book', 'reader'), pk=pk)
        if loan.fine_amount <= 0:
            messages.info(request, _("Bu qarz bo'yicha jarima mavjud emas."))
        elif loan.fine_paid:
            messages.info(request, _("Jarima allaqachon to'langan deb belgilangan."))
        else:
            loan.fine_paid = True
            loan.save(update_fields=['fine_paid'])
            messages.success(
                request,
                _('"%(title)s" (%(reader)s) bo\'yicha jarima to\'landi deb belgilandi.')
                % {'title': loan.book.title, 'reader': loan.reader.username},
            )
        return _safe_next_redirect(request, 'library:overdue_loans')


class ReserveBookView(LoginRequiredMixin, View):
    """Bo'sh nusxasi qolmagan kitobni navbatga (band) qo'yish."""

    http_method_names = ['post']

    def post(self, request, slug):
        book = get_object_or_404(Book, slug=slug)

        if book.is_available:
            messages.info(
                request,
                _("Bu kitobdan bo'sh nusxa mavjud — to'g'ridan-to'g'ri qarzga olishingiz mumkin."),
            )
            return redirect('library:book_detail', slug=book.slug)

        if Loan.objects.filter(
            book=book,
            reader=request.user,
            returned_at__isnull=True,
        ).exists():
            messages.warning(request, _("Siz ushbu kitobni allaqachon qarzga olgansiz."))
            return redirect('library:book_detail', slug=book.slug)

        existing = Reservation.objects.filter(
            book=book,
            reader=request.user,
            status__in=[Reservation.Status.WAITING, Reservation.Status.NOTIFIED],
        ).first()
        if existing:
            messages.info(request, _("Siz ushbu kitob uchun allaqachon navbatdasiz."))
            return redirect('library:book_detail', slug=book.slug)

        reservation = Reservation.objects.create(book=book, reader=request.user)
        messages.success(
            request,
            _('"%(title)s" kitobi uchun navbatga yozildingiz (o\'rningiz: #%(pos)d).')
            % {'title': book.title, 'pos': reservation.queue_position or 1},
        )
        return redirect('library:book_detail', slug=book.slug)


class CancelReservationView(LoginRequiredMixin, View):
    """Navbatdagi band qilishni bekor qilish."""

    http_method_names = ['post']

    def post(self, request, pk):
        reservation = get_object_or_404(
            Reservation.objects.select_related('book', 'reader'),
            pk=pk,
        )
        if reservation.reader != request.user and not is_librarian(request.user):
            raise PermissionDenied(_("Bu band qilishni bekor qilishga ruxsatingiz yo'q."))

        if reservation.status in {Reservation.Status.WAITING, Reservation.Status.NOTIFIED}:
            reservation.status = Reservation.Status.CANCELLED
            reservation.save(update_fields=['status'])
            messages.success(
                request,
                _('"%(title)s" kitobi uchun band qilish bekor qilindi.')
                % {'title': reservation.book.title},
            )
        return _safe_next_redirect(request, 'library:my_loans')


class ReviewCreateOrUpdateView(LoginRequiredMixin, View):
    """Kitobga sharh va 1-5 reyting qoldirish yoki yangilash."""

    http_method_names = ['post']

    def post(self, request, slug):
        book = get_object_or_404(Book, slug=slug)
        existing = Review.objects.filter(book=book, reader=request.user).first()
        form = ReviewForm(request.POST, instance=existing)
        if form.is_valid():
            review = form.save(commit=False)
            review.book = book
            review.reader = request.user
            review.save()
            if existing:
                messages.success(request, _("Sharhingiz yangilandi."))
            else:
                messages.success(request, _("Sharhingiz qo'shildi. Rahmat!"))
        else:
            messages.error(request, _("Sharh ma'lumotlari noto'g'ri kiritildi."))
        return redirect('library:book_detail', slug=book.slug)


class ReviewDeleteView(LoginRequiredMixin, View):
    """O'z sharhini (yoki kutubxonachi sifatida sharhni) o'chirish."""

    http_method_names = ['post']

    def post(self, request, pk):
        review = get_object_or_404(Review.objects.select_related('book'), pk=pk)
        if review.reader != request.user and not is_librarian(request.user):
            raise PermissionDenied(_("Bu sharhni o'chirishga ruxsatingiz yo'q."))
        book_slug = review.book.slug
        review.delete()
        messages.success(request, _("Sharh o'chirildi."))
        return redirect('library:book_detail', slug=book_slug)


class ToggleFavoriteView(LoginRequiredMixin, View):
    """Kitobni sevimlilarga qo'shish yoki olib tashlash."""

    http_method_names = ['post']

    def post(self, request, slug):
        book = get_object_or_404(Book, slug=slug)
        favorite, created = Favorite.objects.get_or_create(
            book=book,
            reader=request.user,
        )
        if created:
            messages.success(
                request,
                _('"%(title)s" sevimli kitoblarga qo\'shildi.') % {'title': book.title},
            )
        else:
            favorite.delete()
            messages.info(
                request,
                _('"%(title)s" sevimli kitoblardan olib tashlandi.') % {'title': book.title},
            )
        return _safe_next_redirect(request, 'library:book_detail', slug=book.slug)


class FavoriteListView(LoginRequiredMixin, ListView):
    """O'quvchining sevimli kitoblari ro'yxati."""

    model = Favorite
    template_name = 'library/favorites.html'
    context_object_name = 'favorites'
    paginate_by = 12

    def get_queryset(self):
        return (
            Favorite.objects.filter(reader=self.request.user)
            .select_related('book', 'book__author')
            .prefetch_related('book__genres')
            .order_by('-created_at')
        )


class LibrarianDashboardView(LibrarianRequiredMixin, TemplateView):
    """Kutubxonachi uchun analitika va tezkor boshqaruv paneli."""

    template_name = 'library/dashboard.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        User = get_user_model()
        today = timezone.localdate()
        soon_deadline = today + datetime.timedelta(days=3)

        book_totals = Book.objects.aggregate(
            total_copies=Sum('total_copies'),
            available_copies=Sum('available_copies'),
        )
        all_loans = Loan.objects.select_related('book', 'book__author', 'reader')
        active_loans = all_loans.filter(returned_at__isnull=True)
        overdue_loans = active_loans.filter(due_date__lt=today)
        due_soon_loans = active_loans.filter(
            due_date__gte=today,
            due_date__lte=soon_deadline,
        ).order_by('due_date')

        total_unpaid_fines = sum(
            loan.fine_amount
            for loan in all_loans
            if loan.fine_amount > 0 and not loan.fine_paid
        )

        top_books = (
            Book.objects.select_related('author')
            .annotate(
                loan_count=Count('loans', distinct=True),
                avg_rating=Avg('reviews__rating'),
            )
            .filter(loan_count__gt=0)
            .order_by('-loan_count', 'title')[:5]
        )

        top_readers = (
            User.objects.annotate(
                loan_count=Count('loans', distinct=True),
                active_count=Count(
                    'loans',
                    filter=Q(loans__returned_at__isnull=True),
                    distinct=True,
                ),
            )
            .filter(loan_count__gt=0)
            .order_by('-loan_count', 'username')[:5]
        )

        recent_reservations = (
            Reservation.objects.filter(
                status__in=[Reservation.Status.WAITING, Reservation.Status.NOTIFIED]
            )
            .select_related('book', 'reader')
            .order_by('created_at')[:5]
        )

        context['kpi'] = {
            'total_books': Book.objects.count(),
            'total_copies': book_totals['total_copies'] or 0,
            'available_copies': book_totals['available_copies'] or 0,
            'total_authors': Author.objects.count(),
            'total_genres': Genre.objects.count(),
            'total_readers': User.objects.filter(is_staff=False, is_superuser=False).count(),
            'active_loans_count': active_loans.count(),
            'overdue_loans_count': overdue_loans.count(),
            'due_soon_count': due_soon_loans.count(),
            'waiting_reservations_count': Reservation.objects.filter(
                status=Reservation.Status.WAITING
            ).count(),
            'total_unpaid_fines': total_unpaid_fines,
        }
        context['top_books'] = top_books
        context['top_readers'] = top_readers
        context['due_soon_loans'] = due_soon_loans[:5]
        context['recent_reservations'] = recent_reservations
        return context


class AuthorManageListView(LibrarianRequiredMixin, ListView):
    """Kutubxonachi uchun mualliflar ro'yxati va boshqaruvi."""

    model = Author
    template_name = 'library/author_manage_list.html'
    context_object_name = 'authors'
    paginate_by = 20

    def get_queryset(self):
        queryset = Author.objects.annotate(
            books_count=Count('books', distinct=True)
        ).order_by('last_name', 'first_name')
        query = self.request.GET.get('q', '').strip()
        if query:
            queryset = queryset.filter(
                Q(first_name__icontains=query) | Q(last_name__icontains=query)
            )
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('q', '').strip()
        return context


class AuthorCreateView(LibrarianRequiredMixin, CreateView):
    """Kutubxonachi yangi muallif qo'shadi."""

    model = Author
    form_class = AuthorForm
    template_name = 'library/author_form.html'
    success_url = reverse_lazy('library:author_manage_list')

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            _('"%(name)s" muallifi muvaffaqiyatli qo\'shildi.')
            % {'name': self.object.full_name},
        )
        return response



class AuthorUpdateView(LibrarianRequiredMixin, UpdateView):
    """Kutubxonachi muallif ma'lumotlarini tahrirlaydi."""

    model = Author
    form_class = AuthorForm
    template_name = 'library/author_form.html'
    success_url = reverse_lazy('library:author_manage_list')

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            _('"%(name)s" muallifi ma\'lumotlari yangilandi.')
            % {'name': self.object.full_name},
        )
        return response



class AuthorDeleteView(LibrarianRequiredMixin, DeleteView):
    """Kutubxonachi muallifni o'chiradi (agar kitoblari bo'lmasa)."""

    model = Author
    template_name = 'library/author_confirm_delete.html'
    success_url = reverse_lazy('library:author_manage_list')

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        name = self.object.full_name
        try:
            response = super().post(request, *args, **kwargs)
        except ProtectedError:
            messages.error(
                request,
                _('"%(name)s" muallifiga bog\'langan kitoblar mavjudligi sababli o\'chirib bo\'lmaydi.')
                % {'name': name},
            )
            return redirect('library:author_manage_list')
        messages.success(
            request,
            _('"%(name)s" muallifi o\'chirildi.') % {'name': name},
        )
        return response



class GenreManageListView(LibrarianRequiredMixin, ListView):
    """Kutubxonachi uchun janrlar ro'yxati va boshqaruvi."""

    model = Genre
    template_name = 'library/genre_manage_list.html'
    context_object_name = 'genres'
    paginate_by = 20

    def get_queryset(self):
        queryset = Genre.objects.annotate(
            books_count=Count('books', distinct=True)
        ).order_by('name')
        query = self.request.GET.get('q', '').strip()
        if query:
            queryset = queryset.filter(name__icontains=query)
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('q', '').strip()
        return context


class GenreCreateView(LibrarianRequiredMixin, CreateView):
    """Kutubxonachi yangi janr qo'shadi."""

    model = Genre
    form_class = GenreForm
    template_name = 'library/genre_form.html'
    success_url = reverse_lazy('library:genre_manage_list')

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            _('"%(name)s" janri muvaffaqiyatli qo\'shildi.') % {'name': self.object.name},
        )
        return response



class GenreUpdateView(LibrarianRequiredMixin, UpdateView):
    """Kutubxonachi janrni tahrirlaydi."""

    model = Genre
    form_class = GenreForm
    template_name = 'library/genre_form.html'
    slug_field = 'slug'
    slug_url_kwarg = 'slug'
    success_url = reverse_lazy('library:genre_manage_list')

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            _('"%(name)s" janri yangilandi.') % {'name': self.object.name},
        )
        return response



class GenreDeleteView(LibrarianRequiredMixin, DeleteView):
    """Kutubxonachi janrni o'chiradi."""

    model = Genre
    template_name = 'library/genre_confirm_delete.html'
    slug_field = 'slug'
    slug_url_kwarg = 'slug'
    success_url = reverse_lazy('library:genre_manage_list')

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        name = self.object.name
        response = super().post(request, *args, **kwargs)
        messages.success(
            request,
            _('"%(name)s" janri o\'chirildi.') % {'name': name},
        )
        return response



class ExportLoansCSVView(LibrarianRequiredMixin, View):
    """Kutubxonachi uchun qarzlar hisobotini CSV formatida eksport qilish."""

    http_method_names = ['get']

    def get(self, request):
        scope = request.GET.get('scope', 'active').strip().lower()
        today = timezone.localdate()

        queryset = Loan.objects.select_related(
            'book',
            'book__author',
            'reader',
            'librarian',
        )
        if scope == 'overdue':
            queryset = queryset.filter(
                returned_at__isnull=True,
                due_date__lt=today,
            ).order_by('due_date')
        elif scope == 'all':
            queryset = queryset.order_by('-borrowed_at')
        else:
            scope = 'active'
            queryset = queryset.filter(returned_at__isnull=True).order_by('due_date')

        filename = f'loans_{scope}_{today.isoformat()}.csv'
        response = HttpResponse(content_type='text/csv; charset=utf-8')
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        response.write('\ufeff')

        writer = csv.writer(response)
        writer.writerow([
            'ID',
            _("O'quvchi"),
            _('Kitob'),
            'ISBN',
            _('Muallif'),
            _('Olingan sana'),
            _('Qaytarish muddati'),
            _('Qaytarilgan sana'),
            _('Holat'),
            _('Kechikish'),
            _('Jarima'),
            _("To'langan"),
            _('Kutubxonachi'),
        ])

        for loan in queryset:
            status_label = (
                _('Qaytarilgan')
                if loan.returned_at
                else (_("Muddati o'tgan") if loan.is_overdue else _('Qarzda'))
            )
            writer.writerow([
                loan.pk,
                loan.reader.username,
                loan.book.title,
                loan.book.isbn,
                loan.book.author.full_name,
                timezone.localtime(loan.borrowed_at).strftime('%Y-%m-%d %H:%M'),
                loan.due_date.isoformat(),
                timezone.localtime(loan.returned_at).strftime('%Y-%m-%d %H:%M')
                if loan.returned_at
                else '',
                str(status_label),
                loan.overdue_days,
                loan.fine_amount,
                _('Ha') if loan.fine_paid else _("Yo'q"),
                loan.librarian.username if loan.librarian else '',
            ])

        return response



class NotificationListView(LoginRequiredMixin, ListView):
    """Foydalanuvchining xabarnomalar ro'yxati."""

    model = Notification
    template_name = 'library/notifications.html'
    context_object_name = 'notifications'
    paginate_by = 20

    def get_queryset(self):
        return Notification.objects.filter(user=self.request.user).order_by('-created_at')


class NotificationMarkReadView(LoginRequiredMixin, View):
    """Bitta xabarnomani o'qilgan deb belgilash."""

    http_method_names = ['post']

    def post(self, request, pk):
        notification = get_object_or_404(Notification, pk=pk, user=request.user)
        if not notification.is_read:
            notification.is_read = True
            notification.save(update_fields=['is_read'])
        return _safe_next_redirect(request, 'library:notifications')


class NotificationMarkAllReadView(LoginRequiredMixin, View):
    """Barcha xabarnomalarni o'qilgan deb belgilash."""

    http_method_names = ['post']

    def post(self, request):
        Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
        messages.success(request, _("Barcha xabarnomalar o'qilgan deb belgilandi."))
        return redirect('library:notifications')
