"""Public identity for HTML pages and mail rendered without a request."""

from django import template
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email

register = template.Library()


@register.simple_tag
def portal_name() -> str:
    return str(settings.PORTAL_NAME)


@register.simple_tag
def public_support_email(translated_contact: str) -> str:
    """Display only a usable address. Never advertise a seed or example mailbox."""
    address = (settings.SUPPORT_EMAIL or translated_contact).strip()
    try:
        validate_email(address)
    except ValidationError:
        return ""
    domain = address.rsplit("@", 1)[-1].lower()
    if "." not in domain or domain.startswith("["):
        return ""
    reserved = (
        "test",
        "example",
        "invalid",
        "localhost",
        "example.com",
        "example.net",
        "example.org",
    )
    if any(domain == name or domain.endswith("." + name) for name in reserved):
        return ""
    return address
