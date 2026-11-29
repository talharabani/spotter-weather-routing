from django.urls import path

from routing import views

urlpatterns = [
    path("api/health/", views.health, name="health"),
    path("api/routes/", views.plan_routes, name="plan_routes"),
]
