def navigation(request):
    """Expose the logged-in user's role to every template (navbar)."""
    user = request.user
    provider = getattr(user, "provider_profile", None) if user.is_authenticated else None
    if not user.is_authenticated:
        role = "guest"
    elif provider:
        role = "provider"
    elif user.is_staff:
        role = "staff"
    else:
        role = "customer"
    return {"nav_role": role}
