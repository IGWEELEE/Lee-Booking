from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from core.models import Booking
from core.views import notify

class Command(BaseCommand):
    help = "Email customers about bookings in the next 24 hours. Run every hour."
    def handle(self, *args, **options):
        now = timezone.now()
        due = Booking.objects.filter(cancelled=False, reminded=False, start__gt=now, start__lt=now + timedelta(hours=24))
        for b in due.select_related("customer", "service__business"):
            notify(b.customer.email, "Reminder: your booking is tomorrow", b, "A reminder of your booking.")
            b.reminded = True
            b.save(update_fields=["reminded"])
        self.stdout.write(f"{due.count()} reminders handled")
