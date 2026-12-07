from django.urls import path

from . import trade_views

app_name = "trades"

urlpatterns = [
    path("<int:pk>/", trade_views.detail, name="detail"),
    path("<int:pk>/message/", trade_views.post_message, name="post_message"),
    path("<int:pk>/cancel/", trade_views.cancel, name="cancel"),
    path("<int:pk>/sent/", trade_views.sent, name="sent"),
    path("<int:pk>/received/", trade_views.received, name="received"),
    path("<int:pk>/received/undo/", trade_views.received_undo, name="received_undo"),
]
