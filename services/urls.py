from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("signup/", views.signup, name="signup"),
    path("dashboard/", views.dashboard, name="dashboard"),
    # Functionality 1 - provider catalogue
    path("providers/", views.provider_list, name="provider_list"),
    path("providers/new/", views.provider_create, name="provider_create"),
    path("providers/<str:pk>/", views.provider_detail, name="provider_detail"),
    path("providers/<str:pk>/edit/", views.provider_edit, name="provider_edit"),
    path("providers/<str:pk>/delete/", views.provider_delete, name="provider_delete"),
    # Functionality 2 - service requests
    path("requests/new/", views.request_create, name="request_create"),
    path("requests/<str:pk>/", views.request_detail, name="request_detail"),
    path("requests/<str:pk>/edit/", views.request_edit, name="request_edit"),
    path("requests/<str:pk>/cancel/", views.request_cancel, name="request_cancel"),
    path("requests/<str:pk>/delete/", views.request_delete, name="request_delete"),
    # Functionality 3 - provider workflow
    path("requests/<str:pk>/status/", views.request_update_status, name="request_update_status"),
    # Functionality 4 - reviews
    path("requests/<str:pk>/review/", views.request_review, name="request_review"),
    # Staff analytics
    path("insights/", views.db_insights, name="db_insights"),
]
