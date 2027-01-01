from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.utils.translation import gettext_lazy as _

from .models import Author, Book, Genre, Profile, Review

User = get_user_model()


class RegisterForm(UserCreationForm):
    first_name = forms.CharField(max_length=150, required=False, label=_('Ism'))
    last_name = forms.CharField(max_length=150, required=False, label=_('Familiya'))
    email = forms.EmailField(required=False, label=_('Email'))

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('username', 'first_name', 'last_name', 'email')
        labels = {
            'username': _('Foydalanuvchi nomi'),
        }


class UserUpdateForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'email')
        labels = {
            'first_name': _('Ism'),
            'last_name': _('Familiya'),
            'email': _('Email'),
        }


class ProfileUpdateForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ('avatar', 'phone', 'address', 'bio')
        labels = {
            'avatar': _('Profil rasmi'),
            'phone': _('Telefon raqam'),
            'address': _('Manzil'),
            'bio': _("O'zingiz haqingizda"),
        }
        widgets = {
            'bio': forms.Textarea(attrs={'rows': 4, 'placeholder': _("Qisqacha ma'lumot...")}),
            'phone': forms.TextInput(attrs={'placeholder': '+998 90 123 45 67'}),
            'address': forms.TextInput(attrs={'placeholder': _('Shahar, tuman...')}),
        }


class BookForm(forms.ModelForm):
    class Meta:
        model = Book
        fields = [
            'title',
            'author',
            'genres',
            'isbn',
            'cover',
            'description',
            'published_year',
            'total_copies',
            'available_copies',
        ]
        labels = {
            'title': _('Sarlavha'),
            'author': _('Muallif'),
            'genres': _('Janrlar'),
            'isbn': _('ISBN'),
            'cover': _('Kitob muqovasi'),
            'description': _('Tavsif'),
            'published_year': _('Nashr yili'),
            'total_copies': _('Jami nusxalar'),
            'available_copies': _('Mavjud nusxalar'),
        }
        widgets = {
            'description': forms.Textarea(attrs={'rows': 4}),
            'genres': forms.CheckboxSelectMultiple(),
        }


class ReviewForm(forms.ModelForm):
    RATING_CHOICES = [
        (5, '5 ★'),
        (4, '4 ★'),
        (3, '3 ★'),
        (2, '2 ★'),
        (1, '1 ★'),
    ]

    rating = forms.TypedChoiceField(
        choices=RATING_CHOICES,
        coerce=int,
        label=_('Baho'),
    )

    class Meta:
        model = Review
        fields = ['rating', 'comment']
        labels = {
            'rating': _('Baho'),
            'comment': _('Sharh'),
        }
        widgets = {
            'comment': forms.Textarea(
                attrs={'rows': 3, 'placeholder': _("Kitob haqida fikringizni yozing...")}
            ),
        }


class AuthorForm(forms.ModelForm):
    class Meta:
        model = Author
        fields = ['first_name', 'last_name', 'birth_date', 'death_date', 'bio']
        labels = {
            'first_name': _('Ism'),
            'last_name': _('Familiya'),
            'birth_date': _("Tug'ilgan sana"),
            'death_date': _('Vafot sanasi'),
            'bio': _('Biografiya'),
        }
        widgets = {
            'birth_date': forms.DateInput(attrs={'type': 'date'}),
            'death_date': forms.DateInput(attrs={'type': 'date'}),
            'bio': forms.Textarea(attrs={'rows': 4}),
        }


class GenreForm(forms.ModelForm):
    class Meta:
        model = Genre
        fields = ['name', 'description']
        labels = {
            'name': _('Janr nomi'),
            'description': _('Tavsif'),
        }
        widgets = {
            'description': forms.Textarea(attrs={'rows': 3}),
        }
