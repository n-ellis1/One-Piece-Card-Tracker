from django.urls import path

from . import views

app_name = "collection"

urlpatterns = [
    path("", views.my_collection, name="index"),
    path("add/search/", views.search, name="search"),
    path("add/scan/", views.scan, name="scan"),
    path("add/scan/results/", views.scan_results, name="scan_results"),
    path("add/confirm/", views.confirm, name="confirm"),
    path("<int:pk>/", views.card_detail, name="detail"),
    path("<int:pk>/remove/", views.remove, name="remove"),
]
