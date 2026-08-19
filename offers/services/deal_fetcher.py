import requests
import logging
from datetime import datetime, timezone
from decimal import Decimal
from offers.models import Store, Game, Deal, Notification, UserProfile
from django.contrib.auth.models import User
from django.utils import timezone as django_tz

logger = logging.getLogger(__name__)

CHEAPSHARK_STORE_MAP = {
    "1": "steam",
    "7": "gog",
    "25": "epic-games",
    "2": "gog",
    "23": "humble-bundle",
    "21": "humble-bundle",
}

STORE_CONFIGS = {
    "steam": {
        "name": "Steam",
        "slug": "steam",
        "color": "#1b2838",
        "icon": "steam",
        "base_url": "https://store.steampowered.com",
    },
    "epic-games": {
        "name": "Epic Games Store",
        "slug": "epic-games",
        "color": "#0078f2",
        "icon": "epic",
        "base_url": "https://store.epicgames.com",
    },
    "gog": {
        "name": "GOG",
        "slug": "gog",
        "color": "#86328a",
        "icon": "gog",
        "base_url": "https://www.gog.com",
    },
    "playstation": {
        "name": "PlayStation Store",
        "slug": "playstation",
        "color": "#003791",
        "icon": "playstation",
        "base_url": "https://store.playstation.com",
    },
    "xbox": {
        "name": "Xbox / Microsoft Store",
        "slug": "xbox",
        "color": "#107c10",
        "icon": "xbox",
        "base_url": "https://www.xbox.com",
    },
    "nintendo": {
        "name": "Nintendo eShop",
        "slug": "nintendo",
        "color": "#e60012",
        "icon": "nintendo",
        "base_url": "https://www.nintendo.com",
    },
    "play-store": {
        "name": "Google Play Store",
        "slug": "play-store",
        "color": "#01875f",
        "icon": "playstore",
        "base_url": "https://play.google.com",
    },
    "apple-app-store": {
        "name": "Apple App Store",
        "slug": "apple-app-store",
        "color": "#0d96f6",
        "icon": "apple",
        "base_url": "https://www.apple.com/app-store",
    },
    "humble-bundle": {
        "name": "Humble Bundle",
        "slug": "humble-bundle",
        "color": "#c95329",
        "icon": "humble",
        "base_url": "https://www.humblebundle.com",
    },
}


def get_or_create_stores():
    stores = {}
    for slug, config in STORE_CONFIGS.items():
        store, _ = Store.objects.get_or_create(
            slug=slug,
            defaults={
                "name": config["name"],
                "color": config["color"],
                "icon": config["icon"],
                "base_url": config["base_url"],
            },
        )
        stores[slug] = store
    return stores


HEADERS = {
    "User-Agent": "GameDeals/1.0 (https://github.com/gamedeals)",
    "Accept": "application/json",
}


def _parse_cheapshark_expiry(expiry_val):
    if not expiry_val:
        return None
    try:
        ts = int(expiry_val)
        if ts <= 0:
            return None
        return datetime.fromtimestamp(ts, tz=timezone.utc)
    except (ValueError, TypeError, OSError):
        return None


def _cheapshark_store_ids_for_slugs(target_slugs):
    reverse = {}
    for cs_id, slug in CHEAPSHARK_STORE_MAP.items():
        if slug in target_slugs:
            reverse[slug] = cs_id
    result = set()
    for slug in target_slugs:
        if slug in reverse:
            result.add(reverse[slug])
    return result


class DealFetcher:
    def __init__(self, store_slugs=None):
        self.stores = get_or_create_stores()
        self.store_slugs = store_slugs

    def _should_fetch(self, slug):
        if self.store_slugs is None:
            return True
        return slug in self.store_slugs

    def fetch_steam_deals(self):
        if not self._should_fetch("steam"):
            return []
        deals = []
        try:
            url = "https://store.steampowered.com/api/featuredcategories"
            resp = requests.get(url, headers=HEADERS, timeout=15)
            resp.raise_for_status()
            data = resp.json()

            for category_name in ["specials", "top_sellers", "new_releases"]:
                category = data.get(category_name, {})
                items = category.get("items", [])
                for item in items[:20]:
                    name = item.get("name", "")
                    final_price = item.get("final_price", 0) / 100
                    initial_price = item.get("initial_price", 0) / 100
                    discount = item.get("discount_percent", 0)

                    if discount > 0 and initial_price > 0:
                        app_id = item.get("id", "")
                        slug = f"steam-{app_id}"
                        image_url = f"https://cdn.akamai.steamstatic.com/steam/apps/{app_id}/header.jpg"
                        deal_url = f"https://store.steampowered.com/app/{app_id}"

                        game, created = Game.objects.update_or_create(
                            slug=slug,
                            store=self.stores["steam"],
                            defaults={
                                "name": name,
                                "normal_price": Decimal(str(initial_price)),
                                "current_price": Decimal(str(final_price)),
                                "discount_percent": discount,
                                "deal_url": deal_url,
                                "is_on_sale": True,
                                "image_url": image_url,
                            },
                        )
                        deals.append(game)
        except Exception as e:
            logger.error(f"Error fetching Steam deals: {e}")
        return deals

    def fetch_cheapshark_deals(self):
        if not self.store_slugs:
            target_slugs = set(CHEAPSHARK_STORE_MAP.values())
        else:
            target_slugs = set(self.store_slugs) & set(CHEAPSHARK_STORE_MAP.values())

        if not target_slugs:
            return []

        deals = []
        try:
            url = "https://www.cheapshark.com/api/1.0/deals?upperPrice=60&pageSize=30"
            resp = requests.get(url, headers=HEADERS, timeout=15)
            resp.raise_for_status()
            data = resp.json()

            for deal in data:
                title = deal.get("title", "")
                sale_price = float(deal.get("salePrice", 0))
                normal_price = float(deal.get("normalPrice", 0))
                savings = float(deal.get("savings", 0))
                thumb = deal.get("thumb", "")
                steam_app_id = deal.get("steamAppID", "")
                store_id_val = str(deal.get("storeID", ""))
                deal_url = deal.get("dealID", "")
                expiry_raw = deal.get("expiry", None)

                if savings < 10:
                    continue

                store_slug = CHEAPSHARK_STORE_MAP.get(store_id_val, None)
                if not store_slug or store_slug not in target_slugs:
                    continue

                discount = int(savings)
                expires_at = _parse_cheapshark_expiry(expiry_raw)

                if steam_app_id and store_slug == "steam":
                    slug = f"steam-{steam_app_id}"
                    image_url = f"https://cdn.akamai.steamstatic.com/steam/apps/{steam_app_id}/header.jpg"
                    full_deal_url = f"https://store.steampowered.com/app/{steam_app_id}"
                else:
                    slug = f"{store_slug}-{deal_url.replace('/', '-')}"[:300]
                    image_url = thumb
                    full_deal_url = f"https://www.cheapshark.com/redirect?dealID={deal_url}"

                defaults = {
                    "name": title,
                    "normal_price": Decimal(str(normal_price)),
                    "current_price": Decimal(str(sale_price)),
                    "discount_percent": discount,
                    "deal_url": full_deal_url,
                    "is_on_sale": True,
                    "image_url": image_url,
                }
                if expires_at:
                    defaults["expires_at"] = expires_at

                game, created = Game.objects.update_or_create(
                    slug=slug,
                    store=self.stores[store_slug],
                    defaults=defaults,
                )
                deals.append(game)
        except Exception as e:
            logger.error(f"Error fetching CheapShark deals: {e}")
        return deals

    def fetch_all_deals(self):
        all_games = []

        if self._should_fetch("steam"):
            logger.info("Fetching Steam deals...")
            all_games.extend(self.fetch_steam_deals())

        logger.info("Fetching CheapShark deals (filtered stores)...")
        all_games.extend(self.fetch_cheapshark_deals())

        logger.info(f"Total deals found: {len(all_games)}")
        return all_games


def get_subscribed_store_slugs():
    slugs = set()
    for profile in UserProfile.objects.prefetch_related("stores").all():
        for store in profile.stores.all():
            slugs.add(store.slug)
    return slugs


def create_deals_and_notify(games):
    new_deals = []
    for game in games:
        deal, created = Deal.objects.get_or_create(
            game=game,
            sale_price=game.current_price,
            defaults={
                "original_price": game.normal_price,
                "discount_percent": game.discount_percent,
                "deal_url": game.deal_url,
            },
        )
        if created:
            new_deals.append(deal)

    if new_deals:
        subscribers = UserProfile.objects.filter(
            email_notifications=True
        ).select_related("user")

        for profile in subscribers:
            subscribed_stores = profile.stores.all()
            for deal in new_deals:
                if deal.game.store in subscribed_stores:
                    if deal.discount_percent >= profile.min_discount_percent:
                        Notification.objects.get_or_create(
                            user=profile.user,
                            deal=deal,
                        )

    return new_deals
