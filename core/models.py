from django.conf import settings
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models
User = settings.AUTH_USER_MODEL

class Business(models.Model):
    owner = models.ForeignKey(User, models.CASCADE)
    name = models.CharField(max_length=100)
    category = models.CharField(max_length=20, choices=[(c, c) for c in ("Salon", "Barbershop", "Photography", "Consulting")])
    city = models.CharField(max_length=80)
    timezone = models.CharField(max_length=50, default="Africa/Harare")
    opens = models.TimeField(default="08:00")
    closes = models.TimeField(default="17:00")
    description = models.TextField(blank=True, max_length=600)
    phone = models.CharField(max_length=30, blank=True, validators=[RegexValidator(r"^\+?[0-9 ]{7,20}$", "Use digits, spaces and an optional +.")])
    approved = models.BooleanField(default=False)
    closed_sundays = models.BooleanField(default=True)
    def __str__(self): return self.name

class Staff(models.Model):
    business = models.ForeignKey(Business, models.CASCADE, related_name="staff")
    name = models.CharField(max_length=80)
    active = models.BooleanField(default=True)
    shift_start = models.TimeField(null=True, blank=True)
    shift_end = models.TimeField(null=True, blank=True)
    def __str__(self): return self.name

class Service(models.Model):
    business = models.ForeignKey(Business, models.CASCADE, related_name="services")
    name = models.CharField(max_length=100)
    minutes = models.PositiveIntegerField()
    price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    currency = models.CharField(max_length=3, default="USD", choices=[(c, c) for c in ("USD", "ZWG", "ZAR", "GBP", "EUR")])

class Booking(models.Model):
    service = models.ForeignKey(Service, models.PROTECT)
    customer = models.ForeignKey(User, models.CASCADE)
    staff = models.ForeignKey(Staff, models.PROTECT, null=True, blank=True)
    start = models.DateTimeField()
    end = models.DateTimeField()
    cancelled = models.BooleanField(default=False)
    reminded = models.BooleanField(default=False)
    class Meta: ordering = ["start"]

class TimeOff(models.Model):
    staff = models.ForeignKey(Staff, models.CASCADE, related_name="leave")
    first = models.DateField()
    last = models.DateField()
    reason = models.CharField(max_length=100, blank=True)

class Review(models.Model):
    booking = models.OneToOneField(Booking, models.CASCADE, related_name="review")
    rating = models.PositiveSmallIntegerField(choices=[(i, "★" * i) for i in range(1, 6)])
    comment = models.TextField(blank=True, max_length=400)
    created = models.DateTimeField(auto_now_add=True)
