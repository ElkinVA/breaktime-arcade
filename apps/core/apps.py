from django.apps import AppConfig


class CoreConfig(AppConfig):
    name = "apps.core"
    label = "core"
    verbose_name = "Ядро платформы"

    def ready(self) -> None:
        # Importing registers the production legal-version system check.
        from apps.core import checks  # noqa: F401
