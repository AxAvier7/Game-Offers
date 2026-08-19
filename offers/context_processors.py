def unread_notifications_count(request):
    if request.user.is_authenticated:
        from .models import Notification
        count = Notification.objects.filter(user=request.user, read=False).count()
        return {"unread_count": count}
    return {}
