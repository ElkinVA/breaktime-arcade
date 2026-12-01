from __future__ import annotations

from django.urls import path

from . import views

app_name = "content"

urlpatterns = [
    path("pages/<slug:slug>/", views.page_detail, name="page"),
    path("legal/<slug:slug>/", views.legal_detail, name="legal"),
]
