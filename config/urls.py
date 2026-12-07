from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="collection:index"), name="home"),
    path("accounts/", include("accounts.urls")),
    path("collection/", include("collection.urls")),
    path("listings/", include("trading.urls")),
    path("trades/", include("trading.trade_urls")),
    path("admin/", admin.site.urls),
]
