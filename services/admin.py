from django.contrib import admin

from .models import Category, Provider, ServiceRequest


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "icon")
    prepopulated_fields = {"slug": ("name",)}
    search_fields = ("name",)


@admin.register(Provider)
class ProviderAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "phone", "hourly_rate", "rating_avg",
                    "rating_count", "is_active")
    list_filter = ("category", "is_active")
    search_fields = ("name", "phone", "email")
    list_editable = ("is_active",)
    readonly_fields = ("rating_avg", "rating_count", "created_at")


@admin.register(ServiceRequest)
class ServiceRequestAdmin(admin.ModelAdmin):
    list_display = ("reference", "title", "customer", "provider", "status",
                    "urgency", "preferred_date", "created_at")
    list_filter = ("status", "urgency", "provider")
    search_fields = ("reference", "title", "description")
    readonly_fields = ("reference", "history", "created_at", "updated_at")
    date_hierarchy = "created_at"
