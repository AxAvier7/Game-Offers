from django.core.management.base import BaseCommand
from offers.services.deal_fetcher import DealFetcher, create_deals_and_notify, get_subscribed_store_slugs


class Command(BaseCommand):
    help = "Check subscribed stores for new game deals"

    def handle(self, *args, **options):
        self.stdout.write(self.style.NOTICE("Starting deal check..."))

        store_slugs = get_subscribed_store_slugs()
        if not store_slugs:
            self.stdout.write(self.style.WARNING("No users have subscribed to any stores. Skipping."))
            return

        self.stdout.write(self.style.NOTICE(f"Checking stores: {', '.join(store_slugs)}"))

        fetcher = DealFetcher(store_slugs=store_slugs)
        games = fetcher.fetch_all_deals()
        new_deals = create_deals_and_notify(games)

        self.stdout.write(
            self.style.SUCCESS(
                f"Done! Found {len(games)} deals, {len(new_deals)} new alerts created."
            )
        )
