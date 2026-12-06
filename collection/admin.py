from django.contrib import admin

from .models import CollectionEntry


@admin.register(CollectionEntry)
class CollectionEntryAdmin(admin.ModelAdmin):
    list_display = ("owner", "variant", "grading_company", "grade", "quantity", "added_at")
    list_filter = ("grading_company",)
    search_fields = ("owner__username", "variant__name", "variant__number")
