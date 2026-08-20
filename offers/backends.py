from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.models import User
from offers.models import UserProfile


class EmailOrUsernameBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None:
            return None

        username = username.strip()
        user = None

        try:
            user = User.objects.get(username__iexact=username)
        except User.DoesNotExist:
            pass
        except User.MultipleObjectsReturned:
            pass

        if user is None:
            try:
                user = User.objects.get(email__iexact=username)
            except (User.DoesNotExist, User.MultipleObjectsReturned):
                pass

        if user is None:
            try:
                user = UserProfile.objects.get(email__iexact=username).user
            except (UserProfile.DoesNotExist, UserProfile.MultipleObjectsReturned):
                pass

        if user is None:
            return None

        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None