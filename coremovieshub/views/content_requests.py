from __future__ import annotations

from datetime import timedelta

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from coremovieshub.forms import ContentRequestForm
from coremovieshub.models import ContentRequest, TelegramMovie
from coremovieshub.services.content_requests import notify_content_requester
from coremovieshub.services.user_activity import record_user_activity


OPEN_STATUSES = [
    ContentRequest.Status.NEW,
    ContentRequest.Status.REVIEWING,
    ContentRequest.Status.SEARCHING,
]


@login_required
@require_http_methods(["GET", "POST"])
def create_content_request(request):
    if request.method == "POST":
        form = ContentRequestForm(request.POST)
        active_count = ContentRequest.objects.filter(
            requester=request.user, status__in=OPEN_STATUSES
        ).count()
        recent_count = ContentRequest.objects.filter(
            requester=request.user,
            submitted_at__gte=timezone.now() - timedelta(hours=24),
        ).count()
        if active_count >= 5 or recent_count >= 8:
            messages.warning(
                request,
                "You have reached the request limit for now. Please wait for an existing request to be updated.",
            )
            return redirect("my_content_requests")
        if form.is_valid():
            content_request = form.save(commit=False)
            content_request.requester = request.user
            content_request.save()
            record_user_activity(
                request.user,
                "content_requested",
                f"Requested content: {content_request.title}",
                metadata={"content_request_id": content_request.pk, "content_type": content_request.content_type},
            )
            # The requester receives a receipt where delivery channels are configured;
            # the request remains visible in My Requests regardless of DM/email availability.
            notify_content_requester(content_request)
            messages.success(
                request,
                "Your request has been sent. Our target is to review it within 12 hours; follow its progress in My Requests.",
            )
            return redirect("my_content_requests")
    else:
        initial = {}
        if request.GET.get("title"):
            initial["title"] = request.GET.get("title", "")[:180]
        if request.GET.get("content_type") in dict(ContentRequest.ContentType.choices):
            initial["content_type"] = request.GET.get("content_type")
        form = ContentRequestForm(initial=initial)

    return render(request, "content_requests/create.html", {"form": form})


@login_required
def my_content_requests(request):
    queryset = ContentRequest.objects.filter(requester=request.user).select_related("published_movie")
    status_filter = request.GET.get("status", "").strip()
    if status_filter in dict(ContentRequest.Status.choices):
        queryset = queryset.filter(status=status_filter)
    page_obj = Paginator(queryset, 12).get_page(request.GET.get("page"))
    return render(request, "content_requests/my_requests.html", {
        "page_obj": page_obj,
        "status_choices": ContentRequest.Status.choices,
        "selected_status": status_filter,
    })


@staff_member_required
def manage_content_requests(request):
    queryset = ContentRequest.objects.select_related("requester", "published_movie")
    status_filter = request.GET.get("status", "").strip()
    search = request.GET.get("q", "").strip()
    if status_filter in dict(ContentRequest.Status.choices):
        queryset = queryset.filter(status=status_filter)
    if search:
        queryset = queryset.filter(
            Q(title__icontains=search)
            | Q(requester__username__icontains=search)
            | Q(requester__email__icontains=search)
        )
    now = timezone.now()
    counts = ContentRequest.objects.aggregate(
        total=Count("id"),
        open=Count("id", filter=Q(status__in=OPEN_STATUSES)),
        overdue=Count("id", filter=Q(status__in=OPEN_STATUSES, due_at__lt=now)),
        published=Count("id", filter=Q(status=ContentRequest.Status.PUBLISHED)),
    )
    page_obj = Paginator(queryset, 25).get_page(request.GET.get("page"))
    return render(request, "dashboard/content_requests.html", {
        "page_obj": page_obj,
        "status_choices": ContentRequest.Status.choices,
        "selected_status": status_filter,
        "search": search,
        "counts": counts,
    })


@staff_member_required
@require_http_methods(["GET", "POST"])
def manage_content_request_detail(request, request_id):
    content_request = get_object_or_404(
        ContentRequest.objects.select_related("requester", "published_movie"), pk=request_id
    )
    if request.method == "POST":
        status = request.POST.get("status", "").strip()
        staff_note = request.POST.get("staff_note", "").strip()[:5000]
        movie_id = request.POST.get("published_movie", "").strip()
        valid_statuses = dict(ContentRequest.Status.choices)
        if status not in valid_statuses:
            messages.error(request, "Choose a valid request status.")
            return redirect("manage_content_request_detail", request_id=content_request.pk)

        published_movie = None
        if movie_id:
            published_movie = get_object_or_404(TelegramMovie, pk=movie_id)
        if status == ContentRequest.Status.PUBLISHED and published_movie is None:
            messages.error(request, "Select the MoviesHub title that fulfils this request before marking it published.")
            return redirect("manage_content_request_detail", request_id=content_request.pk)

        old_status = content_request.status
        old_movie_id = content_request.published_movie_id
        new_movie_id = getattr(published_movie, "pk", None)
        changed = old_status != status or content_request.staff_note != staff_note or old_movie_id != new_movie_id
        if changed:
            with transaction.atomic():
                content_request.status = status
                content_request.staff_note = staff_note
                content_request.published_movie = published_movie
                if status in {ContentRequest.Status.PUBLISHED, ContentRequest.Status.UNAVAILABLE, ContentRequest.Status.CLOSED}:
                    content_request.completed_at = content_request.completed_at or timezone.now()
                else:
                    content_request.completed_at = None
                content_request.save()
            if old_status != status or (status == ContentRequest.Status.PUBLISHED and old_movie_id != new_movie_id):
                notify_content_requester(content_request)
            record_user_activity(
                content_request.requester,
                "content_request_updated",
                f"Content request updated: {content_request.title} → {content_request.get_status_display()}",
                actor=request.user,
                metadata={"content_request_id": content_request.pk, "status": status},
            )
            if status == ContentRequest.Status.PUBLISHED:
                record_user_activity(
                    content_request.requester,
                    "content_request_published",
                    f"Requested content published: {content_request.title}",
                    actor=request.user,
                    metadata={"content_request_id": content_request.pk, "movie_id": published_movie.pk},
                )
            messages.success(request, "Request updated and requester notification attempted.")
        else:
            messages.info(request, "No changes to save.")
        return redirect("manage_content_request_detail", request_id=content_request.pk)

    movies = TelegramMovie.objects.order_by("title")
    return render(request, "dashboard/content_request_detail.html", {
        "content_request": content_request,
        "status_choices": ContentRequest.Status.choices,
        "movies": movies,
    })
