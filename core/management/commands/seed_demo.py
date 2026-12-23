from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.utils.crypto import get_random_string
from core.models import Business

class Command(BaseCommand):
    help = "Add sample businesses (development only)."
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Demo data is for development only.")
        user, new = User.objects.get_or_create(username="demo")
        if new:
            password = get_random_string(12)
            user.set_password(password)
            user.save()
            self.stdout.write(f"Login: demo / {password}")
        for name, cat, svc, mins, price in [("Glow Studio", "Salon", "Braiding", 120, 25),
                ("Sharp Cuts", "Barbershop", "Haircut", 30, 5), ("Lens & Light", "Photography", "Portrait session", 60, 40)]:
            biz, made = Business.objects.get_or_create(owner=user, name=name, defaults={"category": cat, "city": "Harare", "approved": True,
                "description": "Sample business for demonstration."})
            if made:
                biz.services.create(name=svc, minutes=mins, price=price)
                biz.staff.create(name="Tariro")
                biz.staff.create(name="Farai")
