from django.urls import path

from . import views

app_name = "trading"

urlpatterns = [
    path("", views.index, name="index"),
    path("new/", views.create, name="create"),
    path("<int:pk>/", views.detail, name="detail"),
    path("<int:pk>/close/", views.close, name="close"),
    path("<int:pk>/offer/", views.make_offer_view, name="make_offer"),
    path("offers/<int:pk>/withdraw/", views.withdraw, name="withdraw_offer"),
    path("offers/<int:pk>/decline/", views.decline, name="decline_offer"),
    path("offers/<int:pk>/accept/", views.accept, name="accept_offer"),
]
