from functools import wraps

from django.contrib import messages
from django.shortcuts import redirect


def get_user_role(user):
    if not user.is_authenticated:
        return None
    if user.is_superuser:
        return "ADMIN"
    if hasattr(user, "profile"):
        return user.profile.role
    return None


def role_required(*roles):
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            role = get_user_role(request.user)
            if role in roles:
                return view_func(request, *args, **kwargs)
            messages.error(request, "You are not authorized to perform this action.")
            return redirect("dashboard")

        return _wrapped

    return decorator
