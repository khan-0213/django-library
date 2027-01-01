from django.contrib import admin

from .models import (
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


@admin.register(Author)
class AuthorAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'birth_date', 'death_date')
    search_fields = ('first_name', 'last_name')
    ordering = ('last_name', 'first_name')


@admin.register(Genre)
class GenreAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug')
    search_fields = ('name',)
    prepopulated_fields = {'slug': ('name',)}


@admin.register(Book)
class BookAdmin(admin.ModelAdmin):
    list_display = (
        'title',
        'author',
        'isbn',
        'published_year',
        'available_copies',
        'total_copies',
        'is_available',
    )
    list_filter = ('genres', 'author', 'published_year')
    search_fields = ('title', 'isbn', 'author__first_name', 'author__last_name')
    prepopulated_fields = {'slug': ('title',)}
    filter_horizontal = ('genres',)


@admin.register(Loan)
class LoanAdmin(admin.ModelAdmin):
    list_display = (
        'book',
        'reader',
        'librarian',
        'borrowed_at',
        'due_date',
        'returned_at',
        'renewed_count',
        'fine_amount',
        'fine_paid',
        'status',
    )
    list_filter = ('status', 'fine_paid', 'due_date', 'borrowed_at')
    search_fields = ('book__title', 'book__isbn', 'reader__username', 'reader__email')
    autocomplete_fields = ('book', 'reader', 'librarian')


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'phone', 'address', 'updated_at')
    search_fields = ('user__username', 'user__first_name', 'user__last_name', 'phone')
    autocomplete_fields = ('user',)


@admin.register(Reservation)
class ReservationAdmin(admin.ModelAdmin):
    list_display = ('book', 'reader', 'status', 'created_at', 'notified_at')
    list_filter = ('status', 'created_at')
    search_fields = ('book__title', 'reader__username')
    autocomplete_fields = ('book', 'reader')


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ('book', 'reader', 'rating', 'created_at')
    list_filter = ('rating', 'created_at')
    search_fields = ('book__title', 'reader__username', 'comment')
    autocomplete_fields = ('book', 'reader')


@admin.register(Favorite)
class FavoriteAdmin(admin.ModelAdmin):
    list_display = ('book', 'reader', 'created_at')
    search_fields = ('book__title', 'reader__username')
    autocomplete_fields = ('book', 'reader')


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('user', 'title', 'is_read', 'created_at')
    list_filter = ('is_read', 'created_at')
    search_fields = ('user__username', 'title', 'message')
    autocomplete_fields = ('user',)
