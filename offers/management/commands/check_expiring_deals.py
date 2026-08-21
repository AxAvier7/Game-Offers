import logging
from datetime import timedelta
from django.core.management.base import BaseCommand
from django.core.mail import send_mail
from django.utils import timezone
from django.conf import settings
from offers.models import SavedDeal

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Check saved deals approaching expiry and send email alerts"

    def handle(self, *args, **options):
        now = timezone.now()
        saved = SavedDeal.objects.filter(
            email_sent=False,
            game__expires_at__isnull=False,
            game__expires_at__gt=now,
        ).select_related("user", "game", "game__store")

        sent = 0
        for s in saved:
            window = timedelta(minutes=s.notify_minutes)
            alert_at = s.game.expires_at - window

            if now >= alert_at:
                email = s.user.profile.get_notification_email()
                if not email:
                    continue

                game = s.game
                store = game.store
                try:
                    send_mail(
                        subject=f"Deal expiring soon: {game.name}",
                        message=(
                            f"Hi {s.user.username},\n\n"
                            f"The deal on {game.name} at {store.name} "
                            f"({game.discount_percent}% off — now ${game.current_price}) "
                            f"is expiring at {game.expires_at.strftime('%b %d, %Y at %I:%M %p')}.\n\n"
                            f"Don't miss it: {game.deal_url}\n\n"
                            f"— GameDeals"
                        ),
                        from_email=settings.DEFAULT_FROM_EMAIL,
                        recipient_list=[email],
                        fail_silently=False,
                    )
                    s.email_sent = True
                    s.save(update_fields=["email_sent"])
                    sent += 1
                    logger.info("Sent expiry alert to %s for %s", email, game.name)
                except Exception as e:
                    logger.error("Failed to send email to %s: %s", email, e)

        self.stdout.write(self.style.SUCCESS(f"Checked {saved.count()} saved deals, sent {sent} alerts"))
