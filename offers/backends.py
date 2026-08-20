import logging

from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.models import User
from offers.models import UserProfile

logger = logging.getLogger(__name__)


class EmailOrUsernameBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None:
            return None

        username = username.strip()
        user = None
        found_by = None

        try:
            user = User.objects.get(username__iexact=username)
            found_by = "username"
        except User.DoesNotExist:
            pass
        except User.MultipleObjectsReturned:
            pass

        if user is None:
            try:
                user = User.objects.get(email__iexact=username)
                found_by = "user email"
            except (User.DoesNotExist, User.MultipleObjectsReturned):
                pass

        if user is None:
            try:
                user = UserProfile.objects.get(email__iexact=username).user
                found_by = "profile email"
            except (UserProfile.DoesNotExist, UserProfile.MultipleObjectsReturned):
                pass

        if user is None:
            logger.warning(f"[AUTH] Login failed for '{username}': user not found in DB")
            return None

        password_ok = user.check_password(password)
        active_ok = self.user_can_authenticate(user)
        if not password_ok:
            logger.warning(
                f"[AUTH] Login failed for '{username}': found by {found_by}, "
                f"password mismatch (user pk={user.pk}, is_active={user.is_active})"
            )
            return None
        if not active_ok:
            logger.warning(
                f"[AUTH] Login failed for '{username}': found by {found_by}, "
                f"account inactive (user pk={user.pk})"
            )
            return None

        logger.info(f"[AUTH] Login OK for '{username}' (found by {found_by})")
        return user