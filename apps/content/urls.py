from __future__ import annotations

from django.urls import path

from . import legal_views, views

app_name = "content"

urlpatterns = [
    path("pages/<slug:slug>/", views.page_detail, name="page"),
    path(
        "legal/terms/",
        legal_views.legal_document,
        {"document_slug": "terms"},
        name="legal_terms",
    ),
    path(
        "legal/privacy/",
        legal_views.legal_document,
        {"document_slug": "privacy"},
        name="legal_privacy",
    ),
]
