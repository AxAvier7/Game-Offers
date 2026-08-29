from django.urls import path
from . import views

urlpatterns = [
    path("", views.landing, name="landing"),
    path("register/", views.register_view, name="register"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("upcoming/", views.upcoming_deals, name="upcoming_deals"),
    path("stores/", views.store_selection, name="store_selection"),
    path("search/", views.search_games, name="search_games"),
    path("refresh/", views.refresh_deals, name="refresh_deals"),
    path("notifications/", views.notifications, name="notifications"),
    path("notifications/<int:notification_id>/read/", views.mark_notification_read, name="mark_notification_read"),
    path("notifications/mark-all-read/", views.mark_all_read, name="mark_all_read"),
    path("api/save-filter/", views.save_filter_preference, name="save_filter_preference"),
    path("api/deals/", views.deals_json, name="deals_json"),
    path("api/toggle-save/", views.toggle_save_deal, name="toggle_save_deal"),
    path("api/update-notify/", views.update_save_notify, name="update_save_notify"),
    path("api/clear-expired/", views.clear_expired_saved, name="clear_expired_saved"),
    path("watchlist/", views.watchlist, name="watchlist"),
]
