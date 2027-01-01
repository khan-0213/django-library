from django import template

from library.views import is_librarian as check_librarian

register = template.Library()


@register.simple_tag(takes_context=True)
def query_transform(context, **kwargs):
    """Mavjud GET parametrlarini saqlagan holda sahifa yoki filtr parametrlarini yangilaydi."""
    request = context.get('request')
    query = request.GET.copy() if request else {}
    for key, value in kwargs.items():
        if value is None or value == '':
            query.pop(key, None)
        else:
            query[key] = value
    return query.urlencode()


@register.filter
def user_is_librarian(user):
    return check_librarian(user)
