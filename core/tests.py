from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase
from .models import Booking, Business, Service

class CoreRules(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.a, self.b = User.objects.create_user("a"), User.objects.create_user("b")
        self.biz = Business.objects.create(owner=self.a, name="A", category="Salon", city="Harare", approved=True)
        self.s = Service.objects.create(business=self.biz, name="Cut", minutes=60, price=5)

    def book(self, user, time, day="2027-01-05"):
        self.client.force_login(user)
        return self.client.post(f"/book/{self.s.pk}/", {"date": day, "time": time})

    def test_no_double_booking_and_hours(self):
        self.book(self.a, "10:00")
        self.book(self.b, "10:30")
        self.book(self.b, "16:30")
        self.book(self.b, "10:00", "2027-01-03")  # a Sunday
        self.assertEqual(Booking.objects.count(), 1)

    def test_each_staff_member_takes_one_booking(self):
        self.biz.staff.create(name="x")
        self.biz.staff.create(name="y")
        for _ in range(3):
            self.book(User.objects.create_user(f"c{_}"), "10:00")
        self.assertEqual(Booking.objects.values("staff").distinct().count(), 2)
        self.assertEqual(Booking.objects.count(), 2)

    def test_other_tenant_is_blocked(self):
        self.book(self.a, "10:00")
        self.client.force_login(self.b)
        self.assertEqual(self.client.get(f"/workspace/{self.biz.pk}/").status_code, 404)
        self.assertEqual(self.client.post(f"/cancel/{Booking.objects.get().pk}/").status_code, 404)

    def test_pages_render(self):
        self.client.force_login(self.a)
        for url in ("/", f"/b/{self.biz.pk}/", "/my/", "/workspace/", f"/workspace/{self.biz.pk}/", f"/book/{self.s.pk}/", f"/service/{self.s.pk}/"):
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_account_needs_email_verification(self):
        self.client.post("/register/", {"username": "n", "email": "n@x.com", "password1": "Str0ng-pass-99", "password2": "Str0ng-pass-99"})
        self.assertFalse(User.objects.get(username="n").is_active)
        link = mail.outbox[0].body.split("testserver")[1].strip()
        self.client.get(link)
        self.assertTrue(User.objects.get(username="n").is_active)

    def test_unapproved_business_is_hidden(self):
        Business.objects.update(approved=False)
        self.assertEqual(self.client.get(f"/b/{self.biz.pk}/").status_code, 404)

    def test_cannot_book_past_dates(self):
        self.book(self.b, "10:00", "2020-01-06")
        self.assertEqual(Booking.objects.count(), 0)

    def test_customer_cannot_overlap_own_bookings(self):
        other = Service.objects.create(business=self.biz, name="Wash", minutes=60, price=3)
        self.book(self.b, "10:00")
        self.client.post(f"/book/{other.pk}/", {"date": "2027-01-05", "time": "10:00"})
        self.assertEqual(Booking.objects.filter(customer=self.b).count(), 1)

    def test_reminder_command_sends_once(self):
        from datetime import timedelta
        from django.core.management import call_command
        from django.utils import timezone
        self.b.email = "b@x.com"; self.b.save()
        s = timezone.now() + timedelta(hours=5)
        Booking.objects.create(service=self.s, customer=self.b, start=s, end=s + timedelta(hours=1))
        call_command("send_reminders"); call_command("send_reminders")
        self.assertEqual(len(mail.outbox), 1)

    def test_staff_leave_blocks_booking(self):
        from .models import TimeOff
        p = self.biz.staff.create(name="p")
        TimeOff.objects.create(staff=p, first="2027-01-05", last="2027-01-06")
        self.book(self.b, "10:00")
        self.assertEqual(Booking.objects.count(), 0)
        self.book(self.b, "10:00", "2027-01-07")
        self.assertEqual(Booking.objects.count(), 1)

    def test_reschedule_moves_booking(self):
        self.book(self.b, "10:00")
        old = Booking.objects.get()
        self.client.post(f"/book/{self.s.pk}/", {"date": "2027-01-05", "time": "10:30", "resched": old.pk})
        old.refresh_from_db()
        self.assertTrue(old.cancelled)
        self.assertEqual(Booking.objects.filter(cancelled=False).count(), 1)

    def test_review_only_after_visit_and_once(self):
        from datetime import timedelta
        from django.utils import timezone
        s = timezone.now() - timedelta(hours=3)
        past = Booking.objects.create(service=self.s, customer=self.b, start=s, end=s + timedelta(hours=1))
        self.client.force_login(self.b)
        for _ in range(2):
            self.client.post(f"/review/{past.pk}/", {"rating": 5, "comment": "Great"})
        self.assertEqual(past.review.rating, 5)
        self.book(self.b, "10:00")
        self.assertEqual(self.client.get(f"/review/{Booking.objects.last().pk}/").status_code, 404)

    def test_login_is_throttled(self):
        for _ in range(8):
            self.client.post("/accounts/login/", {"username": "a", "password": "wrong"})
        self.assertEqual(self.client.post("/accounts/login/", {"username": "a", "password": "wrong"}).status_code, 302)

    def test_public_api(self):
        r = self.client.get("/api/businesses/").json()
        self.assertEqual(r["results"][0]["name"], "A")
        self.assertEqual(self.client.get(f"/api/businesses/{self.biz.pk}/").json()["services"][0]["name"], "Cut")
        self.assertIn("10:00", self.client.get(f"/api/services/{self.s.pk}/slots/?date=2027-01-05").json()["free_times"])
        Business.objects.update(approved=False)
        self.assertEqual(self.client.get(f"/api/businesses/{self.biz.pk}/").status_code, 404)

    def test_brevo_backend_posts_to_api(self):
        import os
        from unittest import mock
        from django.core.mail import send_mail
        os.environ["BREVO_API_KEY"] = "k"
        with mock.patch("urllib.request.urlopen") as u:
            n = send_mail("Hi", "Body", "me@x.com", ["you@x.com"], connection=__import__("core.brevo", fromlist=["x"]).BrevoBackend())
        self.assertEqual(n, 1)
        self.assertEqual(u.call_args[0][0].full_url, "https://api.brevo.com/v3/smtp/email")
