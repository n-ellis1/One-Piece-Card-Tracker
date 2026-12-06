from django.contrib import admin

from .models import CardVariant


@admin.register(CardVariant)
class CardVariantAdmin(admin.ModelAdmin):
    list_display = ("name", "number", "set_name", "rarity", "finish", "provider", "is_demo")
    list_filter = ("provider", "is_demo")
    search_fields = ("name", "number")
