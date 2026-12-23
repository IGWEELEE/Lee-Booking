import zoneinfo
from datetime import date, datetime, timedelta
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.views import LoginView
from django.core.cache import cache
from django.db.models import Avg
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from .forms import BusinessForm, ServiceForm, StaffForm, RegisterForm, ReviewForm, TimeOffForm
from .models import Booking, Business, Review, Service, Staff, TimeOff

def when(b):
    return timezone.localtime(b.start, zoneinfo.ZoneInfo(b.service.business.timezone)).strftime("%A %d %B %Y, %H:%M")

def notify(to, subject, booking, intro):
    send_mail(subject, f"{intro}\n\n{booking.service.name} at {booking.service.business.name}\n{when(booking)}", None, [to], fail_silently=True)

def form_page(request, title, form, extra=""):
    return render(request, "form.html", {"title": title, "form": form, "extra": extra})

def send_link(request, user):
    link = request.build_absolute_uri(reverse("verify", args=[
        urlsafe_base64_encode(force_bytes(user.pk)), default_token_generator.make_token(user)]))
    send_mail("Confirm your Velora account", f"Open this link to activate your account:\n{link}", None, [user.email])

class ThrottledLogin(LoginView):
    def key(self):
        return "login:" + self.request.POST.get("username", "").lower()
    def post(self, request, *a, **k):
        if cache.get(self.key(), 0) >= 8:
            messages.error(request, "Too many attempts. Try again in 15 minutes.")
            return redirect("login")
        return super().post(request, *a, **k)
    def form_invalid(self, form):
        cache.set(self.key(), cache.get(self.key(), 0) + 1, 900)
        return super().form_invalid(form)

@login_required
def review(request, pk):
    booking = get_object_or_404(Booking, pk=pk, customer=request.user, cancelled=False, end__lt=timezone.now())
    if hasattr(booking, "review"):
        raise Http404
    form = ReviewForm(request.POST or None)
    if form.is_valid():
        form.instance.booking = booking
        form.save()
        messages.success(request, "Thanks for your review!")
        return redirect("business", booking.service.business_id)
    return form_page(request, f"Review {booking.service.business.name}", form)

def register(request):
    form = RegisterForm(request.POST or None)
    if form.is_valid():
        with transaction.atomic():
            user = form.save(commit=False)
            user.is_active = False
            user.save()
            send_link(request, user)
        messages.success(request, "Check your email (and spam folder) for the activation link.")
        return redirect("login")
    return form_page(request, "Create account", form)

def resend(request):
    if request.method == "POST":
        for user in User.objects.filter(email__iexact=request.POST.get("email", ""), is_active=False, last_login=None):
            send_link(request, user)
        messages.success(request, "If that account is waiting for activation, we sent a new link.")
        return redirect("login")
    return render(request, "resend.html")

def verify(request, uid, token):
    try:
        user = User.objects.get(pk=urlsafe_base64_decode(uid).decode())
    except (ValueError, User.DoesNotExist):
        user = None
    if user and user.last_login is None and default_token_generator.check_token(user, token):
        user.is_active = True
        user.save(update_fields=["is_active"])
        messages.success(request, "Email confirmed. You can log in now.")
    else:
        messages.error(request, "That link is invalid or has expired.")
    return redirect("login")

def visible(request, biz):
    if not biz.approved and biz.owner_id != request.user.pk:
        raise Http404

def home(request):
    q = request.GET.get("q", "").strip()
    items = Business.objects.filter(approved=True).filter(Q(name__icontains=q) | Q(city__icontains=q) | Q(category__icontains=q))
    return render(request, "home.html", {"items": items, "q": q})

def business(request, pk):
    b = get_object_or_404(Business, pk=pk)
    visible(request, b)
    reviews = Review.objects.filter(booking__service__business=b).select_related("booking__customer")
    return render(request, "business.html", {"b": b, "reviews": reviews[:20], "avg": reviews.aggregate(a=Avg("rating"))["a"]})

def free_slots(service, day, staff_id="", ignore=None):
    """Map each open start time to a free staff member (None for a one-person business)."""
    biz = service.business
    if biz.closed_sundays and day.weekday() == 6:
        return {}
    tz = zoneinfo.ZoneInfo(biz.timezone)
    team = list(biz.staff.filter(active=True))
    if staff_id:
        team = [p for p in team if str(p.pk) == staff_id]
        if not team:
            return {}
    taken = list(Booking.objects.exclude(pk=ignore).filter(service__business=biz, cancelled=False,
        start__lt=datetime.combine(day, biz.closes, tz), end__gt=datetime.combine(day, biz.opens, tz)))
    start, close, slots = datetime.combine(day, biz.opens, tz), datetime.combine(day, biz.closes, tz), {}
    length = timedelta(minutes=service.minutes)
    off = set(TimeOff.objects.filter(staff__business=biz, first__lte=day, last__gte=day).values_list("staff_id", flat=True))
    def works(p, a, b):
        if p is None:
            return True
        if p.pk in off:
            return False
        return not p.shift_start or (p.shift_start <= a.timetz().replace(tzinfo=None) and b.timetz().replace(tzinfo=None) <= p.shift_end)
    while start + length <= close:
        busy = {b.staff_id for b in taken if b.start < start + length and b.end > start}
        for person in team or [None]:
            # A booking with no staff member blocks everyone.
            if start > timezone.now() and None not in busy and works(person, start, start + length) and (person.pk not in busy if person else not busy):
                slots[start] = person
                break
        start += timedelta(minutes=30)
    return slots

@login_required
def book(request, pk):
    service = get_object_or_404(Service, pk=pk)
    biz = service.business
    visible(request, biz)
    tz = zoneinfo.ZoneInfo(biz.timezone)
    data = request.POST if request.method == "POST" else request.GET
    today = timezone.now().astimezone(tz).date()
    try:
        day = date.fromisoformat(data.get("date", ""))
    except ValueError:
        day = today
    past = day < today
    day = min(max(day, today), today + timedelta(days=365))
    staff_id = data.get("staff", "")
    old = Booking.objects.filter(pk=data.get("resched") or 0, customer=request.user, service=service,
                                 cancelled=False, start__gt=timezone.now()).first()
    with timezone.override(tz):
        if request.method == "POST" and past:
            messages.error(request, "You can't book a date in the past.")
        elif request.method == "POST":
            with transaction.atomic():
                Business.objects.select_for_update().get(pk=biz.pk)
                slots = free_slots(service, day, staff_id, old.pk if old else None)
                start = next((t for t in slots if t.strftime("%H:%M") == data.get("time")), None)
                mine = Booking.objects.filter(customer=request.user, cancelled=False, start__gt=timezone.now()).exclude(pk=old.pk if old else None)
                if mine.count() >= 5:
                    messages.error(request, "You can hold up to 5 upcoming bookings.")
                    return redirect("my")
                if start and mine.filter(start__lt=start + timedelta(minutes=service.minutes), end__gt=start).exists():
                    messages.error(request, "You already have a booking at that time.")
                    return redirect("my")
                if start:
                    booking = Booking.objects.create(service=service, customer=request.user, staff=slots[start],
                        start=start, end=start + timedelta(minutes=service.minutes))
                    if old:
                        Booking.objects.filter(pk=old.pk).update(cancelled=True)
                    transaction.on_commit(lambda: (notify(request.user.email, "Booking confirmed", booking, "Your booking is confirmed."),
                        notify(biz.owner.email, "New booking", booking, f"{request.user.username} made a booking.")))
                    messages.success(request, "Booking confirmed. See you then!")
                    return redirect("my")
            messages.error(request, "That time is no longer available. Please pick another.")
        return render(request, "book.html", {"s": service, "day": day, "today": today, "staff_id": staff_id,
            "old": old, "team": biz.staff.filter(active=True), "slots": free_slots(service, day, staff_id, old.pk if old else None)})

def bookings_page(request, title, rows, **ctx):
    return render(request, "bookings.html", {"title": title, "rows": rows, "now": timezone.now(), **ctx})

@login_required
def my_bookings(request):
    return bookings_page(request, "My bookings", Booking.objects.filter(customer=request.user))

@login_required
def workspace(request):
    form = BusinessForm(request.POST or None)
    if form.is_valid():
        form.instance.owner = request.user
        return redirect("manage", form.save().pk)
    return render(request, "workspace.html", {"form": form, "items": Business.objects.filter(owner=request.user)})

@login_required
def manage(request, pk):
    biz = get_object_or_404(Business, pk=pk, owner=request.user)  # tenant isolation
    kind = request.POST.get("kind")
    service_form = ServiceForm(request.POST if kind == "service" else None, instance=Service(business=biz))
    staff_form = StaffForm(request.POST if kind == "staff" else None)
    profile_form = BusinessForm(request.POST if kind == "profile" else None, instance=Business.objects.get(pk=pk))
    leave_form = TimeOffForm(biz, request.POST if kind == "leave" else None)
    for form in (service_form, staff_form, profile_form, leave_form):
        if form.is_valid():
            if form is not profile_form:
                form.instance.business = biz
            form.save()
            messages.success(request, "Saved.")
            return redirect("manage", pk)
    if kind == "remove":
        biz.staff.filter(pk=request.POST.get("staff")).update(active=False)
        return redirect("manage", pk)
    tz = zoneinfo.ZoneInfo(biz.timezone)
    with timezone.override(tz):
        upcoming = Booking.objects.filter(service__business=biz, end__gte=timezone.now(), cancelled=False)
        today = timezone.localdate()
        return render(request, "manage.html", {"b": biz, "rows": upcoming, "upcoming": upcoming.count(),
            "today": upcoming.filter(start__date=today).count(), "team": biz.staff.filter(active=True),
            "forms": [("service", "Add a service", service_form), ("staff", "Add a team member", staff_form),
                      ("profile", "Edit business profile", profile_form),
                      ("leave", "Add staff leave", leave_form)]})

@login_required
def edit_service(request, pk):
    service = get_object_or_404(Service, pk=pk, business__owner=request.user)
    form = ServiceForm(request.POST or None, instance=service)
    if form.is_valid():
        form.save()
        return redirect("manage", service.business_id)
    return form_page(request, f"Edit {service.name}", form)

@require_POST
@login_required
def cancel(request, pk):
    allowed = Q(customer=request.user) | Q(service__business__owner=request.user)
    booking = get_object_or_404(Booking.objects.filter(allowed), pk=pk, start__gt=timezone.now())
    booking.cancelled = True
    booking.save(update_fields=["cancelled"])
    other = booking.service.business.owner if booking.customer == request.user else booking.customer
    notify(other.email, "Booking cancelled", booking, "This booking was cancelled.")
    messages.success(request, "Booking cancelled.")
    return redirect("my" if booking.customer == request.user else "workspace")

@login_required
def ics(request, pk):
    b = get_object_or_404(Booking, pk=pk, customer=request.user, cancelled=False)
    fmt = "%Y%m%dT%H%M%SZ"
    text = ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Velora//EN\r\nBEGIN:VEVENT\r\n"
            f"UID:velora-{b.pk}@velora\r\nDTSTAMP:{timezone.now().strftime(fmt)}\r\n"
            f"DTSTART:{b.start.astimezone(zoneinfo.ZoneInfo('UTC')).strftime(fmt)}\r\nDTEND:{b.end.astimezone(zoneinfo.ZoneInfo('UTC')).strftime(fmt)}\r\n"
            f"SUMMARY:{b.service.name} at {b.service.business.name}\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")
    from django.http import HttpResponse
    return HttpResponse(text, content_type="text/calendar", headers={"Content-Disposition": "attachment; filename=booking.ics"})
