from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"

    def ready(self):
        # Connects the Document post_save receivers (owned by P3).
        from . import signals  # noqa: F401
