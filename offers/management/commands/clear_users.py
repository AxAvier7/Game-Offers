from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from offers.models import UserProfile, Notification


class Command(BaseCommand):
    help = "Delete all registered users (profiles and notifications included). Deals are kept."

    def add_arguments(self, parser):
        parser.add_argument(
            "--username",
            help="Delete only the user with this username",
        )
        parser.add_argument(
            "--keep",
            type=int,
            default=0,
            help="Keep the N most recent users (default 0 = delete all)",
        )

    def handle(self, *args, **options):
        users = User.objects.order_by("-date_joined")
        total = users.count()
        if total == 0:
            self.stdout.write(self.style.SUCCESS("No users to delete."))
            return

        if options["username"]:
            target = User.objects.filter(username=options["username"])
            if not target.exists():
                self.stdout.write(self.style.WARNING(f"User '{options['username']}' not found."))
                return
            deleted = target.count()
            target.delete()
            self.stdout.write(self.style.SUCCESS(f"Deleted {deleted} user(s)."))
            return

        keep = options["keep"]
        if keep > 0:
            to_delete = list(users[keep:])
        else:
            to_delete = list(users)

        if not to_delete:
            self.stdout.write(self.style.SUCCESS(f"Nothing to delete (kept {keep})."))
            return

        for user in to_delete:
            Notification.objects.filter(user=user).delete()
            if hasattr(user, "profile"):
                user.profile.delete()
            user.delete()

        self.stdout.write(
            self.style.SUCCESS(
                f"Deleted {len(to_delete)} user(s). {total - len(to_delete)} remain."
            )
        )