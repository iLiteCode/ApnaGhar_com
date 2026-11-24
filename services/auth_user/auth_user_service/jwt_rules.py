"""Which identity a successful login represents. Each rule returns (subject, role) or None. Never raises into the login flow."""


def customer_login(request, body):
    """/cust_api/user_login -> {'status': 1, 'message': 'Login successful', 'user': {... '_id': ...}}"""
    if body.get("status") != 1:
        return None
    user = body.get("user") or {}
    subject = user.get("_id") or user.get("id")
    return (str(subject), "customer") if subject else None


def admin_login(request, body):
    """/api/login/ -> {'token': '<DRF token key>'}; the admin identity is the user that owns that token."""
    key = body.get("token")
    if not key:
        return None
    from rest_framework.authtoken.models import Token
    token = Token.objects.select_related("user").get(key=key)
    return (token.user.username, "admin")
