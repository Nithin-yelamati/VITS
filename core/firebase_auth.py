import json
import importlib
from functools import wraps

from django.conf import settings
from django.http import JsonResponse

_FIREBASE_READY = False


def initialize_firebase():
    """Initialize firebase-admin once if credentials are configured."""
    global _FIREBASE_READY
    if _FIREBASE_READY:
        return True

    credentials_json = getattr(settings, "FIREBASE_CREDENTIALS_JSON", "")
    credentials_file = getattr(settings, "FIREBASE_CREDENTIALS_FILE", "")

    if not credentials_json and not credentials_file:
        return False

    try:
        firebase_admin = importlib.import_module("firebase_admin")
        credentials = importlib.import_module("firebase_admin.credentials")
    except Exception:
        return False

    try:
        if credentials_json:
            payload = json.loads(credentials_json)
            cred = credentials.Certificate(payload)
        else:
            cred = credentials.Certificate(credentials_file)

        if not firebase_admin._apps:
            firebase_admin.initialize_app(cred)
    except Exception:
        return False

    _FIREBASE_READY = True
    return True


def verify_firebase_token(id_token):
    """Return decoded Firebase user claims or None when invalid/unconfigured."""
    if not id_token:
        return None

    if not initialize_firebase():
        return None

    try:
        auth = importlib.import_module("firebase_admin.auth")

        return auth.verify_id_token(id_token)
    except Exception:
        return None


def extract_bearer_token(request):
    """Extract Firebase ID token from Authorization: Bearer <token>."""
    auth_header = request.headers.get("Authorization", "").strip()
    if not auth_header.startswith("Bearer "):
        return ""
    return auth_header.split(" ", 1)[1].strip()


def firebase_auth_required(view_func):
    """Protect an API view with Firebase token verification."""
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        token = extract_bearer_token(request)
        if not token:
            return JsonResponse({"detail": "Authentication required."}, status=401)

        claims = verify_firebase_token(token)
        if not claims:
            return JsonResponse({"detail": "Invalid or expired token."}, status=401)

        request.firebase_user = {
            "uid": claims.get("uid"),
            "email": claims.get("email"),
        }
        return view_func(request, *args, **kwargs)

    return _wrapped
