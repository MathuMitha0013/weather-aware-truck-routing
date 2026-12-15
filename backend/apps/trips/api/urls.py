"""URL routing for /api/v1 endpoints."""

from django.urls import path

from .views import (
    analyze_routes_view,
    geocode_view,
    health_view,
    route_heatmap_view,
)

urlpatterns = [
    path("health", health_view, name="health"),
    path("geocode", geocode_view, name="geocode"),
    path("routes/analyze", analyze_routes_view, name="routes-analyze"),
    path("routes/heatmap", route_heatmap_view, name="routes-heatmap"),
]
