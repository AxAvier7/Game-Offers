from django.contrib import admin
from .models import Store, Game, UserProfile, Deal, Notification

admin.site.register(Store)
admin.site.register(Game)
admin.site.register(UserProfile)
admin.site.register(Deal)
admin.site.register(Notification)
