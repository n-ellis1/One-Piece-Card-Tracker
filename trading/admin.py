from django.contrib import admin

from .models import Listing


@admin.register(Listing)
class ListingAdmin(admin.ModelAdmin):
    list_display = ("owner", "variant", "grading_company", "grade", "status", "created_at")
    list_filter = ("status", "grading_company")
    search_fields = ("owner__username", "variant__name", "variant__number")
