from django.core.management.base import BaseCommand
from offers.services.deal_fetcher import DealFetcher, create_deals_and_notify


class Command(BaseCommand):
    help = "Check all configured stores for new game deals"

    def handle(self, *args, **options):
        self.stdout.write(self.style.NOTICE("Starting deal check..."))

        fetcher = DealFetcher()
        games = fetcher.fetch_all_deals()
        new_deals = create_deals_and_notify(games)

        self.stdout.write(
            self.style.SUCCESS(
                f"Done! Found {len(games)} deals, {len(new_deals)} new alerts created."
            )
        )
