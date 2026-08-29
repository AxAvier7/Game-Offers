from datetime import timedelta
from django import forms
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth import login
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.contrib import messages
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.db.models import Q, Avg
from django.core.mail import send_mail
from django.conf import settings
from django.utils import timezone
from django.core.cache import cache
from .models import Store, Game, UserProfile, Deal, Notification, SavedDeal
from .services.deal_fetcher import DealFetcher, create_deals_and_notify, get_or_create_stores, PC_STORE_SLUGS


def _check_expiring_deals():
    if cache.get("last_expiry_check"):
        return
    cache.set("last_expiry_check", True, 900)

    now = timezone.now()
    saved = SavedDeal.objects.filter(
        email_sent=False,
        game__expires_at__isnull=False,
        game__expires_at__gt=now,
    ).select_related("user", "game", "game__store", "user__profile")

    for s in saved:
        window = timedelta(minutes=s.notify_minutes)
        alert_at = s.game.expires_at - window
        if now >= alert_at:
            email = s.user.profile.get_notification_email()
            if not email:
                continue
            game = s.game
            try:
                send_mail(
                    subject=f"Deal expiring soon: {game.name}",
                    message=(
                        f"Hi {s.user.username},\n\n"
                        f"The deal on {game.name} at {game.store.name} "
                        f"({game.discount_percent}% off - now ${game.current_price}) "
                        f"is expiring at {game.expires_at.strftime('%b %d, %Y at %I:%M %p')}.\n\n"
                        f"Don't miss it: {game.deal_url}\n\n"
                        f"- GameDeals"
                    ),
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[email],
                    fail_silently=True,
                )
                s.email_sent = True
                s.save(update_fields=["email_sent"])
            except Exception:
                pass


class RegisterForm(UserCreationForm):
    email = forms.EmailField(required=True, label="Email")

    class Meta:
        model = User
        fields = ("username", "email", "password1", "password2")

    def clean_email(self):
        email = self.cleaned_data.get("email", "").strip().lower()
        if UserProfile.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("This email is already registered.")
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("This email is already registered.")
        return email


def landing(request):
    get_or_create_stores()
    stores = Store.objects.filter(is_active=True)
    games = Game.objects.filter(is_on_sale=True).select_related("store")

    user_discount = 0
    user_free = False
    if request.user.is_authenticated:
        profile = request.user.profile
        user_discount = profile.min_discount_percent
        user_free = profile.include_free

    show_free = request.GET.get("free") == "on" if "free" in request.GET else user_free
    min_discount = request.GET.get("discount") if "discount" in request.GET else str(user_discount)

    try:
        min_discount = int(min_discount)
    except (ValueError, TypeError):
        min_discount = 0

    now = timezone.now()
    games = games.filter(Q(expires_at__isnull=True) | Q(expires_at__gte=now))

    if show_free:
        games = games.filter(
            Q(current_price=0) | Q(discount_percent__gte=min_discount)
        )
    else:
        games = games.filter(discount_percent__gte=min_discount, current_price__gt=0)

    games = games.order_by("-discount_percent")
    paginator = Paginator(games, 60)
    page_obj = paginator.get_page(request.GET.get("page"))

    stats = {
        "total_games": Game.objects.filter(is_on_sale=True).count(),
        "free_games": Game.objects.filter(is_on_sale=True, current_price=0).count(),
        "total_stores": stores.count(),
        "avg_discount": 0,
    }
    avg = Game.objects.filter(is_on_sale=True, current_price__gt=0).aggregate(Avg("discount_percent"))
    stats["avg_discount"] = int(avg["discount_percent__avg"] or 0)

    return render(request, "offers/landing.html", {
        "stores": stores,
        "filtered_deals": page_obj.object_list,
        "page_obj": page_obj,
        "stats": stats,
        "current_discount": min_discount,
        "show_free": show_free,
    })


def register_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            try:
                user = User.objects.create_user(
                    username=form.cleaned_data["username"],
                    email=form.cleaned_data["email"],
                    password=form.cleaned_data["password1"],
                )
                profile = user.profile
                profile.email = form.cleaned_data["email"]
                profile.save()
            except IntegrityError:
                messages.error(request, "That email is already registered. Please use another one.")
                return redirect("register")
            login(request, user)
            messages.success(request, "Account created! Select your stores to get started.")
            return redirect("store_selection")
    else:
        form = RegisterForm()
    return render(request, "offers/register.html", {"form": form})


@login_required
def dashboard(request):
    _check_expiring_deals()
    profile = request.user.profile
    subscribed_stores = profile.stores.all()

    if "discount" in request.GET:
        try:
            display_discount = int(request.GET.get("discount"))
            display_discount = max(0, min(90, display_discount))
        except (ValueError, TypeError):
            display_discount = profile.min_discount_percent
    else:
        display_discount = profile.min_discount_percent

    if "free" in request.GET:
        show_free = request.GET.get("free") == "on"
    else:
        show_free = profile.include_free

    selected_store_slugs = request.GET.getlist("store")

    SORT_OPTIONS = {
        "discount_desc": ["-discount_percent"],
        "name_asc": ["name"],
        "name_desc": ["-name"],
        "store_asc": ["store__name", "-discount_percent"],
        "price_asc": ["current_price", "-discount_percent"],
        "price_desc": ["-current_price", "-discount_percent"],
        "end_asc": ["expires_at"],
        "end_desc": ["-expires_at"],
    }
    current_sort = request.GET.get("sort", "discount_desc")
    if current_sort not in SORT_OPTIONS:
        current_sort = "discount_desc"

    now = timezone.now()
    base = Game.objects.filter(
        is_on_sale=True,
        store__in=subscribed_stores,
    ).filter(Q(expires_at__isnull=True) | Q(expires_at__gte=now))

    if selected_store_slugs:
        base = base.filter(store__slug__in=selected_store_slugs)

    if show_free:
        deals = base.filter(
            Q(current_price=0) | Q(discount_percent__gte=display_discount)
        )
    else:
        deals = base.filter(
            discount_percent__gte=display_discount,
            current_price__gt=0,
        )

    deals = deals.select_related("store")

    if current_sort in ("end_asc", "end_desc"):
        with_expiry = deals.filter(expires_at__isnull=False)
        without_expiry = deals.filter(expires_at__isnull=True)
        ordered = list(with_expiry.order_by(*SORT_OPTIONS[current_sort]))
        ordered.extend(without_expiry)
        paginator = Paginator(ordered, 60)
    else:
        deals = deals.order_by(*SORT_OPTIONS[current_sort])
        paginator = Paginator(deals, 60)
    page_obj = paginator.get_page(request.GET.get("page"))

    notifications = Notification.objects.filter(
        user=request.user, read=False
    ).select_related("deal", "deal__game", "deal__game__store")[:20]

    unread_count = notifications.count()

    return render(request, "offers/dashboard.html", {
        "deals": page_obj.object_list,
        "page_obj": page_obj,
        "subscribed_stores": subscribed_stores,
        "notifications": notifications,
        "unread_count": unread_count,
        "profile": profile,
        "current_discount": display_discount,
        "show_free": show_free,
        "current_sort": current_sort,
        "selected_store_slugs": selected_store_slugs,
        "saved_game_ids": set(SavedDeal.objects.filter(user=request.user).values_list("game_id", flat=True)),
    })


@login_required
def store_selection(request):
    get_or_create_stores()
    stores = Store.objects.filter(is_active=True)
    profile = request.user.profile

    if request.method == "POST":
        selected_slugs = request.POST.getlist("stores")
        profile.stores.clear()
        for slug in selected_slugs:
            try:
                store = Store.objects.get(slug=slug)
                profile.stores.add(store)
            except Store.DoesNotExist:
                continue
        min_disc = request.POST.get("min_discount")
        if min_disc:
            profile.min_discount_percent = int(min_disc)
        profile.email_notifications = "email_notifications" in request.POST
        profile.include_free = "include_free" in request.POST

        new_email = request.POST.get("email", "").strip()
        if new_email:
            profile.email = new_email
            request.user.email = new_email
            request.user.save()

        profile.save()
        messages.success(request, "Store preferences updated!")
        return redirect("dashboard")

    return render(request, "offers/store_selection.html", {
        "stores": stores,
        "profile": profile,
        "pc_store_slugs": PC_STORE_SLUGS,
    })


@login_required
def search_games(request):
    query = request.GET.get("q", "").strip()
    results = []
    if query and len(query) >= 2:
        now = timezone.now()
        results = Game.objects.filter(
            Q(name__icontains=query) | Q(slug__icontains=query),
            is_on_sale=True,
        ).filter(Q(expires_at__isnull=True) | Q(expires_at__gte=now)).select_related("store").order_by("-discount_percent")[:30]
    saved_ids = set()
    if request.user.is_authenticated:
        saved_ids = set(SavedDeal.objects.filter(user=request.user).values_list("game_id", flat=True))
    return render(request, "offers/search.html", {
        "query": query,
        "results": results,
        "saved_game_ids": saved_ids,
    })


@login_required
@require_POST
def refresh_deals(request):
    profile = request.user.profile
    store_slugs = list(profile.stores.values_list("slug", flat=True))
    if not store_slugs:
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return JsonResponse({"status": "no_stores"})
        messages.warning(request, "Select at least one store first.")
        return redirect("store_selection")
    fetcher = DealFetcher(store_slugs=store_slugs)
    games = fetcher.fetch_all_deals()
    new_deals = create_deals_and_notify(games)
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return JsonResponse({"status": "ok", "deals": len(games), "new": len(new_deals)})
    messages.success(request, f"Refreshed! Found {len(games)} deals, {len(new_deals)} new alerts.")
    return redirect("dashboard")


@login_required
def notifications(request):
    notifications_list = Notification.objects.filter(
        user=request.user
    ).select_related("deal", "deal__game", "deal__game__store")[:100]
    return render(request, "offers/notifications.html", {
        "notifications": notifications_list,
    })


@login_required
@require_POST
def mark_notification_read(request, notification_id):
    notif = get_object_or_404(Notification, id=notification_id, user=request.user)
    notif.read = True
    notif.save()
    return JsonResponse({"status": "ok"})


@login_required
@require_POST
def mark_all_read(request):
    Notification.objects.filter(user=request.user, read=False).update(read=True)
    return JsonResponse({"status": "ok"})


@login_required
@require_POST
def save_filter_preference(request):
    profile = request.user.profile
    try:
        discount = int(request.POST.get("discount", 0))
        discount = max(0, min(90, discount))
    except (ValueError, TypeError):
        discount = 0
    profile.min_discount_percent = discount
    profile.include_free = request.POST.get("free") == "on"
    profile.save()
    return JsonResponse({"status": "ok", "min_discount": discount})


@login_required
def deals_json(request):
    profile = request.user.profile
    subscribed_stores = profile.stores.all()
    deals = Game.objects.filter(
        is_on_sale=True,
        store__in=subscribed_stores,
        discount_percent__gte=profile.min_discount_percent,
    ).select_related("store").order_by("-discount_percent")[:50]

    data = []
    for game in deals:
        data.append({
            "name": game.name,
            "store": game.store.name,
            "store_color": game.store.color,
            "normal_price": str(game.normal_price),
            "current_price": str(game.current_price),
            "discount_percent": game.discount_percent,
            "deal_url": game.deal_url,
            "image_url": game.image_url,
        })
    return JsonResponse({"deals": data})


@login_required
def upcoming_deals(request):
    profile = request.user.profile
    subscribed_stores = profile.stores.all()

    SORT_OPTIONS = {
        "discount_desc": ["-discount_percent"],
        "name_asc": ["name"],
        "name_desc": ["-name"],
        "store_asc": ["store__name", "-discount_percent"],
        "price_asc": ["current_price", "-discount_percent"],
        "price_desc": ["-current_price", "-discount_percent"],
        "end_asc": ["expires_at"],
        "end_desc": ["-expires_at"],
        "start_asc": ["started_at"],
        "start_desc": ["-started_at"],
    }
    current_sort = request.GET.get("sort", "start_asc")
    if current_sort not in SORT_OPTIONS:
        current_sort = "start_asc"

    now = timezone.now()
    deals = Game.objects.filter(
        is_on_sale=True,
        store__in=subscribed_stores,
        started_at__isnull=False,
        started_at__gte=now,
    ).filter(
        Q(expires_at__isnull=True) | Q(expires_at__gte=now)
    ).select_related("store")

    if current_sort in ("end_asc", "end_desc"):
        with_expiry = deals.filter(expires_at__isnull=False)
        without_expiry = deals.filter(expires_at__isnull=True)
        ordered = list(with_expiry.order_by(*SORT_OPTIONS[current_sort]))
        ordered.extend(without_expiry)
        paginator = Paginator(ordered, 60)
    else:
        deals = deals.order_by(*SORT_OPTIONS[current_sort])
        paginator = Paginator(deals, 60)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(request, "offers/upcoming.html", {
        "deals": page_obj.object_list,
        "page_obj": page_obj,
        "subscribed_stores": subscribed_stores,
        "current_sort": current_sort,
        "saved_game_ids": set(SavedDeal.objects.filter(user=request.user).values_list("game_id", flat=True)),
    })


@login_required
@require_POST
def toggle_save_deal(request):
    game_id = request.POST.get("game_id")
    notify_minutes = int(request.POST.get("notify_minutes", 60))

    valid_times = [0, 30, 60, 120, 360, 720, 1440]
    if notify_minutes not in valid_times:
        notify_minutes = 60

    try:
        game = Game.objects.get(id=game_id)
    except Game.DoesNotExist:
        return JsonResponse({"status": "error", "msg": "Game not found"}, status=404)

    if notify_minutes == 0:
        deleted, _ = SavedDeal.objects.filter(user=request.user, game=game).delete()
        return JsonResponse({"status": "removed"} if deleted else {"status": "not_found"})

    saved, created = SavedDeal.objects.get_or_create(
        user=request.user,
        game=game,
        defaults={"notify_minutes": notify_minutes},
    )

    if not created:
        if saved.notify_minutes == notify_minutes:
            saved.delete()
            return JsonResponse({"status": "removed"})
        else:
            saved.notify_minutes = notify_minutes
            saved.email_sent = False
            saved.save(update_fields=["notify_minutes", "email_sent"])
            return JsonResponse({"status": "updated", "notify_minutes": notify_minutes})
    else:
        return JsonResponse({"status": "saved", "notify_minutes": notify_minutes})


@login_required
@require_POST
def update_save_notify(request):
    saved_id = request.POST.get("saved_id")
    notify_minutes = int(request.POST.get("notify_minutes", 60))

    valid_times = [30, 60, 120, 360, 720, 1440]
    if notify_minutes not in valid_times:
        return JsonResponse({"status": "error"}, status=400)

    try:
        saved = SavedDeal.objects.get(id=saved_id, user=request.user)
    except SavedDeal.DoesNotExist:
        return JsonResponse({"status": "error"}, status=404)

    saved.notify_minutes = notify_minutes
    saved.email_sent = False
    saved.save(update_fields=["notify_minutes", "email_sent"])
    return JsonResponse({"status": "ok", "notify_minutes": notify_minutes})


@login_required
@require_POST
def clear_expired_saved(request):
    now = timezone.now()
    expired_saved = SavedDeal.objects.filter(
        user=request.user,
    ).filter(
        Q(game__is_on_sale=False) | Q(game__expires_at__lt=now),
    )
    deleted, _ = expired_saved.delete()
    return JsonResponse({"status": "ok", "deleted": deleted})


@login_required
def watchlist(request):
    saved = SavedDeal.objects.filter(
        user=request.user,
    ).select_related("game", "game__store").order_by("-created_at")

    now = timezone.now()
    active = []
    expired = []
    for s in saved:
        if s.game.is_on_sale and (s.game.expires_at is None or s.game.expires_at >= now):
            active.append(s)
        else:
            expired.append(s)

    return render(request, "offers/watchlist.html", {
        "active": active,
        "expired": expired,
    })
