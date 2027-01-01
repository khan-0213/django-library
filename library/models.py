import datetime
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import IntegrityError, models, transaction
from django.db.models import Avg, F, Q
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

MAX_ACTIVE_LOANS = 3
MAX_RENEWALS = 1
RENEWAL_DAYS = 7
DAILY_FINE_AMOUNT = 2000


def _generate_unique_slug(model_class, value, instance_pk=None, max_length=255):
    base_slug = slugify(value) or uuid.uuid4().hex[:8]
    base_slug = base_slug[:max_length]
    slug = base_slug
    counter = 2

    queryset = model_class.objects.all()
    if instance_pk is not None:
        queryset = queryset.exclude(pk=instance_pk)

    while queryset.filter(slug=slug).exists():
        suffix = f'-{counter}'
        slug = f'{base_slug[:max_length - len(suffix)]}{suffix}'
        counter += 1

    return slug


def default_due_date():
    return timezone.localdate() + datetime.timedelta(days=14)


class Author(models.Model):
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    bio = models.TextField(blank=True)
    birth_date = models.DateField(null=True, blank=True)
    death_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['last_name', 'first_name']
        indexes = [
            models.Index(fields=['last_name', 'first_name']),
        ]

    @property
    def full_name(self):
        return f'{self.first_name} {self.last_name}'.strip()

    def get_absolute_url(self):
        return reverse('library:author_detail', kwargs={'pk': self.pk})

    def clean(self):
        super().clean()
        if self.birth_date and self.death_date and self.death_date < self.birth_date:
            raise ValidationError({
                'death_date': _("Vafot sanasi tug'ilgan sanadan oldin bo'lishi mumkin emas."),
            })

    def __str__(self):
        return self.full_name


class Genre(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=120, unique=True, blank=True)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ['name']

    def get_absolute_url(self):
        return reverse('library:genre_detail', kwargs={'slug': self.slug})

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = _generate_unique_slug(
                Genre,
                self.name,
                instance_pk=self.pk,
                max_length=120,
            )
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Book(models.Model):
    title = models.CharField(max_length=255)
    slug = models.SlugField(max_length=255, unique=True, blank=True)
    author = models.ForeignKey(
        Author,
        on_delete=models.PROTECT,
        related_name='books',
    )
    genres = models.ManyToManyField(
        Genre,
        blank=True,
        related_name='books',
    )
    isbn = models.CharField(max_length=20, unique=True)
    cover = models.ImageField(upload_to='covers/%Y/%m/%d/', blank=True, null=True)
    description = models.TextField(blank=True)
    published_year = models.PositiveSmallIntegerField(null=True, blank=True)
    total_copies = models.PositiveIntegerField(default=1)
    available_copies = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['title']
        indexes = [
            models.Index(fields=['title']),
            models.Index(fields=['isbn']),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(available_copies__lte=F('total_copies')),
                name='book_available_copies_lte_total_copies',
            ),
        ]

    @property
    def is_available(self):
        return self.available_copies > 0

    @property
    def average_rating(self):
        if hasattr(self, 'avg_rating'):
            return round(self.avg_rating, 1) if self.avg_rating is not None else None
        avg = self.reviews.aggregate(avg=Avg('rating'))['avg']
        return round(avg, 1) if avg is not None else None

    @property
    def reviews_count(self):
        if hasattr(self, 'review_count'):
            return self.review_count
        return self.reviews.count()

    def get_absolute_url(self):
        return reverse('library:book_detail', kwargs={'slug': self.slug})

    def clean(self):
        super().clean()
        if self.available_copies > self.total_copies:
            raise ValidationError({
                'available_copies': _("Mavjud nusxalar soni jami nusxalar sonidan ko'p bo'lishi mumkin emas."),
            })

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = _generate_unique_slug(
                Book,
                self.title,
                instance_pk=self.pk,
                max_length=255,
            )
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.title} — {self.author}'


class Loan(models.Model):
    class Status(models.TextChoices):
        BORROWED = 'borrowed', _('Qarzda')
        RETURNED = 'returned', _('Qaytarilgan')
        OVERDUE = 'overdue', _("Muddati o'tgan")

    book = models.ForeignKey(
        Book,
        on_delete=models.PROTECT,
        related_name='loans',
    )
    reader = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='loans',
    )
    librarian = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='managed_loans',
    )
    borrowed_at = models.DateTimeField(default=timezone.now)
    due_date = models.DateField(default=default_due_date)
    returned_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.BORROWED,
    )
    renewed_count = models.PositiveSmallIntegerField(default=0)
    fine_paid = models.BooleanField(default=False)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ['-borrowed_at']
        indexes = [
            models.Index(fields=['status']),
            models.Index(fields=['due_date']),
            models.Index(fields=['reader', 'status']),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['book', 'reader'],
                condition=Q(returned_at__isnull=True),
                name='unique_active_loan_per_reader_book',
            ),
        ]

    @property
    def is_active(self):
        return self.returned_at is None and self.status != self.Status.RETURNED

    @property
    def is_overdue(self):
        return self.is_active and timezone.localdate() > self.due_date

    @property
    def overdue_days(self):
        end_date = (
            timezone.localtime(self.returned_at).date()
            if self.returned_at is not None
            else timezone.localdate()
        )
        return max(0, (end_date - self.due_date).days)

    @property
    def fine_amount(self):
        return self.overdue_days * DAILY_FINE_AMOUNT

    @property
    def can_renew(self):
        return (
            self.is_active
            and not self.is_overdue
            and self.renewed_count < MAX_RENEWALS
            and not self.book.reservations.filter(
                status=Reservation.Status.WAITING
            ).exists()
        )

    def renew(self, days=RENEWAL_DAYS):
        if not self.is_active:
            raise ValidationError(_("Qaytarilgan qarz muddatini uzaytirib bo'lmaydi."))
        if self.is_overdue:
            raise ValidationError(_("Muddati o'tgan qarzni uzaytirib bo'lmaydi."))
        if self.renewed_count >= MAX_RENEWALS:
            raise ValidationError(
                _("Qarz muddatini ko'pi bilan %(max)d marta uzaytirish mumkin.")
                % {'max': MAX_RENEWALS}
            )
        if self.book.reservations.filter(status=Reservation.Status.WAITING).exists():
            raise ValidationError(
                _("Bu kitobga boshqa o'quvchilar navbatda turgani sababli muddatni uzaytirib bo'lmaydi.")
            )
        self.due_date = self.due_date + datetime.timedelta(days=days)
        self.renewed_count += 1
        self.save(update_fields=['due_date', 'renewed_count'])
        return self

    def clean(self):
        super().clean()
        if self.borrowed_at and self.due_date:
            borrowed_date = timezone.localtime(self.borrowed_at).date()
            if self.due_date < borrowed_date:
                raise ValidationError({
                    'due_date': _("Qaytarish muddati olingan sanadan oldin bo'lishi mumkin emas."),
                })

        if self.borrowed_at and self.returned_at and self.returned_at < self.borrowed_at:
            raise ValidationError({
                'returned_at': _("Qaytarilgan vaqt olingan vaqtdan oldin bo'lishi mumkin emas."),
            })

        if self.book_id and self.reader_id and self.returned_at is None:
            active_qs = Loan.objects.filter(
                book_id=self.book_id,
                reader_id=self.reader_id,
                returned_at__isnull=True,
            )
            if self.pk is not None:
                active_qs = active_qs.exclude(pk=self.pk)
            if active_qs.exists():
                raise ValidationError(_("O'quvchi ushbu kitobni allaqachon qarzga olgan."))

        if self._state.adding and self.is_active and self.book_id:
            if self.book.available_copies < 1:
                raise ValidationError({
                    'book': _("Ushbu kitobdan hozirda bo'sh nusxa mavjud emas."),
                })

    @classmethod
    def borrow(cls, book, reader, due_date=None, librarian=None, notes=''):
        with transaction.atomic():
            active_count = cls.objects.filter(
                reader=reader,
                returned_at__isnull=True,
            ).count()
            if active_count >= MAX_ACTIVE_LOANS:
                raise ValidationError(
                    _("Bir o'quvchi ko'pi bilan %(limit)d ta kitob qarzga olishi mumkin.")
                    % {'limit': MAX_ACTIVE_LOANS}
                )

            if cls.objects.filter(
                book=book,
                reader=reader,
                returned_at__isnull=True,
            ).exists():
                raise ValidationError(_("O'quvchi ushbu kitobni allaqachon qarzga olgan."))

            updated = Book.objects.filter(
                pk=book.pk,
                available_copies__gt=0,
            ).update(available_copies=F('available_copies') - 1)
            if not updated:
                raise ValidationError(_("Ushbu kitobdan hozirda bo'sh nusxa mavjud emas."))

            loan = cls(
                book=book,
                reader=reader,
                due_date=due_date or default_due_date(),
                librarian=librarian,
                notes=notes,
            )
            try:
                loan.save()
            except IntegrityError as exc:
                raise ValidationError(
                    _("O'quvchi ushbu kitobni allaqachon qarzga olgan.")
                ) from exc

            book.refresh_from_db(fields=['available_copies'])
            return loan

    def return_book(self, librarian=None, returned_at=None):
        with transaction.atomic():
            locked_loan = Loan.objects.select_for_update().get(pk=self.pk)
            if not locked_loan.is_active:
                return locked_loan

            self.returned_at = returned_at or timezone.now()
            self.status = self.Status.RETURNED
            update_fields = ['returned_at', 'status']
            if librarian is not None:
                self.librarian = librarian
                update_fields.append('librarian')

            self.save(update_fields=update_fields)
            Book.objects.filter(
                pk=self.book_id,
                available_copies__lt=F('total_copies'),
            ).update(available_copies=F('available_copies') + 1)
            return self

    def save(self, *args, **kwargs):
        if self.returned_at is not None:
            self.status = self.Status.RETURNED
        elif self.status == self.Status.RETURNED:
            self.returned_at = timezone.now()
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.reader} -> {self.book.title} ({self.get_status_display()})'


class Profile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='profile',
    )
    avatar = models.ImageField(upload_to='avatars/%Y/%m/%d/', blank=True, null=True)
    bio = models.TextField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    address = models.CharField(max_length=255, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.user.username} profili'


class Reservation(models.Model):
    class Status(models.TextChoices):
        WAITING = 'waiting', _('Navbatda')
        NOTIFIED = 'notified', _('Tayyor')
        FULFILLED = 'fulfilled', _('Olingan')
        CANCELLED = 'cancelled', _('Bekor qilingan')

    book = models.ForeignKey(
        Book,
        on_delete=models.CASCADE,
        related_name='reservations',
    )
    reader = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='reservations',
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.WAITING,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    notified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['created_at']
        indexes = [
            models.Index(fields=['book', 'status', 'created_at']),
            models.Index(fields=['reader', 'status']),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['book', 'reader'],
                condition=Q(status__in=['waiting', 'notified']),
                name='unique_active_reservation_per_reader_book',
            ),
        ]

    @property
    def queue_position(self):
        if self.status != self.Status.WAITING:
            return None
        return (
            Reservation.objects.filter(
                book_id=self.book_id,
                status=self.Status.WAITING,
                created_at__lt=self.created_at,
            ).count()
            + 1
        )

    def __str__(self):
        return f'{self.reader} -> {self.book.title} ({self.get_status_display()})'


class Review(models.Model):
    book = models.ForeignKey(
        Book,
        on_delete=models.CASCADE,
        related_name='reviews',
    )
    reader = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='reviews',
    )
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['book', '-created_at']),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['book', 'reader'],
                name='unique_review_per_reader_book',
            ),
        ]

    def __str__(self):
        return f'{self.reader} — {self.book.title} ({self.rating}/5)'


class Favorite(models.Model):
    book = models.ForeignKey(
        Book,
        on_delete=models.CASCADE,
        related_name='favorites',
    )
    reader = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='favorites',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['book', 'reader'],
                name='unique_favorite_per_reader_book',
            ),
        ]

    def __str__(self):
        return f'{self.reader} ★ {self.book.title}'


class Notification(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notifications',
    )
    title = models.CharField(max_length=200)
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'is_read', '-created_at']),
        ]

    def __str__(self):
        return f'{self.user.username}: {self.title}'
