"""
Data model for FixIt Hub.

MongoDB collections (one per concrete model):
    services_category        - service categories (Plumbing, Electrical, ...)
    services_provider        - service providers (technicians / companies)
    services_servicerequest  - customer requests (with embedded address,
                               embedded status history and embedded review)

Modelling decisions
    * Referencing (one-to-many): a Category has many Providers, a Provider has
      many ServiceRequests, a User (customer) has many ServiceRequests.
      These are stored as ObjectId references because they are shared,
      updated independently and can grow without bound.
    * Embedding (one-to-one): the job Address and the Review live inside the
      request document because they are always read together with it and
      never exist on their own.
    * Embedding (one-to-few): the StatusChange history is an array of
      sub-documents inside the request - it is bounded (a handful of entries)
      and always displayed with the request.
"""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify
from django_mongodb_backend.fields import (
    ArrayField,
    EmbeddedModelArrayField,
    EmbeddedModelField,
)
from django_mongodb_backend.models import EmbeddedModel

CITY_CHOICES = [
    ("Manama", "Manama"),
    ("Muharraq", "Muharraq"),
    ("Riffa", "Riffa"),
    ("Hamad Town", "Hamad Town"),
    ("Isa Town", "Isa Town"),
    ("Sitra", "Sitra"),
]


# ---------------------------------------------------------------------------
# Embedded models (stored as sub-documents, no collection of their own)
# ---------------------------------------------------------------------------
class Address(EmbeddedModel):
    """Job location - embedded one-to-one inside a ServiceRequest."""

    city = models.CharField(max_length=40, choices=CITY_CHOICES)
    area = models.CharField(max_length=80)
    building = models.CharField(max_length=40, help_text="Building / house no.")
    road = models.CharField(max_length=40, blank=True)
    block = models.CharField(max_length=20, blank=True)

    def __str__(self):
        parts = [f"Bldg {self.building}"]
        if self.road:
            parts.append(f"Road {self.road}")
        if self.block:
            parts.append(f"Block {self.block}")
        parts += [self.area, self.city]
        return ", ".join(parts)


class StatusChange(EmbeddedModel):
    """One entry of the request's audit trail - embedded one-to-few."""

    status = models.CharField(max_length=20)
    note = models.CharField(max_length=255, blank=True)
    changed_by = models.CharField(max_length=150)
    changed_at = models.DateTimeField(default=timezone.now)

    @property
    def label(self):
        return dict(ServiceRequest.Status.choices).get(self.status, self.status)


class Review(EmbeddedModel):
    """Customer feedback on a completed job - embedded one-to-one."""

    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    comment = models.TextField(max_length=1000, blank=True)
    created_at = models.DateTimeField(default=timezone.now)


# ---------------------------------------------------------------------------
# Top-level collections
# ---------------------------------------------------------------------------
class Category(models.Model):
    name = models.CharField(max_length=60, unique=True)
    slug = models.SlugField(max_length=60, unique=True, blank=True)
    icon = models.CharField(
        max_length=40, default="bi-tools", help_text="Bootstrap Icons class name"
    )
    description = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Provider(models.Model):
    """A technician or small company that performs jobs."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="provider_profile",
        help_text="Login account used by the provider to manage jobs.",
    )
    name = models.CharField(max_length=100)
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT, related_name="providers"
    )
    bio = models.TextField(max_length=800, blank=True)
    phone = models.CharField(max_length=20)
    email = models.EmailField(blank=True)
    cities = ArrayField(
        models.CharField(max_length=40, choices=CITY_CHOICES),
        default=list,
        help_text="Cities this provider covers (array field).",
    )
    skills = ArrayField(
        models.CharField(max_length=40),
        default=list,
        blank=True,
        help_text="Comma-separated list of skills (array field).",
    )
    hourly_rate = models.DecimalField(
        max_digits=7, decimal_places=3, validators=[MinValueValidator(Decimal("0"))]
    )
    years_experience = models.PositiveSmallIntegerField(default=1)
    is_active = models.BooleanField(default=True)
    # Denormalised rating summary, refreshed whenever a review is posted
    rating_avg = models.FloatField(default=0)
    rating_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-rating_avg", "name"]
        indexes = [
            # Supports "browse providers of a category, best rated first"
            models.Index(
                fields=["category", "is_active", "-rating_avg"],
                name="provider_cat_active_rating",
            ),
        ]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("provider_detail", args=[self.pk])

    def refresh_rating(self):
        """Recalculate the average rating from the embedded reviews."""
        reviewed = ServiceRequest.objects.filter(
            provider=self, status=ServiceRequest.Status.COMPLETED, review__isnull=False
        )
        ratings = [r.review.rating for r in reviewed if r.review]
        self.rating_count = len(ratings)
        self.rating_avg = round(sum(ratings) / len(ratings), 2) if ratings else 0
        self.save(update_fields=["rating_count", "rating_avg"])

    @property
    def stars(self):
        return int(round(self.rating_avg))


class ServiceRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACCEPTED = "accepted", "Accepted"
        IN_PROGRESS = "in_progress", "In progress"
        COMPLETED = "completed", "Completed"
        REJECTED = "rejected", "Rejected"
        CANCELLED = "cancelled", "Cancelled"

    class Urgency(models.TextChoices):
        LOW = "low", "Low - within a week"
        NORMAL = "normal", "Normal - within 2-3 days"
        URGENT = "urgent", "Urgent - today"

    # Allowed workflow transitions: current status -> next statuses
    TRANSITIONS = {
        Status.PENDING: [Status.ACCEPTED, Status.REJECTED, Status.CANCELLED],
        Status.ACCEPTED: [Status.IN_PROGRESS, Status.CANCELLED],
        Status.IN_PROGRESS: [Status.COMPLETED],
        Status.COMPLETED: [],
        Status.REJECTED: [],
        Status.CANCELLED: [],
    }

    reference = models.CharField(max_length=12, unique=True, editable=False)
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="requests"
    )
    provider = models.ForeignKey(
        Provider, on_delete=models.CASCADE, related_name="requests"
    )
    title = models.CharField(max_length=120)
    description = models.TextField(max_length=2000)
    urgency = models.CharField(
        max_length=10, choices=Urgency.choices, default=Urgency.NORMAL
    )
    preferred_date = models.DateField()
    address = EmbeddedModelField(Address)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )
    estimated_cost = models.DecimalField(
        max_digits=8, decimal_places=3, null=True, blank=True
    )
    history = EmbeddedModelArrayField(StatusChange, default=list, blank=True)
    review = EmbeddedModelField(Review, null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            # Supports provider job queue: filter by provider + status,
            # newest first (see explain() analysis in the report)
            models.Index(
                fields=["provider", "status", "-created_at"],
                name="req_provider_status_created",
            ),
            # Supports the customer's "My requests" page
            models.Index(fields=["customer", "-created_at"], name="req_customer_created"),
        ]

    def __str__(self):
        return f"{self.reference} - {self.title}"

    def get_absolute_url(self):
        return reverse("request_detail", args=[self.pk])

    def save(self, *args, **kwargs):
        if not self.reference:
            last = ServiceRequest.objects.order_by("-reference").first()
            number = int(last.reference.split("-")[1]) + 1 if last else 1001
            self.reference = f"FX-{number}"
        super().save(*args, **kwargs)

    # Workflow helpers ------------------------------------------------------
    def allowed_next(self):
        return self.TRANSITIONS.get(self.status, [])

    def change_status(self, new_status, user, note=""):
        if new_status not in self.allowed_next():
            raise ValueError(f"Cannot move from {self.status} to {new_status}.")
        self.status = new_status
        self.history = list(self.history or []) + [
            StatusChange(status=new_status, note=note, changed_by=user.username)
        ]
        self.save()

    @property
    def is_editable(self):
        return self.status == self.Status.PENDING

    @property
    def can_review(self):
        return self.status == self.Status.COMPLETED and self.review is None

    @property
    def status_badge(self):
        return {
            "pending": "warning",
            "accepted": "info",
            "in_progress": "primary",
            "completed": "success",
            "rejected": "danger",
            "cancelled": "secondary",
        }.get(self.status, "secondary")
