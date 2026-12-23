from django.contrib import admin
from .models import TimeOff, Review, Staff, Business, Service, Booking
admin.site.register([TimeOff, Review, Staff, Service, Booking])

@admin.register(Business)
class BusinessAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "city", "approved")
    list_editable = ("approved",)
    list_filter = ("approved",)
