from rest_framework import serializers

from .models import Author, Book, Genre, Loan, Notification, Review


class AuthorSerializer(serializers.ModelSerializer):
    full_name = serializers.ReadOnlyField()
    books_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Author
        fields = [
            'id',
            'first_name',
            'last_name',
            'full_name',
            'birth_date',
            'death_date',
            'bio',
            'books_count',
        ]


class GenreSerializer(serializers.ModelSerializer):
    books_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Genre
        fields = ['id', 'name', 'slug', 'description', 'books_count']
        read_only_fields = ['slug']


class BookSerializer(serializers.ModelSerializer):
    author_name = serializers.CharField(source='author.full_name', read_only=True)
    genre_names = serializers.SlugRelatedField(
        source='genres',
        many=True,
        read_only=True,
        slug_field='name',
    )
    is_available = serializers.ReadOnlyField()
    average_rating = serializers.ReadOnlyField()
    reviews_count = serializers.ReadOnlyField()

    class Meta:
        model = Book
        fields = [
            'id',
            'title',
            'slug',
            'author',
            'author_name',
            'genres',
            'genre_names',
            'isbn',
            'cover',
            'description',
            'published_year',
            'total_copies',
            'available_copies',
            'is_available',
            'average_rating',
            'reviews_count',
            'created_at',
        ]
        read_only_fields = ['slug', 'created_at']

    def validate(self, attrs):
        total = attrs.get(
            'total_copies',
            self.instance.total_copies if self.instance else 1,
        )
        available = attrs.get(
            'available_copies',
            self.instance.available_copies if self.instance else 1,
        )
        if available > total:
            raise serializers.ValidationError({
                'available_copies': "Mavjud nusxalar soni jami nusxalar sonidan ko'p bo'lishi mumkin emas.",
            })
        return attrs


class LoanSerializer(serializers.ModelSerializer):
    book_title = serializers.CharField(source='book.title', read_only=True)
    book_slug = serializers.CharField(source='book.slug', read_only=True)
    reader_username = serializers.CharField(source='reader.username', read_only=True)
    librarian_username = serializers.CharField(
        source='librarian.username',
        read_only=True,
        default=None,
    )
    is_overdue = serializers.ReadOnlyField()
    overdue_days = serializers.ReadOnlyField()
    fine_amount = serializers.ReadOnlyField()
    can_renew = serializers.ReadOnlyField()

    class Meta:
        model = Loan
        fields = [
            'id',
            'book',
            'book_title',
            'book_slug',
            'reader',
            'reader_username',
            'librarian',
            'librarian_username',
            'borrowed_at',
            'due_date',
            'returned_at',
            'status',
            'renewed_count',
            'is_overdue',
            'overdue_days',
            'fine_amount',
            'fine_paid',
            'can_renew',
        ]
        read_only_fields = fields


class ReviewSerializer(serializers.ModelSerializer):
    reader_username = serializers.CharField(source='reader.username', read_only=True)

    class Meta:
        model = Review
        fields = [
            'id',
            'book',
            'reader',
            'reader_username',
            'rating',
            'comment',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['book', 'reader', 'reader_username', 'created_at', 'updated_at']


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ['id', 'title', 'message', 'is_read', 'created_at']
        read_only_fields = ['id', 'title', 'message', 'created_at']
