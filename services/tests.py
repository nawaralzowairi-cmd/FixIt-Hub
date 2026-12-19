from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Address, Category, Provider, ServiceRequest, StatusChange


class FixItHubTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.customer = User.objects.create_user("cust", password="Pass@12345")
        cls.pro_user = User.objects.create_user("pro", password="Pass@12345")
        cls.cat = Category.objects.create(name="Plumbing")
        cls.provider = Provider.objects.create(
            user=cls.pro_user, name="AquaFix", category=cls.cat, phone="1",
            cities=["Manama"], skills=["leaks"], hourly_rate=Decimal("8.5"))

    def _payload(self, **extra):
        data = {"provider": str(self.provider.pk), "title": "Leak", "description": "d",
                "urgency": "normal", "city": "Manama", "area": "Juffair", "building": "1",
                "preferred_date": (date.today() + timedelta(days=2)).isoformat()}
        data.update(extra)
        return data

    def test_customer_creates_request_with_embedded_address(self):
        self.client.login(username="cust", password="Pass@12345")
        resp = self.client.post(reverse("request_create"), self._payload())
        self.assertEqual(resp.status_code, 302)
        req = ServiceRequest.objects.get()
        self.assertEqual(req.address.area, "Juffair")
        self.assertEqual(req.history[0].status, "pending")
        self.assertTrue(req.reference.startswith("FX-"))

    def test_city_not_covered_is_rejected(self):
        self.client.login(username="cust", password="Pass@12345")
        resp = self.client.post(reverse("request_create"), self._payload(city="Riffa"))
        self.assertContains(resp, "does not cover")
        self.assertFalse(ServiceRequest.objects.exists())

    def test_provider_workflow_and_review_updates_rating(self):
        req = ServiceRequest.objects.create(
            customer=self.customer, provider=self.provider, title="t", description="d",
            preferred_date=date.today(), address=Address(city="Manama", area="a", building="1"),
            history=[StatusChange(status="pending", changed_by="cust")])
        self.client.login(username="pro", password="Pass@12345")
        for status in ("accepted", "in_progress", "completed"):
            self.client.post(reverse("request_update_status", args=[req.pk]), {"status": status})
        req.refresh_from_db()
        self.assertEqual(req.status, "completed")
        self.assertEqual(len(req.history), 4)
        self.client.login(username="cust", password="Pass@12345")
        self.client.post(reverse("request_review", args=[req.pk]), {"rating": "4", "comment": "ok"})
        self.provider.refresh_from_db()
        self.assertEqual(self.provider.rating_count, 1)
        self.assertEqual(self.provider.rating_avg, 4)

    def test_invalid_transition_is_blocked(self):
        req = ServiceRequest.objects.create(
            customer=self.customer, provider=self.provider, title="t", description="d",
            preferred_date=date.today(), address=Address(city="Manama", area="a", building="1"))
        with self.assertRaises(ValueError):
            req.change_status("completed", self.pro_user)

    def test_other_customers_cannot_see_request(self):
        User.objects.create_user("other", password="Pass@12345")
        req = ServiceRequest.objects.create(
            customer=self.customer, provider=self.provider, title="t", description="d",
            preferred_date=date.today(), address=Address(city="Manama", area="a", building="1"))
        self.client.login(username="other", password="Pass@12345")
        self.assertEqual(self.client.get(req.get_absolute_url()).status_code, 404)
