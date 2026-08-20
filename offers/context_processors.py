from django.conf import settings


def unread_notifications_count(request):
    if request.user.is_authenticated:
        from .models import Notification
        count = Notification.objects.filter(user=request.user, read=False).count()
        return {"unread_count": count, "deploy_version": settings.DEPLOY_VERSION}
    return {"deploy_version": settings.DEPLOY_VERSION}
