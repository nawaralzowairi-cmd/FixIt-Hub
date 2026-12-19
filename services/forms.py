from datetime import date

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from .models import CITY_CHOICES, Category, Provider, Review, ServiceRequest


class BootstrapFormMixin:
    """Adds Bootstrap 5 classes to every widget so templates stay clean."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, (forms.CheckboxInput,)):
                widget.attrs.setdefault("class", "form-check-input")
            elif isinstance(widget, forms.CheckboxSelectMultiple):
                continue
            elif isinstance(widget, (forms.Select, forms.SelectMultiple)):
                widget.attrs.setdefault("class", "form-select")
            else:
                widget.attrs.setdefault("class", "form-control")

    def is_valid(self):
        valid = super().is_valid()
        for name in self.errors:
            if name in self.fields:
                css = self.fields[name].widget.attrs.get("class", "")
                if "is-invalid" not in css:
                    self.fields[name].widget.attrs["class"] = f"{css} is-invalid".strip()
        return valid


class SignUpForm(BootstrapFormMixin, UserCreationForm):
    first_name = forms.CharField(max_length=30)
    last_name = forms.CharField(max_length=30)
    email = forms.EmailField()

    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "email"]


class ProviderSearchForm(BootstrapFormMixin, forms.Form):
    q = forms.CharField(
        required=False,
        label="Search",
        widget=forms.TextInput(attrs={"placeholder": "Name or skill, e.g. AC repair"}),
    )
    category = forms.ModelChoiceField(
        queryset=Category.objects.all(), required=False, empty_label="All categories"
    )
    city = forms.ChoiceField(choices=[("", "All cities")] + CITY_CHOICES, required=False)
    sort = forms.ChoiceField(
        required=False,
        choices=[
            ("-rating_avg", "Top rated"),
            ("hourly_rate", "Lowest rate"),
            ("-years_experience", "Most experienced"),
        ],
    )


class ServiceRequestForm(BootstrapFormMixin, forms.ModelForm):
    """Request form. The embedded Address is flattened into normal fields."""

    city = forms.ChoiceField(choices=CITY_CHOICES)
    area = forms.CharField(max_length=80)
    building = forms.CharField(max_length=40, label="Building / house no.")
    road = forms.CharField(max_length=40, required=False)
    block = forms.CharField(max_length=20, required=False)

    class Meta:
        model = ServiceRequest
        fields = ["provider", "title", "description", "urgency", "preferred_date"]
        widgets = {
            "preferred_date": forms.DateInput(attrs={"type": "date"}),
            "description": forms.Textarea(attrs={"rows": 4}),
        }
        help_texts = {"title": "A short summary, e.g. 'Kitchen sink is leaking'"}

    ADDRESS_FIELDS = ["city", "area", "building", "road", "block"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["provider"].queryset = Provider.objects.filter(is_active=True)
        if self.instance.pk and self.instance.address:
            for name in self.ADDRESS_FIELDS:
                self.fields[name].initial = getattr(self.instance.address, name)

    def clean_preferred_date(self):
        value = self.cleaned_data["preferred_date"]
        if value < date.today():
            raise forms.ValidationError("The preferred date cannot be in the past.")
        return value

    def clean(self):
        cleaned = super().clean()
        provider, city = cleaned.get("provider"), cleaned.get("city")
        if provider and city and provider.cities and city not in provider.cities:
            self.add_error(
                "city",
                f"{provider.name} does not cover {city}. "
                f"Covered cities: {', '.join(provider.cities)}.",
            )
        return cleaned

    def save(self, commit=True):
        from .models import Address

        obj = super().save(commit=False)
        obj.address = Address(**{n: self.cleaned_data[n] for n in self.ADDRESS_FIELDS})
        if commit:
            obj.save()
        return obj


class StatusUpdateForm(BootstrapFormMixin, forms.Form):
    status = forms.ChoiceField()
    estimated_cost = forms.DecimalField(
        required=False, max_digits=8, decimal_places=3, label="Estimated cost (BHD)"
    )
    note = forms.CharField(
        max_length=255,
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "Optional note for the customer"}),
    )

    def __init__(self, *args, request_obj=None, **kwargs):
        super().__init__(*args, **kwargs)
        labels = dict(ServiceRequest.Status.choices)
        self.fields["status"].choices = [
            (s, labels[s]) for s in request_obj.allowed_next()
            if s != ServiceRequest.Status.CANCELLED
        ]


class ReviewForm(BootstrapFormMixin, forms.Form):
    rating = forms.TypedChoiceField(
        coerce=int,
        choices=[(5, "5 - Excellent"), (4, "4 - Good"), (3, "3 - Average"),
                 (2, "2 - Poor"), (1, "1 - Very poor")],
    )
    comment = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}), required=False,
                              max_length=1000)

    def to_review(self):
        return Review(rating=self.cleaned_data["rating"],
                      comment=self.cleaned_data["comment"])


class ProviderForm(BootstrapFormMixin, forms.ModelForm):
    """Staff form used to create / edit providers from the front end."""

    cities = forms.MultipleChoiceField(
        choices=CITY_CHOICES, widget=forms.CheckboxSelectMultiple
    )
    skills = forms.CharField(
        required=False, help_text="Comma-separated, e.g. leak repair, water heaters"
    )

    class Meta:
        model = Provider
        fields = ["name", "category", "bio", "phone", "email", "cities", "skills",
                  "hourly_rate", "years_experience", "is_active"]
        widgets = {"bio": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.initial["skills"] = ", ".join(self.instance.skills or [])
            self.initial["cities"] = self.instance.cities

    def clean_skills(self):
        raw = self.cleaned_data.get("skills") or ""
        return [s.strip() for s in raw.split(",") if s.strip()]
