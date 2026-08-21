from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone


class Store(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    icon = models.CharField(max_length=50, default="store")
    color = models.CharField(max_length=7, default="#6c5ce7")
    image_url = models.URLField(blank=True, default="")
    base_url = models.URLField()
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class Game(models.Model):
    name = models.CharField(max_length=300)
    slug = models.SlugField(max_length=300)
    image_url = models.URLField(blank=True, default="")
    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name="games")
    normal_price = models.DecimalField(max_digits=10, decimal_places=2)
    current_price = models.DecimalField(max_digits=10, decimal_places=2)
    discount_percent = models.IntegerField(default=0)
    deal_url = models.URLField(blank=True, default="")
    is_on_sale = models.BooleanField(default=False)
    started_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    last_checked = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("slug", "store")
        ordering = ["-discount_percent", "-current_price"]

    def __str__(self):
        return f"{self.name} ({self.store.name})"

    @property
    def savings(self):
        return self.normal_price - self.current_price


class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    email = models.EmailField(blank=True, default="")
    stores = models.ManyToManyField(Store, blank=True, related_name="subscribers")
    min_discount_percent = models.IntegerField(default=10)
    include_free = models.BooleanField(default=True)
    email_notifications = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Profile of {self.user.username}"

    def get_notification_email(self):
        return self.email or self.user.email


class Deal(models.Model):
    game = models.ForeignKey(Game, on_delete=models.CASCADE, related_name="deals")
    original_price = models.DecimalField(max_digits=10, decimal_places=2)
    sale_price = models.DecimalField(max_digits=10, decimal_places=2)
    discount_percent = models.IntegerField()
    deal_url = models.URLField(blank=True, default="")
    found_at = models.DateTimeField(default=timezone.now)
    notified = models.BooleanField(default=False)

    class Meta:
        ordering = ["-found_at"]

    def __str__(self):
        return f"Deal: {self.game.name} -{self.discount_percent}%"


class Notification(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="notifications")
    deal = models.ForeignKey(Deal, on_delete=models.CASCADE, related_name="notifications")
    read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Notification for {self.user.username}: {self.deal.game.name}"
