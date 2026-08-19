from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.models import User
from offers.models import UserProfile


class EmailOrUsernameBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None:
            return None

        user = None
        try:
            user = User.objects.get(username=username)
        except User.DoesNotExist:
            try:
                profile = UserProfile.objects.get(email__iexact=username)
                user = profile.user
            except UserProfile.DoesNotExist:
                return None

        if user and user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
