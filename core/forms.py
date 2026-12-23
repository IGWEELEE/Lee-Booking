import zoneinfo
from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .models import Business, Service, Staff, TimeOff, Review

class BusinessForm(forms.ModelForm):
    class Meta:
        model = Business
        exclude = ["owner", "approved"]
        widgets = {f: forms.TimeInput(attrs={"type": "time"}) for f in ("opens", "closes")}
    def clean_timezone(self):
        tz = self.cleaned_data["timezone"]
        if tz not in zoneinfo.available_timezones():
            raise forms.ValidationError("Use a zone like Africa/Harare.")
        return tz
    def clean(self):
        d = super().clean()
        if d.get("opens") and d.get("closes") and d["opens"] >= d["closes"]:
            raise forms.ValidationError("Closing time must be after opening time.")
        return d

class ServiceForm(forms.ModelForm):
    minutes = forms.IntegerField(min_value=5, max_value=720)
    price = forms.DecimalField(min_value=0, decimal_places=2)
    class Meta:
        model = Service
        exclude = ["business"]
    def clean_name(self):
        name, biz = self.cleaned_data["name"].strip(), self.instance.business
        if biz.services.filter(name__iexact=name).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("You already have a service with this name.")
        return name
    def clean_minutes(self):
        minutes, biz = self.cleaned_data["minutes"], self.instance.business
        if minutes > (biz.closes.hour - biz.opens.hour) * 60 + biz.closes.minute - biz.opens.minute:
            raise forms.ValidationError("This is longer than your opening hours.")
        return minutes

class StaffForm(forms.ModelForm):
    class Meta:
        model = Staff
        fields = ["name", "shift_start", "shift_end"]
        widgets = {k: forms.TimeInput(attrs={"type": "time"}) for k in ("shift_start", "shift_end")}
        help_texts = {"shift_start": "Optional. Leave both blank to follow business hours."}
    def clean(self):
        d = super().clean()
        a, b = d.get("shift_start"), d.get("shift_end")
        if bool(a) != bool(b) or (a and a >= b):
            raise forms.ValidationError("Give both shift times, with the end after the start, or leave both blank.")
        return d

class TimeOffForm(forms.ModelForm):
    class Meta:
        model = TimeOff
        fields = ["staff", "first", "last", "reason"]
        widgets = {k: forms.DateInput(attrs={"type": "date"}) for k in ("first", "last")}
    def __init__(self, biz, *args, **kw):
        super().__init__(*args, **kw)
        self.fields["staff"].queryset = biz.staff.filter(active=True)
    def clean(self):
        d = super().clean()
        if d.get("first") and d.get("last") and d["first"] > d["last"]:
            raise forms.ValidationError("The last day must not be before the first day.")
        return d

class ReviewForm(forms.ModelForm):
    class Meta:
        model = Review
        fields = ["rating", "comment"]

class RegisterForm(UserCreationForm):
    email = forms.EmailField()
    class Meta(UserCreationForm.Meta):
        fields = ("username", "email")
    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("That email is already registered.")
        return email
