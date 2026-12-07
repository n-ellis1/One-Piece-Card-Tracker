from django.urls import path

from . import trade_views

app_name = "trades"

urlpatterns = [
    path("<int:pk>/", trade_views.detail, name="detail"),
    path("<int:pk>/message/", trade_views.post_message, name="post_message"),
    path("<int:pk>/cancel/", trade_views.cancel, name="cancel"),
]
