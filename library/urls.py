from django.urls import path

from . import views

app_name = 'library'

urlpatterns = [
    # Katalog, qidiruv, filtr va sahifalash
    path('', views.BookListView.as_view(), name='book_list'),
    path('books/add/', views.BookCreateView.as_view(), name='book_create'),
    path('books/<slug:slug>/', views.BookDetailView.as_view(), name='book_detail'),
    path('books/<slug:slug>/edit/', views.BookUpdateView.as_view(), name='book_update'),
    path('books/<slug:slug>/delete/', views.BookDeleteView.as_view(), name='book_delete'),
    path('books/<slug:slug>/borrow/', views.BorrowBookView.as_view(), name='borrow_book'),
    path('books/<slug:slug>/reserve/', views.ReserveBookView.as_view(), name='reserve_book'),
    path('books/<slug:slug>/review/', views.ReviewCreateOrUpdateView.as_view(), name='book_review'),
    path('books/<slug:slug>/favorite/', views.ToggleFavoriteView.as_view(), name='toggle_favorite'),
    path('reviews/<int:pk>/delete/', views.ReviewDeleteView.as_view(), name='review_delete'),
    path('reservations/<int:pk>/cancel/', views.CancelReservationView.as_view(), name='cancel_reservation'),

    # Muallif va janr bo'yicha ko'rish
    path('authors/<int:pk>/', views.AuthorDetailView.as_view(), name='author_detail'),
    path('genres/<slug:slug>/', views.GenreDetailView.as_view(), name='genre_detail'),

    # Ro'yxatdan o'tish
    path('register/', views.RegisterView.as_view(), name='register'),

    # O'quvchi shaxsiy sahifasi, profil va sevimlilar
    path('profile/', views.ProfileView.as_view(), name='profile'),
    path('profile/edit/', views.ProfileUpdateView.as_view(), name='profile_edit'),
    path('profile/password/', views.LibraryPasswordChangeView.as_view(), name='password_change'),
    path('my-loans/', views.MyLoansView.as_view(), name='my_loans'),
    path('favorites/', views.FavoriteListView.as_view(), name='favorites'),
    path('notifications/', views.NotificationListView.as_view(), name='notifications'),
    path('notifications/<int:pk>/read/', views.NotificationMarkReadView.as_view(), name='notification_read'),
    path('notifications/read-all/', views.NotificationMarkAllReadView.as_view(), name='notification_read_all'),
    path('loans/<int:pk>/renew/', views.RenewLoanView.as_view(), name='renew_loan'),

    # Kutubxonachi paneli, muallif/janr boshqaruvi va qarz hisobotlari
    path('dashboard/', views.LibrarianDashboardView.as_view(), name='librarian_dashboard'),
    path('manage/authors/', views.AuthorManageListView.as_view(), name='author_manage_list'),
    path('manage/authors/add/', views.AuthorCreateView.as_view(), name='author_create'),
    path('manage/authors/<int:pk>/edit/', views.AuthorUpdateView.as_view(), name='author_update'),
    path('manage/authors/<int:pk>/delete/', views.AuthorDeleteView.as_view(), name='author_delete'),
    path('manage/genres/', views.GenreManageListView.as_view(), name='genre_manage_list'),
    path('manage/genres/add/', views.GenreCreateView.as_view(), name='genre_create'),
    path('manage/genres/<slug:slug>/edit/', views.GenreUpdateView.as_view(), name='genre_update'),
    path('manage/genres/<slug:slug>/delete/', views.GenreDeleteView.as_view(), name='genre_delete'),
    path('loans/active/', views.ActiveLoanListView.as_view(), name='active_loans'),
    path('loans/overdue/', views.OverdueLoanListView.as_view(), name='overdue_loans'),
    path('loans/export/', views.ExportLoansCSVView.as_view(), name='export_loans_csv'),
    path('loans/<int:pk>/return/', views.ReturnLoanView.as_view(), name='return_loan'),
    path('loans/<int:pk>/fine-paid/', views.MarkFinePaidView.as_view(), name='mark_fine_paid'),
]
