from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import api_views

router = DefaultRouter()
router.register('authors', api_views.AuthorViewSet, basename='api-author')
router.register('genres', api_views.GenreViewSet, basename='api-genre')
router.register('books', api_views.BookViewSet, basename='api-book')
router.register('loans', api_views.LoanViewSet, basename='api-loan')

urlpatterns = [
    path('', include(router.urls)),
    path('profile/', api_views.ProfileAPIView.as_view(), name='api-profile'),
    path('notifications/', api_views.NotificationListAPIView.as_view(), name='api-notifications'),
]
