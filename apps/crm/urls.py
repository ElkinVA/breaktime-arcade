"""Маршруты CRM (§2.16)."""

from __future__ import annotations

from django.urls import path

from apps.crm import views

app_name = "crm"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("step-up/", views.step_up, name="step_up"),
    path("staff/", views.staff_management, name="staff"),
    # Пользователи (клиентские аккаунты), §2.16.2.
    path("users/", views.users_list, name="users"),
    path("users/", views.users_list, name="users_list"),
    path("users/<uuid:user_id>/", views.user_detail, name="user_detail"),
    path("users/<uuid:user_id>/block/", views.user_block, name="user_block"),
    path("users/<uuid:user_id>/unblock/", views.user_unblock, name="user_unblock"),
    path("users/<uuid:user_id>/delete/", views.user_delete, name="user_delete"),
    path("users/<uuid:user_id>/export/", views.user_export, name="user_export"),
    path("analytics/", views.analytics_dashboard, name="analytics"),
    path("analytics/export/", views.analytics_export, name="analytics_export"),
    path("content/", views.content_overview, name="content"),
    path("content/translations/", views.content_translations, name="content_translations"),
    path(
        "content/translations/new/",
        views.content_translation_new,
        name="content_translation_new",
    ),
    path(
        "content/translations/<uuid:entry_id>/",
        views.content_translation,
        name="content_translation",
    ),
    path("content/pages/", views.content_pages, name="content_pages"),
    path("content/pages/new/", views.content_page_new, name="content_page_new"),
    path("content/pages/<uuid:page_id>/", views.content_page, name="content_page"),
    path("content/legal/", views.legal_documents, name="legal_documents"),
    path("content/legal/<uuid:document_id>/", views.legal_document, name="legal_document"),
    path(
        "content/legal/versions/<uuid:version_id>/",
        views.legal_version,
        name="legal_version",
    ),
    path(
        "content/legal/versions/<uuid:version_id>/publish/",
        views.legal_version_publish,
        name="legal_version_publish",
    ),
    # Жанры и теги (§2.16.2): CRUD, переводы, очередь «требует перевода».
    path("genres/", views.genres_list, name="genres"),
    path("genres/new/", views.genre_new, name="genre_new"),
    path("genres/<uuid:genre_id>/", views.genre_edit, name="genre_edit"),
    path("genres/<uuid:genre_id>/delete/", views.genre_delete, name="genre_delete"),
    path("tags/", views.tags_list, name="tags"),
    path("tags/new/", views.tag_new, name="tag_new"),
    path("tags/<uuid:tag_id>/", views.tag_edit, name="tag_edit"),
    path("tags/<uuid:tag_id>/delete/", views.tag_delete, name="tag_delete"),
    path("moderation/", views.moderation_queue, name="moderation"),
    path("moderation/complaints/", views.moderation_queue, name="complaints"),
    path(
        "moderation/ratings/<uuid:vote_id>/hide/",
        views.rating_hide,
        name="rating_hide",
    ),
    path(
        "moderation/ratings/<uuid:vote_id>/restore/",
        views.rating_restore,
        name="rating_restore",
    ),
    path(
        "moderation/complaints/<uuid:complaint_id>/assign/",
        views.complaint_assign,
        name="complaint_assign",
    ),
    path(
        "moderation/complaints/<uuid:complaint_id>/resolve/",
        views.complaint_resolve,
        name="complaint_resolve",
    ),
    path(
        "moderation/complaints/<uuid:complaint_id>/reject/",
        views.complaint_reject,
        name="complaint_reject",
    ),
    path("audit/", views.audit_log, name="audit"),
    path("games/reserved-hosts/", views.reserved_hosts, name="reserved_hosts"),
    path("games/", views.games_list, name="games"),
    path("seo/", views.seo_diagnostics, name="seo_diagnostics"),
    path("games/add/", views.wizard_upload, name="game_add"),
    path(
        "games/<uuid:game_id>/schedule/<uuid:schedule_id>/cancel/",
        views.game_cancel_schedule,
        name="game_cancel_schedule",
    ),
    path("games/<uuid:game_id>/", views.game_detail, name="game_detail"),
    path("games/<uuid:game_id>/publish/", views.game_publish, name="game_publish"),
    path("games/<uuid:game_id>/rollback/", views.game_rollback, name="game_rollback"),
    # Скачивание артефактов версии и отчётов (§2.14.1, §2.14.7, §2.16.3).
    path(
        "games/<uuid:game_id>/versions/<uuid:version_id>/package/",
        views.version_package_download,
        name="version_package",
    ),
    path(
        "games/<uuid:game_id>/versions/<uuid:version_id>/runtime/",
        views.version_runtime_download,
        name="version_runtime",
    ),
    path(
        "games/<uuid:game_id>/versions/<uuid:version_id>/reports/"
        "<str:report_kind>.<str:report_format>",
        views.version_report_download,
        name="version_report",
    ),
    # Мастер добавления/обновления игры (§2.14.5).
    path("wizard/", views.wizard_upload, name="wizard_upload"),
    path("wizard/upload/", views.wizard_upload, name="wizard_step1"),
    path("wizard/<uuid:draft_id>/", views.wizard_analysis, name="wizard_step2"),
    path("wizard/<uuid:draft_id>/analysis/", views.wizard_analysis, name="wizard_analysis"),
    path("wizard/<uuid:draft_id>/card/", views.wizard_card, name="wizard_card"),
    path("wizard/<uuid:draft_id>/step3/", views.wizard_card, name="wizard_step3"),
    path("wizard/<uuid:draft_id>/check/", views.wizard_check, name="wizard_check"),
    path("wizard/<uuid:draft_id>/step4/", views.wizard_check, name="wizard_step4"),
    path(
        "wizard/<uuid:draft_id>/manual-review/",
        views.wizard_manual_review,
        name="wizard_manual_review",
    ),
    path(
        "wizard/<uuid:draft_id>/conflicts/",
        views.wizard_conflict_decision,
        name="wizard_conflict_decision",
    ),
    path("wizard/<uuid:draft_id>/cancel/", views.wizard_cancel, name="wizard_cancel"),
    path("wizard/<uuid:draft_id>/preview/", views.wizard_preview, name="wizard_preview"),
    path("wizard/<uuid:draft_id>/publish/", views.wizard_publish, name="wizard_publish"),
    path("wizard/<uuid:draft_id>/step5/", views.wizard_publish, name="wizard_step5"),
    path("wizard/<uuid:draft_id>/report/", views.wizard_report, name="wizard_report"),
]
