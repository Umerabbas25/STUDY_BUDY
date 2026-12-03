"""Small presentation helpers used by the StudyBud design system."""

from django import template

register = template.Library()


@register.inclusion_tag("partials/avatar.html")
def user_avatar(user, size="md"):
    """Render a deterministic initials avatar (no external image needed)."""
    name = ""
    if user is not None:
        name = (
            getattr(user, "username", None)
            or getattr(user, "name", None)
            or getattr(user, "get_username", lambda: "")()
            or ""
        )
    name = str(name)

    parts = name.replace("_", " ").replace("-", " ").replace(".", " ").split()
    if len(parts) >= 2:
        initials = (parts[0][0] + parts[1][0]).upper()
    elif parts:
        initials = parts[0][:2].upper()
    else:
        initials = "?"

    # Stable "colour" per username.
    tone = (sum(ord(ch) for ch in name) % 6) + 1

    return {
        "initials": initials,
        "tone": tone,
        "size": size,
        "name": name,
    }
