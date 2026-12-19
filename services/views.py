from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from . import mongo_utils
from .forms import (
    ProviderForm,
    ProviderSearchForm,
    ReviewForm,
    ServiceRequestForm,
    SignUpForm,
    StatusUpdateForm,
)
from .models import Category, Provider, ServiceRequest, StatusChange

staff_required = user_passes_test(lambda u: u.is_active and u.is_staff)


def _provider_of(user):
    return getattr(user, "provider_profile", None) if user.is_authenticated else None


# ---------------------------------------------------------------------------
# Public pages
# ---------------------------------------------------------------------------
def home(request):
    context = {
        "categories": Category.objects.all(),
        "top_providers": Provider.objects.filter(is_active=True)
        .select_related("category")
        .order_by("-rating_avg")[:3],
        "stats": {
            "providers": Provider.objects.filter(is_active=True).count(),
            "completed": ServiceRequest.objects.filter(
                status=ServiceRequest.Status.COMPLETED
            ).count(),
            "categories": Category.objects.count(),
        },
    }
    return render(request, "services/home.html", context)


def signup(request):
    if request.method == "POST":
        form = SignUpForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, f"Welcome to FixIt Hub, {user.first_name}!")
            return redirect("dashboard")
    else:
        form = SignUpForm()
    return render(request, "registration/signup.html", {"form": form})


# ---------------------------------------------------------------------------
# Functionality 1 - Provider catalogue (browse / search / manage)
# ---------------------------------------------------------------------------
def provider_list(request):
    form = ProviderSearchForm(request.GET or None)
    providers = Provider.objects.filter(is_active=True).select_related("category")
    if form.is_valid():
        data = form.cleaned_data
        if data.get("q"):
            providers = providers.filter(
                Q(name__icontains=data["q"]) | Q(skills__icontains=data["q"])
                | Q(bio__icontains=data["q"])
            )
        if data.get("category"):
            providers = providers.filter(category=data["category"])
        if data.get("city"):
            providers = providers.filter(cities__contains=[data["city"]])
        providers = providers.order_by(data.get("sort") or "-rating_avg", "name")
    page = Paginator(providers, 6).get_page(request.GET.get("page"))
    query = request.GET.copy()
    query.pop("page", None)
    return render(request, "services/provider_list.html",
                  {"form": form, "page": page, "querystring": query.urlencode()})


def provider_detail(request, pk):
    provider = get_object_or_404(Provider.objects.select_related("category"), pk=pk)
    reviews = (ServiceRequest.objects.filter(provider=provider, review__isnull=False)
               .select_related("customer").order_by("-updated_at")[:10])
    return render(request, "services/provider_detail.html",
                  {"provider": provider, "reviews": [r for r in reviews if r.review]})


@staff_required
def provider_create(request):
    form = ProviderForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        provider = form.save()
        messages.success(request, f"Provider '{provider.name}' was created.")
        return redirect(provider)
    return render(request, "services/provider_form.html", {"form": form, "mode": "Add"})


@staff_required
def provider_edit(request, pk):
    provider = get_object_or_404(Provider, pk=pk)
    form = ProviderForm(request.POST or None, instance=provider)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Provider '{provider.name}' was updated.")
        return redirect(provider)
    return render(request, "services/provider_form.html",
                  {"form": form, "mode": "Edit", "provider": provider})


@staff_required
def provider_delete(request, pk):
    provider = get_object_or_404(Provider, pk=pk)
    if request.method == "POST":
        name = provider.name
        provider.delete()
        messages.warning(request, f"Provider '{name}' and its requests were deleted.")
        return redirect("provider_list")
    return render(request, "services/confirm_delete.html",
                  {"object": provider, "kind": "provider",
                   "warning": f"All {provider.requests.count()} request(s) of this "
                              "provider will also be removed.",
                   "cancel_url": provider.get_absolute_url()})


# ---------------------------------------------------------------------------
# Dashboard (role based)
# ---------------------------------------------------------------------------
@login_required
def dashboard(request):
    user = request.user
    provider = _provider_of(user)
    status = request.GET.get("status", "")

    if provider:
        qs = ServiceRequest.objects.filter(provider=provider)
        role = "provider"
    elif user.is_staff:
        qs = ServiceRequest.objects.all()
        role = "staff"
    else:
        qs = ServiceRequest.objects.filter(customer=user)
        role = "customer"

    counts = {s: qs.filter(status=s).count() for s, _ in ServiceRequest.Status.choices}
    if status:
        qs = qs.filter(status=status)
    page = Paginator(qs.select_related("provider", "customer"), 8).get_page(
        request.GET.get("page"))
    context = {"role": role, "page": page, "counts": counts, "current": status,
               "statuses": ServiceRequest.Status.choices, "provider": provider}
    if role == "staff":
        context["provider_stats"], _ = mongo_utils.provider_stats()
    return render(request, "services/dashboard.html", context)


# ---------------------------------------------------------------------------
# Functionality 2 - Customer service requests (create / view / edit / cancel)
# ---------------------------------------------------------------------------
def _get_request_for(user, pk):
    obj = get_object_or_404(
        ServiceRequest.objects.select_related("provider", "customer", "provider__category"),
        pk=pk)
    provider = _provider_of(user)
    if user.is_staff or obj.customer_id == user.pk or (provider and obj.provider_id == provider.pk):
        return obj
    raise Http404


@login_required
def request_create(request):
    initial = {}
    if request.GET.get("provider"):
        initial["provider"] = request.GET["provider"]
    form = ServiceRequestForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.customer = request.user
        obj.history = [StatusChange(status="pending", note="Request submitted",
                                    changed_by=request.user.username)]
        obj.save()
        messages.success(request, f"Request {obj.reference} was sent to {obj.provider.name}.")
        return redirect(obj)
    return render(request, "services/request_form.html", {"form": form, "mode": "New"})


@login_required
def request_detail(request, pk):
    obj = _get_request_for(request.user, pk)
    provider = _provider_of(request.user)
    can_manage = request.user.is_staff or (provider and obj.provider_id == provider.pk)
    context = {
        "obj": obj,
        "is_owner": obj.customer_id == request.user.pk,
        "can_manage": can_manage,
        "status_form": StatusUpdateForm(request_obj=obj) if can_manage and obj.allowed_next() else None,
        "review_form": ReviewForm() if obj.customer_id == request.user.pk and obj.can_review else None,
    }
    return render(request, "services/request_detail.html", context)


@login_required
def request_edit(request, pk):
    obj = _get_request_for(request.user, pk)
    if obj.customer_id != request.user.pk:
        return HttpResponseForbidden("Only the customer can edit this request.")
    if not obj.is_editable:
        messages.error(request, "Only pending requests can be edited.")
        return redirect(obj)
    form = ServiceRequestForm(request.POST or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Request {obj.reference} was updated.")
        return redirect(obj)
    return render(request, "services/request_form.html",
                  {"form": form, "mode": "Edit", "obj": obj})


@login_required
@require_POST
def request_cancel(request, pk):
    obj = _get_request_for(request.user, pk)
    if obj.customer_id != request.user.pk:
        return HttpResponseForbidden()
    try:
        obj.change_status(ServiceRequest.Status.CANCELLED, request.user, "Cancelled by customer")
        messages.warning(request, f"Request {obj.reference} was cancelled.")
    except ValueError as exc:
        messages.error(request, str(exc))
    return redirect(obj)


@login_required
def request_delete(request, pk):
    obj = _get_request_for(request.user, pk)
    allowed = request.user.is_staff or (
        obj.customer_id == request.user.pk
        and obj.status in (ServiceRequest.Status.CANCELLED, ServiceRequest.Status.REJECTED))
    if not allowed:
        messages.error(request, "Only cancelled or rejected requests can be deleted.")
        return redirect(obj)
    if request.method == "POST":
        ref = obj.reference
        obj.delete()
        messages.warning(request, f"Request {ref} was deleted.")
        return redirect("dashboard")
    return render(request, "services/confirm_delete.html",
                  {"object": obj, "kind": "request", "cancel_url": obj.get_absolute_url()})


# ---------------------------------------------------------------------------
# Functionality 3 - Provider workflow (accept / reject / start / complete)
# ---------------------------------------------------------------------------
@login_required
@require_POST
def request_update_status(request, pk):
    obj = _get_request_for(request.user, pk)
    provider = _provider_of(request.user)
    if not (request.user.is_staff or (provider and obj.provider_id == provider.pk)):
        return HttpResponseForbidden()
    form = StatusUpdateForm(request.POST, request_obj=obj)
    if form.is_valid():
        if form.cleaned_data.get("estimated_cost") is not None:
            obj.estimated_cost = form.cleaned_data["estimated_cost"]
        new_status = form.cleaned_data["status"]
        obj.change_status(new_status, request.user, form.cleaned_data.get("note", ""))
        messages.success(request, f"{obj.reference} is now '{obj.get_status_display()}'.")
    else:
        messages.error(request, "Please choose a valid next status.")
    return redirect(obj)


# ---------------------------------------------------------------------------
# Functionality 4 - Reviews & ratings
# ---------------------------------------------------------------------------
@login_required
@require_POST
def request_review(request, pk):
    obj = _get_request_for(request.user, pk)
    if obj.customer_id != request.user.pk or not obj.can_review:
        messages.error(request, "You can only review your own completed jobs once.")
        return redirect(obj)
    form = ReviewForm(request.POST)
    if form.is_valid():
        obj.review = form.to_review()
        obj.save(update_fields=["review", "updated_at"])
        obj.provider.refresh_rating()
        messages.success(request, "Thank you! Your review was published.")
    return redirect(obj)


# ---------------------------------------------------------------------------
# Staff: database insights (indexes, explain, aggregation)
# ---------------------------------------------------------------------------
@staff_required
def db_insights(request):
    stats, pipeline = mongo_utils.provider_stats()
    context = {
        "indexes": mongo_utils.list_indexes(),
        "queries": mongo_utils.representative_queries(),
        "provider_stats": stats,
        "status_counts": mongo_utils.status_breakdown(),
    }
    return render(request, "services/db_insights.html", context)
