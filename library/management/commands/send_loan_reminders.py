import datetime

from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand
from django.utils import timezone

from library.models import Loan, Notification


class Command(BaseCommand):
    help = (
        "Muddati o'tgan qarzlarni OVERDUE holatiga o'tkazadi hamda muddati yaqinlashgan "
        "va muddati o'tgan qarzlar bo'yicha sayt ichida va email orqali eslatmalar yuboradi."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--days',
            type=int,
            default=2,
            help="Necha kun oldin eslatma yuborish (standart: 2 kun).",
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help="Bazaga yozmasdan va email yubormasdan faqat natijani ko'rsatish.",
        )

    def handle(self, *args, **options):
        days = max(0, options['days'])
        dry_run = options['dry_run']
        today = timezone.localdate()
        soon_date = today + datetime.timedelta(days=days)

        # 1. Muddati o'tgan faol qarzlarni OVERDUE holatiga yangilash
        overdue_qs = Loan.objects.filter(
            returned_at__isnull=True,
            due_date__lt=today,
        ).select_related('book', 'reader')

        updated_status_count = 0
        if not dry_run:
            updated_status_count = overdue_qs.exclude(
                status=Loan.Status.OVERDUE
            ).update(status=Loan.Status.OVERDUE)

        due_soon_qs = Loan.objects.filter(
            returned_at__isnull=True,
            due_date__gte=today,
            due_date__lte=soon_date,
        ).select_related('book', 'reader')

        notified_count = 0

        for loan in due_soon_qs:
            days_left = (loan.due_date - today).days
            title = f'Qaytarish muddati yaqinlashmoqda: {loan.book.title}'
            body = (
                f'Hurmatli {loan.reader.get_full_name() or loan.reader.username}, '
                f'"{loan.book.title}" kitobini qaytarish muddati {loan.due_date} '
                f'({days_left} kun qoldi). Iltimos, o\'z vaqtida qaytaring.'
            )
            if self._notify(loan.reader, title, body, today, dry_run):
                notified_count += 1

        for loan in overdue_qs:
            title = f"Muddati o'tgan kitob: {loan.book.title}"
            body = (
                f'Hurmatli {loan.reader.get_full_name() or loan.reader.username}, '
                f'"{loan.book.title}" kitobini qaytarish muddati ({loan.due_date}) '
                f'{loan.overdue_days} kun oldin o\'tgan. Hozirgi jarima: {loan.fine_amount} so\'m. '
                f'Iltimos, kitobni tezroq kutubxonaga qaytaring.'
            )
            if self._notify(loan.reader, title, body, today, dry_run):
                notified_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Tayyor: {updated_status_count} ta qarz OVERDUE holatiga o'tkazildi, "
                f"{notified_count} ta eslatma yaratildi (dry_run={dry_run})."
            )
        )

    def _notify(self, user, title, body, today, dry_run):
        already_sent = Notification.objects.filter(
            user=user,
            title=title,
            created_at__date=today,
        ).exists()
        if already_sent:
            return False

        if dry_run:
            self.stdout.write(f'[DRY-RUN] {user.username}: {title}')
            return True

        Notification.objects.create(user=user, title=title, message=body)
        if user.email:
            send_mail(
                subject=title,
                message=body,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[user.email],
                fail_silently=True,
            )
        return True
