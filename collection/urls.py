from django.urls import path

from . import views

app_name = "collection"

urlpatterns = [
    path("", views.my_collection, name="index"),
    path("add/search/", views.search, name="search"),
    path("add/confirm/", views.confirm, name="confirm"),
]
