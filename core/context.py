from datetime import timedelta
from django.utils import timezone
from .models import Booking
from .views import when

def reminders(request):
    if not request.user.is_authenticated:
        return {}
    now = timezone.now()
    soon = Booking.objects.filter(customer=request.user, cancelled=False, start__gt=now, start__lt=now + timedelta(hours=24))
    first = soon.select_related("service__business").first()
    return {"soon": first, "soon_when": when(first) if first else ""}
