from datetime import date, datetime
from django.db.models import Avg, Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404
from .models import Business, Service
from .views import free_slots

def card(b):
    return {"id": b.pk, "name": b.name, "category": b.category, "city": b.city, "description": b.description,
            "rating": b.reviews_avg if hasattr(b, "reviews_avg") else None}

def businesses(request):
    q = request.GET.get("q", "").strip()
    rows = (Business.objects.filter(approved=True).filter(Q(name__icontains=q) | Q(city__icontains=q) | Q(category__icontains=q))
            .annotate(reviews_avg=Avg("services__booking__review__rating"))[:50])
    return JsonResponse({"results": [card(b) for b in rows]})

def business_detail(request, pk):
    b = get_object_or_404(Business, pk=pk, approved=True)
    data = card(b) | {"opens": b.opens.strftime("%H:%M"), "closes": b.closes.strftime("%H:%M"), "timezone": b.timezone,
        "services": [{"id": s.pk, "name": s.name, "minutes": s.minutes, "price": str(s.price), "currency": s.currency} for s in b.services.all()],
        "team": [p.name for p in b.staff.filter(active=True)]}
    return JsonResponse(data)

def slots(request, pk):
    s = get_object_or_404(Service, pk=pk, business__approved=True)
    try:
        day = date.fromisoformat(request.GET.get("date", ""))
    except ValueError:
        return JsonResponse({"error": "Use ?date=YYYY-MM-DD"}, status=400)
    times = sorted(t.strftime("%H:%M") for t in free_slots(s, day, request.GET.get("staff", "")))
    return JsonResponse({"service": s.name, "date": day.isoformat(), "timezone": s.business.timezone, "free_times": times})
