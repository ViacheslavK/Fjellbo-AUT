"""Root URL configuration for Fjellbo."""

from django.urls import path, re_path

from apps.payments.views import card_frame
from config.api import api
from config.spa import spa_index

urlpatterns = [
    path("api/", api.urls),
    path("payments/card-frame", card_frame, name="payment-card-frame"),
    re_path(r"^(?!api/|payments/card-frame)(?P<path>.*)$", spa_index, name="spa-index"),
]
