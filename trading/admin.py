from django.contrib import admin

from .models import Listing, Offer


@admin.register(Listing)
class ListingAdmin(admin.ModelAdmin):
    list_display = ("owner", "variant", "grading_company", "grade", "status", "created_at")
    list_filter = ("status", "grading_company")
    search_fields = ("owner__username", "variant__name", "variant__number")


@admin.register(Offer)
class OfferAdmin(admin.ModelAdmin):
    list_display = ("maker", "listing", "variant", "grading_company", "grade", "status")
    list_filter = ("status", "decline_reason", "grading_company")
    search_fields = ("maker__username", "variant__name", "variant__number")
