from .decorators import get_user_role
from .models import Notification


def ux_shell(request):
    if not request.user.is_authenticated:
        return {}

    announcements = Notification.objects.select_related("created_by").order_by("-created_at")[:6]
    return {
        "shell_role": get_user_role(request.user),
        "shell_recent_notifications": announcements,
    }
