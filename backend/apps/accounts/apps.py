from django.apps import AppConfig

from config.db import register_db_signals


class AccountsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.accounts"

    def ready(self) -> None:
        register_db_signals()
