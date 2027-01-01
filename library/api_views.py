from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count, F, Q
from django.utils import timezone
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    MAX_ACTIVE_LOANS,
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
from .serializers import (
    AuthorSerializer,
    BookSerializer,
    GenreSerializer,
    LoanSerializer,
    NotificationSerializer,
    ReviewSerializer,
)
from .views import is_librarian


class IsLibrarian(permissions.BasePermission):
    def has_permission(self, request, view):
        return is_librarian(request.user)


class IsLibrarianOrReadOnly(permissions.BasePermission):
    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        return is_librarian(request.user)


class AuthorViewSet(viewsets.ModelViewSet):
    serializer_class = AuthorSerializer
    permission_classes = [IsLibrarianOrReadOnly]

    def get_queryset(self):
        queryset = Author.objects.annotate(
            books_count=Count('books', distinct=True)
        ).order_by('last_name', 'first_name')
        query = self.request.query_params.get('q', '').strip()
        if query:
            queryset = queryset.filter(
                Q(first_name__icontains=query) | Q(last_name__icontains=query)
            )
        return queryset


class GenreViewSet(viewsets.ModelViewSet):
    serializer_class = GenreSerializer
    permission_classes = [IsLibrarianOrReadOnly]
    lookup_field = 'slug'

    def get_queryset(self):
        queryset = Genre.objects.annotate(
            books_count=Count('books', distinct=True)
        ).order_by('name')
        query = self.request.query_params.get('q', '').strip()
        if query:
            queryset = queryset.filter(name__icontains=query)
        return queryset


class BookViewSet(viewsets.ModelViewSet):
    serializer_class = BookSerializer
    permission_classes = [IsLibrarianOrReadOnly]
    lookup_field = 'slug'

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
        params = self.request.query_params
        query = params.get('q', '').strip()
        genre_slug = params.get('genre', '').strip()
        author_id = params.get('author', '').strip()
        available = params.get('available', '').strip()
        sort_by = params.get('sort', 'title').strip()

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
        return queryset.order_by(*sort_map.get(sort_by, ('title',)))

    @action(
        detail=True,
        methods=['post'],
        permission_classes=[permissions.IsAuthenticated],
    )
    def borrow(self, request, slug=None):
        book = self.get_object()
        try:
            with transaction.atomic():
                active_loans = Loan.objects.filter(
                    reader=request.user,
                    returned_at__isnull=True,
                )
                if active_loans.filter(book=book).exists():
                    return Response(
                        {'detail': "Siz ushbu kitobni allaqachon qarzga olgansiz."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                if active_loans.count() >= MAX_ACTIVE_LOANS:
                    return Response(
                        {
                            'detail': f"Bir vaqtning o'zida ko'pi bilan {MAX_ACTIVE_LOANS} ta kitob qarzga olish mumkin."
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                updated = Book.objects.filter(
                    pk=book.pk,
                    available_copies__gt=0,
                ).update(available_copies=F('available_copies') - 1)
                if not updated:
                    return Response(
                        {'detail': "Ushbu kitobdan bo'sh nusxa qolmagan."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                loan = Loan.objects.create(book=book, reader=request.user)
                Reservation.objects.filter(
                    book=book,
                    reader=request.user,
                    status__in=[Reservation.Status.WAITING, Reservation.Status.NOTIFIED],
                ).update(status=Reservation.Status.FULFILLED)
        except IntegrityError:
            return Response(
                {'detail': "Siz ushbu kitobni allaqachon qarzga olgansiz."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(LoanSerializer(loan).data, status=status.HTTP_201_CREATED)

    @action(
        detail=True,
        methods=['get', 'post'],
        permission_classes=[permissions.IsAuthenticatedOrReadOnly],
    )
    def reviews(self, request, slug=None):
        book = self.get_object()
        if request.method == 'GET':
            qs = book.reviews.select_related('reader').all()
            return Response(ReviewSerializer(qs, many=True).data)

        existing = Review.objects.filter(book=book, reader=request.user).first()
        serializer = ReviewSerializer(instance=existing, data=request.data)
        serializer.is_valid(raise_exception=True)
        review = serializer.save(book=book, reader=request.user)
        return Response(
            ReviewSerializer(review).data,
            status=status.HTTP_200_OK if existing else status.HTTP_201_CREATED,
        )


class LoanViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = LoanSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        qs = Loan.objects.select_related('book', 'book__author', 'reader', 'librarian')
        if is_librarian(self.request.user):
            return qs.order_by('-borrowed_at')
        return qs.filter(reader=self.request.user).order_by('-borrowed_at')

    @action(detail=False, methods=['get'])
    def my(self, request):
        qs = Loan.objects.filter(reader=request.user).select_related(
            'book',
            'book__author',
            'reader',
            'librarian',
        )
        return Response(LoanSerializer(qs, many=True).data)

    @action(detail=False, methods=['get'], permission_classes=[IsLibrarian])
    def overdue(self, request):
        qs = Loan.objects.filter(
            returned_at__isnull=True,
            due_date__lt=timezone.localdate(),
        ).select_related('book', 'book__author', 'reader', 'librarian').order_by('due_date')
        return Response(LoanSerializer(qs, many=True).data)

    @action(
        detail=True,
        methods=['post'],
        url_path='return',
        permission_classes=[IsLibrarian],
    )
    def return_book(self, request, pk=None):
        with transaction.atomic():
            loan = Loan.objects.select_for_update().select_related('book', 'reader').get(pk=pk)
            if not loan.is_active:
                return Response(
                    {'detail': 'Bu qarz allaqachon qaytarilgan.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            loan.returned_at = timezone.now()
            loan.status = Loan.Status.RETURNED
            loan.librarian = request.user
            loan.save(update_fields=['returned_at', 'status', 'librarian'])

            Book.objects.filter(
                pk=loan.book_id,
                available_copies__lt=F('total_copies'),
            ).update(available_copies=F('available_copies') + 1)

            next_res = (
                Reservation.objects.select_for_update()
                .select_related('reader')
                .filter(book_id=loan.book_id, status=Reservation.Status.WAITING)
                .order_by('created_at')
                .first()
            )
            if next_res is not None:
                next_res.status = Reservation.Status.NOTIFIED
                next_res.notified_at = timezone.now()
                next_res.save(update_fields=['status', 'notified_at'])
                Notification.objects.create(
                    user=next_res.reader,
                    title='Band qilingan kitob tayyor!',
                    message=f'"{loan.book.title}" kitobi kutubxonaga qaytarildi. Endi uni qarzga olishingiz mumkin.',
                )

        return Response(LoanSerializer(loan).data)

    @action(detail=True, methods=['post'])
    def renew(self, request, pk=None):
        loan = self.get_object()
        if loan.reader != request.user:
            return Response(
                {'detail': "Faqat o'z qarzingiz muddatini uzaytira olasiz."},
                status=status.HTTP_403_FORBIDDEN,
            )
        try:
            loan.renew()
        except DjangoValidationError as exc:
            return Response({'detail': exc.messages[0]}, status=status.HTTP_400_BAD_REQUEST)
        return Response(LoanSerializer(loan).data)


class NotificationListAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        qs = Notification.objects.filter(user=request.user).order_by('-created_at')
        return Response(NotificationSerializer(qs, many=True).data)


class ProfileAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        user = request.user
        profile, _created = Profile.objects.get_or_create(user=user)
        user_loans = Loan.objects.filter(reader=user)
        active_loans = user_loans.filter(returned_at__isnull=True)
        today = timezone.localdate()

        return Response({
            'id': user.pk,
            'username': user.username,
            'first_name': user.first_name,
            'last_name': user.last_name,
            'email': user.email,
            'role': 'librarian' if is_librarian(user) else 'reader',
            'phone': profile.phone,
            'address': profile.address,
            'bio': profile.bio,
            'avatar': request.build_absolute_uri(profile.avatar.url) if profile.avatar else None,
            'stats': {
                'total_loans': user_loans.count(),
                'active_loans': active_loans.count(),
                'overdue_loans': active_loans.filter(due_date__lt=today).count(),
                'remaining_borrow_limit': max(0, MAX_ACTIVE_LOANS - active_loans.count()),
                'favorites': Favorite.objects.filter(reader=user).count(),
                'reviews': Review.objects.filter(reader=user).count(),
                'unread_notifications': Notification.objects.filter(
                    user=user,
                    is_read=False,
                ).count(),
                'total_unpaid_fine': sum(
                    loan.fine_amount
                    for loan in user_loans
                    if loan.fine_amount > 0 and not loan.fine_paid
                ),
            },
        })
