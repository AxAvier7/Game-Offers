import re
import requests
import logging
import urllib.parse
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
    "23": "humble-bundle",
    "21": "humble-bundle",
}

PC_STORE_SLUGS = [
    "steam",
    "epic-games",
    "gog",
    "microsoft-store",
    "ea-app",
    "ubisoft-connect",
    "battlenet",
    "itch-io",
    "humble-bundle",
]

STORE_CONFIGS = {
    "steam": {
        "name": "Steam",
        "slug": "steam",
        "color": "#1b2838",
        "icon": "steam",
        "image_url": "/static/img/stores/steam.svg",
        "base_url": "https://store.steampowered.com",
    },
    "epic-games": {
        "name": "Epic Games Store",
        "slug": "epic-games",
        "color": "#0078f2",
        "icon": "epic",
        "image_url": "/static/img/stores/epic-games.svg",
        "base_url": "https://store.epicgames.com",
    },
    "gog": {
        "name": "GOG",
        "slug": "gog",
        "color": "#86328a",
        "icon": "gog",
        "image_url": "/static/img/stores/gog.svg",
        "base_url": "https://www.gog.com",
    },
    "playstation": {
        "name": "PlayStation Store",
        "slug": "playstation",
        "color": "#003791",
        "icon": "playstation",
        "image_url": "/static/img/stores/playstation.svg",
        "base_url": "https://store.playstation.com",
    },
    "xbox": {
        "name": "Xbox / Microsoft Store",
        "slug": "xbox",
        "color": "#107c10",
        "icon": "xbox",
        "image_url": "/static/img/stores/xbox.svg",
        "base_url": "https://www.xbox.com",
    },
    "microsoft-store": {
        "name": "Microsoft Store",
        "slug": "microsoft-store",
        "color": "#0078d4",
        "icon": "microsoft",
        "image_url": "/static/img/stores/microsoft-store.svg",
        "base_url": "https://www.microsoft.com/store",
    },
    "nintendo": {
        "name": "Nintendo eShop",
        "slug": "nintendo",
        "color": "#e60012",
        "icon": "nintendo",
        "image_url": "/static/img/stores/nintendo.svg",
        "base_url": "https://www.nintendo.com",
    },
    "play-store": {
        "name": "Google Play Store",
        "slug": "play-store",
        "color": "#01875f",
        "icon": "playstore",
        "image_url": "/static/img/stores/play-store.svg",
        "base_url": "https://play.google.com",
    },
    "apple-app-store": {
        "name": "Apple App Store",
        "slug": "apple-app-store",
        "color": "#0d96f6",
        "icon": "apple",
        "image_url": "/static/img/stores/apple-app-store.svg",
        "base_url": "https://www.apple.com/app-store",
    },
    "ea-app": {
        "name": "EA App",
        "slug": "ea-app",
        "color": "#fa6308",
        "icon": "ea",
        "image_url": "/static/img/stores/ea-app.svg",
        "base_url": "https://www.ea.com/ea-app",
    },
    "ubisoft-connect": {
        "name": "Ubisoft Connect",
        "slug": "ubisoft-connect",
        "color": "#000000",
        "icon": "ubisoft",
        "image_url": "/static/img/stores/ubisoft-connect.svg",
        "base_url": "https://store.ubisoft.com",
    },
    "battlenet": {
        "name": "Battle.net",
        "slug": "battlenet",
        "color": "#148eff",
        "icon": "battlenet",
        "image_url": "/static/img/stores/battlenet.svg",
        "base_url": "https://shop.battle.net",
    },
    "itch-io": {
        "name": "itch.io",
        "slug": "itch-io",
        "color": "#fa5c5c",
        "icon": "itch",
        "image_url": "/static/img/stores/itch-io.svg",
        "base_url": "https://itch.io",
    },
    "epic-games-mobile": {
        "name": "Epic Games Store Móvil",
        "slug": "epic-games-mobile",
        "color": "#005fcc",
        "icon": "epic-mobile",
        "image_url": "/static/img/stores/epic-games-mobile.svg",
        "base_url": "https://store.epicgames.com",
    },
    "humble-bundle": {
        "name": "Humble Bundle",
        "slug": "humble-bundle",
        "color": "#c95329",
        "icon": "humble",
        "image_url": "/static/img/stores/humble-bundle.svg",
        "base_url": "https://www.humblebundle.com",
    },
}


def get_or_create_stores():
    stores = {}
    for slug, config in STORE_CONFIGS.items():
        store, created = Store.objects.get_or_create(
            slug=slug,
            defaults={
                "name": config["name"],
                "color": config["color"],
                "icon": config["icon"],
                "image_url": config.get("image_url", ""),
                "base_url": config["base_url"],
            },
        )
        if not created and not store.image_url:
            store.image_url = config.get("image_url", "")
            store.save(update_fields=["image_url"])
        stores[slug] = store
    return stores


HEADERS = {
    "User-Agent": "GameDeals/1.0 (https://github.com/gamedeals)",
    "Accept": "application/json",
}


def _slugify_title(title):
    s = title.lower().strip()
    s = re.sub(r"[^\w\s-]", "", s)
    s = re.sub(r"[\s_]+", "-", s)
    s = re.sub(r"-+", "-", s)
    return s.strip("-")


def _gog_slug(title):
    s = title.lower().strip()
    s = re.sub(r"[^\w\s]", "", s)
    s = re.sub(r"\s+", "_", s)
    return s.strip("_")


def _build_official_url(store_slug, game_title, steam_app_id=None):
    q = urllib.parse.quote(game_title)
    slug = _slugify_title(game_title)

    if store_slug == "steam" and steam_app_id:
        return f"https://store.steampowered.com/app/{steam_app_id}"
    if store_slug == "steam":
        return f"https://store.steampowered.com/search/?term={q}"
    if store_slug == "gog":
        return f"https://www.gog.com/en/game/{_gog_slug(game_title)}"
    if store_slug == "epic-games":
        return f"https://store.epicgames.com/en-US/browse?q={q}&sortBy=relevancy"
    if store_slug == "playstation":
        return f"https://store.playstation.com/search/{q}"
    if store_slug == "xbox":
        return f"https://www.xbox.com/en-US/search?q={q}"
    if store_slug == "microsoft-store":
        return f"https://www.microsoft.com/store/search?q={q}"
    if store_slug == "nintendo":
        return f"https://www.nintendo.com/us/search/#q={q}"
    if store_slug == "humble-bundle":
        return f"https://www.humblebundle.com/store/search?search={q}"
    if store_slug == "ea-app":
        return f"https://www.ea.com/games/library"
    if store_slug == "ubisoft-connect":
        return f"https://store.ubisoft.com/search?q={q}"
    if store_slug == "battlenet":
        return f"https://shop.battle.net/search?q={q}"
    if store_slug == "itch-io":
        return f"https://itch.io/games?q={q}"
    if store_slug == "epic-games-mobile":
        return f"https://store.epicgames.com/en-US/browse?q={q}&sortBy=relevancy"
    if store_slug == "play-store":
        return f"https://play.google.com/store/search?q={q}"
    if store_slug == "apple-app-store":
        return f"https://apps.apple.com/search?term={q}"
    return None


def _parse_unix_ts(ts_val):
    if not ts_val:
        return None
    try:
        ts = int(ts_val)
        if ts <= 0:
            return None
        return datetime.fromtimestamp(ts, tz=timezone.utc)
    except (ValueError, TypeError, OSError):
        return None


class DealFetcher:
    def __init__(self, store_slugs=None):
        self.stores = get_or_create_stores()
        self.store_slugs = store_slugs

    def _should_fetch(self, slug):
        if self.store_slugs is None:
            return True
        return slug in self.store_slugs

    def _set_started_at(self, game, created):
        if created or game.started_at is None:
            game.started_at = django_tz.now()
            game.save(update_fields=["started_at"])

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
                    initial_price = item.get("original_price", 0) / 100
                    discount = item.get("discount_percent", 0)

                    if discount > 0 and initial_price > 0:
                        app_id = item.get("id", "")
                        slug = f"steam-{app_id}"
                        image_url = item.get(
                            "header_image",
                            f"https://cdn.akamai.steamstatic.com/steam/apps/{app_id}/header.jpg",
                        )
                        deal_url = f"https://store.steampowered.com/app/{app_id}"
                        expires_at = _parse_unix_ts(item.get("discount_expiration"))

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
                                "expires_at": expires_at,
                            },
                        )
                        self._set_started_at(game, created)
                        deals.append(game)
        except Exception as e:
            logger.error(f"Error fetching Steam deals: {e}")
        return deals

    def fetch_steam_search_deals(self, pages=2):
        if not self._should_fetch("steam"):
            return []
        deals = []
        try:
            for page in range(pages):
                url = (
                    "https://store.steampowered.com/search/results/"
                    f"?specials=1&filter=topsellers&cc=US&l=english&count=50&start={page * 50}"
                )
                resp = requests.get(
                    url, headers={**HEADERS, "X-Requested-With": "XMLHttpRequest"}, timeout=15
                )
                resp.raise_for_status()
                html = resp.text

                blocks = re.split(r'<a href="https://store\.steampowered\.com/app/', html)
                for block in blocks[1:]:
                    m_id = re.match(r"(\d+)", block)
                    if not m_id:
                        continue
                    app_id = m_id.group(1)

                    m_name = re.search(r'<span class="title">([^<]+)</span>', block)
                    m_final = re.search(r'data-price-final="(\d+)"', block)
                    m_discount = re.search(r'data-discount="(\d+)"', block)
                    m_img = re.search(r'<img src="([^"]+)"', block)

                    if not (m_name and m_final and m_discount):
                        continue

                    name = m_name.group(1).strip()
                    final_price = int(m_final.group(1)) / 100
                    discount = int(m_discount.group(1))

                    if discount <= 0 or final_price <= 0:
                        continue

                    initial_price = round(final_price / (1 - discount / 100), 2)
                    slug = f"steam-{app_id}"
                    image_url = m_img.group(1) if m_img else ""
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
                    self._set_started_at(game, created)
                    deals.append(game)
        except Exception as e:
            logger.error(f"Error fetching Steam search deals: {e}")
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
            for page in range(1, 3):
                url = (
                    "https://www.cheapshark.com/api/1.0/deals"
                    f"?pageSize=60&page={page}&sortBy=DealRating"
                )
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
                    deal_id = deal.get("dealID", "")
                    expiry_raw = deal.get("expiry", None)

                    if savings < 5:
                        continue

                    store_slug = CHEAPSHARK_STORE_MAP.get(store_id_val, None)
                    if not store_slug or store_slug not in target_slugs:
                        continue

                    discount = int(savings)
                    expires_at = _parse_unix_ts(expiry_raw)

                    if steam_app_id and store_slug == "steam":
                        slug = f"steam-{steam_app_id}"
                        image_url = f"https://cdn.akamai.steamstatic.com/steam/apps/{steam_app_id}/header.jpg"
                        deal_url = f"https://store.steampowered.com/app/{steam_app_id}"
                    else:
                        slug = f"{store_slug}-{deal_id}"[:300]
                        image_url = thumb
                        deal_url = _build_official_url(store_slug, title, steam_app_id)

                    defaults = {
                        "name": title,
                        "normal_price": Decimal(str(normal_price)),
                        "current_price": Decimal(str(sale_price)),
                        "discount_percent": discount,
                        "deal_url": deal_url,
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
                    self._set_started_at(game, created)
                    deals.append(game)
        except Exception as e:
            logger.error(f"Error fetching CheapShark deals: {e}")
        return deals

    def fetch_all_deals(self):
        all_games = []
        fetched_slugs = set()

        if self._should_fetch("steam"):
            logger.info("Fetching Steam deals...")
            all_games.extend(self.fetch_steam_deals())
            logger.info("Fetching Steam search deals...")
            all_games.extend(self.fetch_steam_search_deals())
            fetched_slugs.add("steam")

        logger.info("Fetching CheapShark deals (filtered stores)...")
        all_games.extend(self.fetch_cheapshark_deals())
        if self.store_slugs is None:
            fetched_slugs.update(CHEAPSHARK_STORE_MAP.values())
        else:
            fetched_slugs.update(set(self.store_slugs) & set(CHEAPSHARK_STORE_MAP.values()))

        now = django_tz.now()

        expired = Game.objects.filter(is_on_sale=True, expires_at__lt=now)
        expired_count = expired.count()
        expired.update(is_on_sale=False, started_at=None)
        if expired_count:
            logger.info(f"Marked {expired_count} expired deals as no longer on sale")

        if fetched_slugs:
            updated_keys = {(g.store.slug, g.slug) for g in all_games}
            stale = Game.objects.filter(store__slug__in=fetched_slugs, is_on_sale=True)
            count = 0
            for game in stale:
                if (game.store.slug, game.slug) not in updated_keys:
                    game.is_on_sale = False
                    game.started_at = None
                    game.save(update_fields=["is_on_sale", "started_at"])
                    count += 1
            if count:
                logger.info(f"Marked {count} stale games as no longer on sale")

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