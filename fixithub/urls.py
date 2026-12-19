"""URL configuration for the FixIt Hub project."""

from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "FixIt Hub administration"
admin.site.site_title = "FixIt Hub admin"
admin.site.index_title = "Manage categories, providers and service requests"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("django.contrib.auth.urls")),
    path("", include("services.urls")),
]
