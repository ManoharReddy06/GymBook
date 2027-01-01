"""Views for Progress Tracking plans, body measurements, and progress photos."""

from collections import OrderedDict
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
import io
import mimetypes
import os
from urllib.parse import urlencode
from urllib.request import urlopen
import zipfile

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.http import require_GET, require_POST, require_http_methods
from PIL import Image, UnidentifiedImageError

from gymtracker.history_utils import (
    build_history_pdf_response,
    parse_history_date_filter,
)
from workouts.constants import DAYS_OF_WEEK
from workouts.models import format_decimal_clean

from .models import (
    MEASUREMENT_SPECS,
    ProgressEntry,
    ProgressGoalMilestone,
    ProgressPhoto,
    ProgressPhotoDownload,
    ProgressPlanPreference,
    compute_bmi,
    compute_bmi_weight_ranges,
    compute_target_status,
    format_feet_inches,
    ordinal_day,
)

MAX_PHOTOS_PER_UPLOAD = 6
MAX_PHOTO_BYTES = 10 * 1024 * 1024  # 10 MB free-tier upload cap
VALID_VIEW_MODES = ("all", "weekly", "monthly", "yearly")
PROGRESS_CLEAR_FORM_SESSION_KEY = "progress_clear_form_after_save"


def _parse_iso_date(raw_value: str | None) -> date | None:
    """Parse a YYYY-MM-DD date string safely, returning None if blank or invalid."""
    if not raw_value:
        return None
    try:
        return date.fromisoformat(raw_value.strip())
    except ValueError:
        return None


def _parse_decimal(
    raw_value: str | None,
    label: str,
    minimum: Decimal,
    maximum: Decimal,
) -> tuple[Decimal | None, str | None]:
    """Validate an optional decimal measurement within inclusive bounds."""
    cleaned = (raw_value or "").strip()
    if not cleaned:
        return None, None
    try:
        value = Decimal(cleaned)
    except (InvalidOperation, ValueError):
        return None, f"{label} must be a valid number."

    if value < minimum or value > maximum:
        return None, f"{label} must be between {minimum} and {maximum}."
    return value, None


def _validate_uploaded_photos(uploaded_files) -> str | None:
    """Verify uploaded files are valid images within count and size limits."""
    if not uploaded_files:
        return None
    if len(uploaded_files) > MAX_PHOTOS_PER_UPLOAD:
        return f"Please upload at most {MAX_PHOTOS_PER_UPLOAD} photos at a time."

    for uploaded in uploaded_files:
        if uploaded.size > MAX_PHOTO_BYTES:
            return f"{uploaded.name} exceeds the 10 MB per-photo upload limit."
        try:
            with Image.open(uploaded) as img:
                img.verify()
            uploaded.seek(0)
        except (UnidentifiedImageError, OSError, ValueError):
            return f"{uploaded.name} is not a valid image file (use JPG, PNG, or WebP)."
    return None


def _delete_stored_photo(image_field) -> None:
    """Remove an uploaded photo from storage cleanly after database deletion."""
    if image_field and image_field.name:
        try:
            image_field.delete(save=False)
        except OSError:
            pass


def _build_progress_redirect(target_date: date | None, view_mode: str, history_date: date | None = None):
    """Build redirect URL back to progress tracking preserving active date and view mode."""
    url = reverse("accounts:progress_tracking")
    params = []
    if target_date:
        params.append(f"date={target_date.isoformat()}")
    if view_mode in VALID_VIEW_MODES and view_mode != "all":
        params.append(f"view={view_mode}")
    if history_date:
        params.append(f"history_date={history_date.isoformat()}")
    if params:
        return redirect(f"{url}?{'&'.join(params)}")
    return redirect(url)


def _format_weight_delta(diff: Decimal) -> dict[str, str]:
    """Format a weight delta value with sign and display class hint."""
    clean = format_decimal_clean(abs(diff))
    if diff > 0:
        return {"text": f"+{clean} kg", "trend": "up"}
    if diff < 0:
        return {"text": f"-{clean} kg", "trend": "down"}
    return {"text": "0 kg", "trend": "flat"}


def _validate_goal_direction(
    goal_type: str,
    baseline_weight: Decimal | None,
    target_weight: Decimal,
) -> str | None:
    """Ensure Bulk targets exceed baseline weight and Cut targets sit below baseline weight."""
    if baseline_weight is None:
        return None
    if goal_type == ProgressPlanPreference.GOAL_BULK and target_weight <= baseline_weight:
        return "For Bulk (Weight Gain), Target Weight must be higher than Current Weight."
    if goal_type == ProgressPlanPreference.GOAL_CUT and target_weight >= baseline_weight:
        return "For Cut (Weight Loss), Target Weight must be lower than Current Weight."
    return None


def _handle_save_plan(request, plan: ProgressPlanPreference):
    """Persist Bulk/Cut goal, starting/target weights, height, and check-in cadence."""
    goal_type = request.POST.get("goal_type", ProgressPlanPreference.GOAL_BULK).strip()
    if goal_type not in {
        ProgressPlanPreference.GOAL_BULK,
        ProgressPlanPreference.GOAL_CUT,
    }:
        messages.error(request, "Please select Bulk (Weight Gain) or Cut (Weight Loss).")
        return

    starting_weight_kg, err = _parse_decimal(
        request.POST.get("starting_weight_kg"),
        "Current Weight (kg)",
        Decimal("10"),
        Decimal("500"),
    )
    if err:
        messages.error(request, err)
        return
    if starting_weight_kg is None:
        messages.error(request, "Please enter your current weight (kg) in your progress plan.")
        return

    target_weight_kg, err = _parse_decimal(
        request.POST.get("target_weight_kg"),
        "Target Weight (kg)",
        Decimal("10"),
        Decimal("500"),
    )
    if err:
        messages.error(request, err)
        return
    if target_weight_kg is None:
        messages.error(request, "Please enter your target weight (kg) in your progress plan.")
        return

    direction_err = _validate_goal_direction(goal_type, starting_weight_kg, target_weight_kg)
    if direction_err:
        messages.error(request, direction_err)
        return

    height_cm, err = _parse_decimal(
        request.POST.get("height_cm"),
        "Height (cm)",
        Decimal("50"),
        Decimal("300"),
    )
    if err:
        messages.error(request, err)
        return

    frequency = request.POST.get("frequency", "").strip()
    if frequency not in {
        ProgressPlanPreference.FREQUENCY_DAILY,
        ProgressPlanPreference.FREQUENCY_WEEKLY,
        ProgressPlanPreference.FREQUENCY_MONTHLY,
    }:
        messages.error(request, "Please select Every Day, Weekly, or Monthly for your progress plan.")
        return

    unit = request.POST.get("measurement_unit", ProgressPlanPreference.UNIT_INCHES).strip()
    if unit not in {ProgressPlanPreference.UNIT_INCHES, ProgressPlanPreference.UNIT_CM}:
        unit = ProgressPlanPreference.UNIT_INCHES

    weekly_day = plan.weekly_day
    monthly_day = plan.monthly_day

    if frequency == ProgressPlanPreference.FREQUENCY_WEEKLY:
        try:
            weekly_day = int(request.POST.get("weekly_day", "5"))
        except ValueError:
            weekly_day = -1
        if weekly_day not in range(7):
            messages.error(request, "Please select which day of the week you want to check in.")
            return

    if frequency == ProgressPlanPreference.FREQUENCY_MONTHLY:
        try:
            monthly_day = int(request.POST.get("monthly_day", "1"))
        except ValueError:
            monthly_day = 0
        if monthly_day < 1 or monthly_day > 31:
            messages.error(request, "Please choose a valid day of the month between 1 and 31.")
            return

    plan.goal_type = goal_type
    plan.starting_weight_kg = starting_weight_kg
    plan.target_weight_kg = target_weight_kg
    plan.height_cm = height_cm
    plan.frequency = frequency
    plan.weekly_day = weekly_day
    plan.monthly_day = monthly_day
    plan.measurement_unit = unit
    plan.setup_completed = True
    plan.save()
    messages.success(
        request,
        (
            f"Progress plan saved: {plan.get_goal_type_display()} • "
            f"Target {format_decimal_clean(plan.target_weight_kg)} kg ({plan.summary_text()})."
        ),
    )


def _handle_set_new_target(request, plan: ProgressPlanPreference):
    """Archive a reached milestone and advance the user's goal to a new target weight."""
    if not plan.setup_completed:
        messages.warning(request, "Please choose and save your progress plan first.")
        return

    goal_type = request.POST.get("goal_type", plan.goal_type).strip()
    if goal_type not in {
        ProgressPlanPreference.GOAL_BULK,
        ProgressPlanPreference.GOAL_CUT,
    }:
        messages.error(request, "Please select Bulk (Weight Gain) or Cut (Weight Loss).")
        return

    new_target_kg, err = _parse_decimal(
        request.POST.get("new_target_weight_kg"),
        "New Target Weight (kg)",
        Decimal("10"),
        Decimal("500"),
    )
    if err:
        messages.error(request, err)
        return
    if new_target_kg is None:
        messages.error(request, "Please enter a new target weight (kg).")
        return

    latest_entry = (
        ProgressEntry.objects.filter(user=request.user, weight_kg__isnull=False)
        .order_by("-date", "-updated_at")
        .first()
    )
    baseline_weight = latest_entry.weight_kg if latest_entry else plan.starting_weight_kg
    if baseline_weight is None:
        messages.error(request, "Current weight is required before setting a new target.")
        return

    direction_err = _validate_goal_direction(goal_type, baseline_weight, new_target_kg)
    if direction_err:
        messages.error(request, direction_err)
        return

    prev_status = compute_target_status(
        plan.goal_type,
        baseline_weight,
        plan.target_weight_kg,
        plan.starting_weight_kg,
    )
    archived_prev = False
    prev_target_text = (
        f"{format_decimal_clean(plan.target_weight_kg)} kg"
        if plan.target_weight_kg is not None
        else ""
    )

    with transaction.atomic():
        if prev_status and prev_status["reached"] and plan.target_weight_kg is not None:
            ProgressGoalMilestone.objects.create(
                user=request.user,
                goal_type=plan.goal_type,
                starting_weight_kg=plan.starting_weight_kg,
                target_weight_kg=plan.target_weight_kg,
                achieved_weight_kg=baseline_weight,
                achieved_date=latest_entry.date if latest_entry else timezone.localdate(),
            )
            archived_prev = True

        plan.goal_type = goal_type
        plan.starting_weight_kg = baseline_weight
        plan.target_weight_kg = new_target_kg
        plan.save(
            update_fields=[
                "goal_type",
                "starting_weight_kg",
                "target_weight_kg",
                "updated_at",
            ]
        )

    new_target_text = f"{format_decimal_clean(new_target_kg)} kg"
    if archived_prev and prev_target_text:
        messages.success(
            request,
            f"Target {prev_target_text} completed! New {plan.get_goal_type_display()} target set to {new_target_text}.",
        )
    else:
        messages.success(
            request,
            f"Target updated: {plan.get_goal_type_display()} → {new_target_text}.",
        )


def _get_last_recorded_height(
    user,
    plan: ProgressPlanPreference,
    before_date: date | None = None,
) -> Decimal | None:
    """Return the most recently entered height (cm) before before_date, or latest/plan fallback."""
    qs = ProgressEntry.objects.filter(user=user, height_cm__isnull=False)
    if before_date is not None:
        prior = qs.filter(date__lt=before_date).order_by("-date", "-updated_at").first()
        if prior and prior.height_cm is not None:
            return prior.height_cm

    latest = qs.order_by("-date", "-updated_at").first()
    if latest and latest.height_cm is not None:
        return latest.height_cm
    return plan.height_cm


def _handle_save_entry(request, plan: ProgressPlanPreference) -> date | None:
    """Validate and save body measurements and optional progress photos for a specific date."""
    if not plan.setup_completed:
        messages.warning(request, "Please choose and save your progress plan first.")
        return None

    target_date = _parse_iso_date(request.POST.get("date"))
    if target_date is None:
        messages.error(request, "Please choose a valid check-in date.")
        return None

    unit = request.POST.get("measurement_unit", plan.measurement_unit).strip()
    if unit not in {ProgressPlanPreference.UNIT_INCHES, ProgressPlanPreference.UNIT_CM}:
        unit = plan.measurement_unit

    weight_kg, err = _parse_decimal(
        request.POST.get("weight_kg"), "Weight (kg)", Decimal("10"), Decimal("500")
    )
    if err:
        messages.error(request, err)
        return target_date

    height_cm, err = _parse_decimal(
        request.POST.get("height_cm"), "Height (cm)", Decimal("50"), Decimal("300")
    )
    if err:
        messages.error(request, err)
        return target_date

    if height_cm is None and request.POST.get("use_last_height") == "1":
        height_cm = _get_last_recorded_height(
            request.user,
            plan,
            before_date=target_date,
        )

    parsed_measurements: dict[str, Decimal | None] = {}
    for spec in MEASUREMENT_SPECS:
        field_name = spec["field"]
        val, err = _parse_decimal(
            request.POST.get(field_name),
            spec["label"],
            Decimal("3"),
            Decimal("300"),
        )
        if err:
            messages.error(request, err)
            return target_date
        parsed_measurements[field_name] = val

    notes = request.POST.get("notes", "").strip()[:240]
    photo_caption = request.POST.get("photo_caption", "").strip()[:80]
    uploaded_files = request.FILES.getlist("photos")

    photo_err = _validate_uploaded_photos(uploaded_files)
    if photo_err:
        messages.error(request, photo_err)
        return target_date

    existing_entry = ProgressEntry.objects.filter(user=request.user, date=target_date).first()
    has_any_data = (
        weight_kg is not None
        or height_cm is not None
        or any(val is not None for val in parsed_measurements.values())
        or bool(notes)
        or bool(uploaded_files)
    )

    if not existing_entry and not has_any_data:
        messages.error(
            request,
            "Enter your weight, at least one body measurement, or choose a photo to save.",
        )
        return target_date

    loaded_same_date = (
        request.POST.get("loaded_entry_date", "").strip() == target_date.isoformat()
    )

    with transaction.atomic():
        if existing_entry:
            entry = existing_entry
            entry.measurement_unit = unit
            if loaded_same_date:
                entry.weight_kg = weight_kg
                entry.height_cm = height_cm
                for field_name, val in parsed_measurements.items():
                    setattr(entry, field_name, val)
                entry.notes = notes
            else:
                if weight_kg is not None:
                    entry.weight_kg = weight_kg
                if height_cm is not None:
                    entry.height_cm = height_cm
                for field_name, val in parsed_measurements.items():
                    if val is not None:
                        setattr(entry, field_name, val)
                if notes:
                    entry.notes = notes
            entry.save()
        else:
            entry = ProgressEntry.objects.create(
                user=request.user,
                date=target_date,
                weight_kg=weight_kg,
                height_cm=height_cm,
                measurement_unit=unit,
                notes=notes,
                **parsed_measurements,
            )

        for uploaded in uploaded_files:
            ProgressPhoto.objects.create(
                entry=entry,
                user=request.user,
                image=uploaded,
                caption=photo_caption,
            )

    photo_note = (
        f" with {len(uploaded_files)} photo{'s' if len(uploaded_files) != 1 else ''}"
        if uploaded_files
        else ""
    )
    messages.success(
        request,
        f"Saved progress check-in for {target_date.strftime('%b %d, %Y')}{photo_note}.",
    )
    request.session[PROGRESS_CLEAR_FORM_SESSION_KEY] = True
    return target_date


def _build_entry_cards(entries: list[ProgressEntry], plan: ProgressPlanPreference):
    """Build display cards for all progress entries ordered newest first."""
    entries_asc = sorted(entries, key=lambda item: item.date)
    prev_weight: Decimal | None = None
    delta_by_id: dict[int, dict[str, str]] = {}
    latest_known_height: Decimal | None = plan.height_cm
    fallback_height_by_id: dict[int, Decimal | None] = {}

    for entry in entries_asc:
        if entry.height_cm is not None:
            latest_known_height = entry.height_cm
        fallback_height_by_id[entry.id] = latest_known_height
        if entry.weight_kg is not None:
            if prev_weight is not None:
                delta_by_id[entry.id] = _format_weight_delta(entry.weight_kg - prev_weight)
            prev_weight = entry.weight_kg

    cards = []
    total_photos = 0
    goal_type = plan.goal_type if plan.setup_completed else None
    target_weight = plan.target_weight_kg if plan.setup_completed else None

    for entry in entries:
        photos = [
            {
                "id": photo.id,
                "url": photo.image.url,
                "caption": photo.caption,
                "download_url": reverse("accounts:download_progress_photo", args=[photo.id]),
            }
            for photo in entry.photos.all()
        ]
        total_photos += len(photos)
        target_status = (
            compute_target_status(
                plan.goal_type,
                entry.weight_kg,
                plan.target_weight_kg,
                plan.starting_weight_kg,
            )
            if plan.setup_completed
            else None
        )
        cards.append(
            {
                "id": entry.id,
                "date": entry.date,
                "date_iso": entry.date.isoformat(),
                "formatted_date": entry.date.strftime("%A, %b %d, %Y"),
                "is_plan_day": plan.setup_completed and plan.is_due_on(entry.date),
                "weight_display": (
                    f"{format_decimal_clean(entry.weight_kg)} kg"
                    if entry.weight_kg is not None
                    else ""
                ),
                "weight_kg": entry.weight_kg,
                "weight_delta": delta_by_id.get(entry.id),
                "target_status": target_status,
                "details": entry.details_list(
                    fallback_height_cm=fallback_height_by_id.get(entry.id, plan.height_cm),
                    goal_type=goal_type,
                    target_weight_kg=target_weight,
                ),
                "photos": photos,
                "photo_count": len(photos),
                "download_all_url": reverse("accounts:download_entry_photos", args=[entry.id]) if photos else "",
                "notes": entry.notes,
            }
        )

    weighted_entries = [entry for entry in entries_asc if entry.weight_kg is not None]
    latest_weight_kg: Decimal | None = None
    latest_weight_display = "--"
    total_weight_delta = None
    if weighted_entries:
        latest_weight_kg = weighted_entries[-1].weight_kg
        earliest_w = weighted_entries[0].weight_kg
        latest_weight_display = f"{format_decimal_clean(latest_weight_kg)} kg"
        if len(weighted_entries) > 1 and latest_weight_kg is not None and earliest_w is not None:
            total_weight_delta = _format_weight_delta(latest_weight_kg - earliest_w)

    return {
        "entry_cards": cards,
        "latest_known_height": latest_known_height,
        "latest_weight_kg": latest_weight_kg,
        "latest_weight_display": latest_weight_display,
        "total_weight_delta": total_weight_delta,
        "total_checkins": len(entries),
        "total_photos": total_photos,
    }


def _build_grouped_periods(entry_cards: list[dict], view_mode: str) -> list[dict]:
    """Aggregate progress cards into weekly, monthly, or yearly summary groups."""
    groups: OrderedDict[tuple, dict] = OrderedDict()

    for card in entry_cards:
        entry_date: date = card["date"]
        if view_mode == "weekly":
            iso_year, iso_week, _ = entry_date.isocalendar()
            week_start = date.fromisocalendar(iso_year, iso_week, 1)
            week_end = week_start + timedelta(days=6)
            key = (iso_year, iso_week)
            title = f"Week {iso_week}, {iso_year}"
            subtitle = f"{week_start.strftime('%b %d')} – {week_end.strftime('%b %d, %Y')}"
        elif view_mode == "monthly":
            key = (entry_date.year, entry_date.month)
            title = entry_date.strftime("%B %Y")
            subtitle = "Monthly summary"
        else:
            key = (entry_date.year,)
            title = str(entry_date.year)
            subtitle = "Yearly summary"

        if key not in groups:
            groups[key] = {
                "title": title,
                "subtitle": subtitle,
                "entries": [],
                "photos": [],
                "latest_details": card["details"],
                "latest_date_iso": card["date_iso"],
            }
        group = groups[key]
        group["entries"].append(card)
        group["photos"].extend(card["photos"])
        if not group["latest_details"] and card["details"]:
            group["latest_details"] = card["details"]

    summaries = []
    for group in groups.values():
        weights = [item["weight_kg"] for item in group["entries"] if item["weight_kg"] is not None]
        avg_weight_display = ""
        latest_weight_display = ""
        period_delta = None
        if weights:
            avg_weight = (sum(weights) / Decimal(len(weights))).quantize(Decimal("0.1"))
            avg_weight_display = f"{format_decimal_clean(avg_weight)} kg"
            latest_weight_display = f"{format_decimal_clean(weights[0])} kg"
            if len(weights) > 1:
                period_delta = _format_weight_delta(weights[0] - weights[-1])

        summaries.append(
            {
                "title": group["title"],
                "subtitle": group["subtitle"],
                "checkin_count": len(group["entries"]),
                "photo_count": len(group["photos"]),
                "photos": group["photos"],
                "latest_details": group["latest_details"],
                "avg_weight_display": avg_weight_display,
                "latest_weight_display": latest_weight_display,
                "period_delta": period_delta,
                "latest_date_iso": group["latest_date_iso"],
            }
        )
    return summaries


@login_required
@require_http_methods(["GET", "POST"])
def progress_tracking(request):
    """Progress Tracking page for cadence setup, measurements, date photos, and history."""
    plan, _ = ProgressPlanPreference.objects.get_or_create(user=request.user)

    if request.method == "POST":
        action = request.POST.get("action", "").strip()
        view_mode = request.POST.get("view_mode", "all").strip()
        selected_date = _parse_iso_date(request.POST.get("current_date")) or _parse_iso_date(
            request.POST.get("date")
        )
        history_date = _parse_iso_date(request.POST.get("history_date"))

        if action == "save_plan":
            _handle_save_plan(request, plan)
            return _build_progress_redirect(selected_date, view_mode, history_date)

        if action == "set_new_target":
            _handle_set_new_target(request, plan)
            return _build_progress_redirect(selected_date, view_mode, history_date)

        if action == "reopen_plan":
            plan.setup_completed = False
            plan.save(update_fields=["setup_completed", "updated_at"])
            return _build_progress_redirect(selected_date, view_mode, history_date)

        if action == "save_entry":
            saved_date = _handle_save_entry(request, plan)
            return _build_progress_redirect(saved_date or selected_date, view_mode, history_date)

        if action == "delete_photo":
            photo_id = request.POST.get("photo_id", "").strip()
            if photo_id.isdigit():
                photo = ProgressPhoto.objects.filter(
                    id=int(photo_id), user=request.user
                ).first()
                if photo:
                    image_field = photo.image
                    photo.delete()
                    transaction.on_commit(lambda: _delete_stored_photo(image_field))
                    messages.info(request, "Progress photo removed.")
            return _build_progress_redirect(selected_date, view_mode, history_date)

        if action == "delete_entry":
            entry_id = request.POST.get("entry_id", "").strip()
            if entry_id.isdigit():
                entry = (
                    ProgressEntry.objects.filter(id=int(entry_id), user=request.user)
                    .prefetch_related("photos")
                    .first()
                )
                if entry:
                    photo_fields = [photo.image for photo in entry.photos.all()]
                    entry_date_label = entry.date.strftime("%b %d, %Y")
                    entry.delete()
                    for image_field in photo_fields:
                        transaction.on_commit(
                            lambda img=image_field: _delete_stored_photo(img)
                        )
                    messages.info(request, f"Deleted check-in for {entry_date_label}.")
            return _build_progress_redirect(selected_date, view_mode, history_date)

        messages.error(request, "Unsupported progress action.")
        return _build_progress_redirect(selected_date, view_mode, history_date)

    today = timezone.localdate()
    selected_date = _parse_iso_date(request.GET.get("date")) or today
    view_mode = request.GET.get("view", "all").strip()
    if view_mode not in VALID_VIEW_MODES:
        view_mode = "all"
    date_filter = parse_history_date_filter(request.GET, single_date_param="history_date")

    all_entries = list(
        ProgressEntry.objects.filter(user=request.user)
        .prefetch_related("photos")
        .order_by("-date", "-updated_at")
    )
    summary_data = _build_entry_cards(all_entries, plan)

    filtered_cards = [
        card for card in summary_data["entry_cards"]
        if date_filter["matches"](card["date"])
    ]
    filtered_photos_count = sum(card["photo_count"] for card in filtered_cards)
    filtered_weighted = sorted(
        [card for card in filtered_cards if card["weight_kg"] is not None],
        key=lambda c: c["date"],
    )
    filtered_weight_delta = None
    filtered_avg_weight_display = "--"
    if filtered_weighted:
        avg_w = (
            sum(c["weight_kg"] for c in filtered_weighted) / Decimal(len(filtered_weighted))
        ).quantize(Decimal("0.1"))
        filtered_avg_weight_display = f"{format_decimal_clean(avg_w)} kg"
        if len(filtered_weighted) > 1:
            filtered_weight_delta = _format_weight_delta(
                filtered_weighted[-1]["weight_kg"] - filtered_weighted[0]["weight_kg"]
            )

    grouped_periods = (
        _build_grouped_periods(filtered_cards, view_mode)
        if view_mode in {"weekly", "monthly", "yearly"}
        else []
    )

    if view_mode == "all":
        page_obj = Paginator(filtered_cards, 5).get_page(request.GET.get("page"))
        page_history_cards = page_obj.object_list
        page_grouped_periods = []
    else:
        page_obj = Paginator(grouped_periods, 5).get_page(request.GET.get("page"))
        page_history_cards = []
        page_grouped_periods = page_obj.object_list

    pagination_params = {
        "date": selected_date.isoformat(),
        "view": view_mode,
    }
    pagination_params.update(date_filter["query_params"])
    pagination_query = urlencode(pagination_params)

    export_params = {"view": view_mode}
    export_params.update(date_filter["query_params"])
    export_pdf_url = f"{reverse('accounts:export_progress_history_pdf')}?{urlencode(export_params)}"
    clear_url = f"{reverse('accounts:progress_tracking')}?date={selected_date.isoformat()}&view={view_mode}#progress-history"
    filter_query_str = urlencode(date_filter["query_params"])

    clear_form_after_save = bool(
        request.session.pop(PROGRESS_CLEAR_FORM_SESSION_KEY, False)
    )

    loaded_entry = (
        None
        if clear_form_after_save
        else next(
            (entry for entry in all_entries if entry.date == selected_date),
            None,
        )
    )
    active_unit = loaded_entry.measurement_unit if loaded_entry else plan.measurement_unit
    measurement_inputs = [
        {
            "field": spec["field"],
            "label": spec["label"],
            "placeholder": spec["placeholder_cm"] if active_unit == "cm" else spec["placeholder_in"],
            "value": (
                format_decimal_clean(getattr(loaded_entry, spec["field"]))
                if loaded_entry and getattr(loaded_entry, spec["field"]) is not None
                else ""
            ),
        }
        for spec in MEASUREMENT_SPECS
    ]

    loaded_photos = (
        [
            {
                "id": photo.id,
                "url": photo.image.url,
                "caption": photo.caption,
                "download_url": reverse("accounts:download_progress_photo", args=[photo.id]),
            }
            for photo in loaded_entry.photos.all()
        ]
        if loaded_entry
        else []
    )
    loaded_entry_download_all_url = (
        reverse("accounts:download_entry_photos", args=[loaded_entry.id])
        if loaded_entry and loaded_photos
        else ""
    )

    next_due = plan.next_checkin_date(today)
    has_logged_today = any(entry.date == today for entry in all_entries)
    if has_logged_today and plan.is_due_on(today):
        due_status_text = "Completed for today"
    elif next_due == today:
        due_status_text = "Due today"
    else:
        due_status_text = f"Next check-in: {next_due.strftime('%a, %b %d')}"

    month_days = [{"value": d, "label": ordinal_day(d)} for d in range(1, 32)]

    effective_current_weight = (
        summary_data["latest_weight_kg"]
        if summary_data["latest_weight_kg"] is not None
        else plan.starting_weight_kg
    )
    effective_height = summary_data["latest_known_height"] or plan.height_cm
    current_bmi = compute_bmi(effective_current_weight, effective_height)
    target_bmi = compute_bmi(plan.target_weight_kg, effective_height)
    bmi_weight_ranges = compute_bmi_weight_ranges(effective_height)
    goal_status = (
        compute_target_status(
            plan.goal_type,
            effective_current_weight,
            plan.target_weight_kg,
            plan.starting_weight_kg,
        )
        if plan.setup_completed
        else None
    )

    plan_starting_weight_input = (
        format_decimal_clean(plan.starting_weight_kg)
        if plan.starting_weight_kg is not None
        else (
            format_decimal_clean(effective_current_weight)
            if effective_current_weight is not None
            else ""
        )
    )
    plan_target_weight_input = (
        format_decimal_clean(plan.target_weight_kg)
        if plan.target_weight_kg is not None
        else ""
    )
    plan_height_input = (
        format_decimal_clean(plan.height_cm)
        if plan.height_cm is not None
        else (
            format_decimal_clean(effective_height)
            if effective_height is not None
            else ""
        )
    )

    milestones = list(ProgressGoalMilestone.objects.filter(user=request.user)[:6])
    suggested_next_target = ""
    if effective_current_weight is not None:
        if plan.goal_type == ProgressPlanPreference.GOAL_CUT:
            suggested_next_target = format_decimal_clean(
                max(Decimal("30"), effective_current_weight - Decimal("5"))
            )
        else:
            suggested_next_target = format_decimal_clean(
                effective_current_weight + Decimal("5")
            )

    last_recorded_height_val = _get_last_recorded_height(
        request.user,
        plan,
        before_date=selected_date,
    )
    context = {
        "plan": plan,
        "show_plan_setup": not plan.setup_completed,
        "plan_summary": plan.summary_text(),
        "due_status_text": due_status_text,
        "days_of_week": DAYS_OF_WEEK,
        "month_days": month_days,
        "milestones": milestones,
        "suggested_next_target": suggested_next_target,
        "plan_starting_weight_input": plan_starting_weight_input,
        "plan_target_weight_input": plan_target_weight_input,
        "plan_height_input": plan_height_input,
        "effective_current_weight_display": (
            f"{format_decimal_clean(effective_current_weight)} kg"
            if effective_current_weight is not None
            else "--"
        ),
        "starting_weight_display": (
            f"{format_decimal_clean(plan.starting_weight_kg)} kg"
            if plan.starting_weight_kg is not None
            else "--"
        ),
        "target_weight_display": (
            f"{format_decimal_clean(plan.target_weight_kg)} kg"
            if plan.target_weight_kg is not None
            else "--"
        ),
        "effective_height_display": (
            f"{format_decimal_clean(effective_height)} cm"
            if effective_height is not None
            else ""
        ),
        "effective_height_cm_raw": (
            format_decimal_clean(effective_height) if effective_height is not None else ""
        ),
        "effective_current_weight_raw": (
            format_decimal_clean(effective_current_weight)
            if effective_current_weight is not None
            else ""
        ),
        "target_weight_raw": (
            format_decimal_clean(plan.target_weight_kg)
            if plan.target_weight_kg is not None
            else ""
        ),
        "current_bmi": current_bmi,
        "target_bmi": target_bmi,
        "bmi_weight_ranges": bmi_weight_ranges,
        "goal_status": goal_status,
        "selected_date_iso": selected_date.isoformat(),
        "selected_date_display": selected_date.strftime("%A, %b %d, %Y"),
        "loaded_entry": loaded_entry,
        "loaded_entry_date_iso": loaded_entry.date.isoformat() if loaded_entry else "",
        "loaded_weight": (
            format_decimal_clean(loaded_entry.weight_kg)
            if loaded_entry and loaded_entry.weight_kg is not None
            else ""
        ),
        "loaded_height": (
            format_decimal_clean(loaded_entry.height_cm)
            if loaded_entry and loaded_entry.height_cm is not None
            else ""
        ),
        "last_recorded_height": (
            format_decimal_clean(last_recorded_height_val)
            if last_recorded_height_val is not None
            else ""
        ),
        "last_recorded_height_ft_in": (
            format_feet_inches(last_recorded_height_val)
            if last_recorded_height_val is not None
            else ""
        ),
        "active_unit": active_unit,
        "measurement_inputs": measurement_inputs,
        "loaded_photos": loaded_photos,
        "loaded_entry_download_all_url": loaded_entry_download_all_url,
        "loaded_entry_photo_count": len(loaded_photos),
        "view_mode": view_mode,
        "history_date_iso": date_filter["single_date_iso"],
        "date_filter": date_filter,
        "filter_query_str": filter_query_str,
        "export_pdf_url": export_pdf_url,
        "clear_url": clear_url,
        "filtered_checkins_count": len(filtered_cards),
        "filtered_photos_count": filtered_photos_count,
        "filtered_weight_delta": filtered_weight_delta,
        "filtered_avg_weight_display": filtered_avg_weight_display,
        "history_cards": page_history_cards,
        "grouped_periods": page_grouped_periods,
        "page_obj": page_obj,
        "pagination_query": pagination_query,
        "latest_weight_display": summary_data["latest_weight_display"],
        "total_weight_delta": summary_data["total_weight_delta"],
        "total_checkins": summary_data["total_checkins"],
        "total_photos": summary_data["total_photos"],
    }
    return render(request, "progress/progress_tracking.html", context)


def _read_photo_bytes(photo: ProgressPhoto) -> bytes:
    """Read image bytes from local storage or fall back to its remote URL (e.g., Cloudinary)."""
    try:
        with photo.image.open("rb") as fh:
            return fh.read()
    except OSError:
        url = getattr(photo.image, "url", "")
        if url.startswith(("http://", "https://")):
            with urlopen(url, timeout=15) as remote:
                return remote.read()
        raise


def _photo_filename(entry_date: date, caption: str, original_name: str, index: int | None = None) -> str:
    """Build a clean, safe download filename for a progress photo."""
    _, ext = os.path.splitext(original_name or "")
    ext = ext.lower() if ext.lower() in {".jpg", ".jpeg", ".png", ".webp", ".gif"} else ".jpg"
    cap_slug = slugify(caption)[:36] if caption else ""
    parts = ["gymbook", entry_date.isoformat()]
    if index is not None:
        parts.append(str(index))
    if cap_slug:
        parts.append(cap_slug)
    return f"{'-'.join(parts)}{ext}"


@login_required
@require_GET
def download_progress_photo(request, photo_id: int):
    """Stream one user-owned progress photo as an attachment and record download history."""
    photo = (
        ProgressPhoto.objects.select_related("entry")
        .filter(pk=photo_id, user=request.user)
        .first()
    )
    if not photo:
        raise Http404("Photo not found.")

    try:
        raw_bytes = _read_photo_bytes(photo)
    except Exception:
        raise Http404("Photo file could not be read.")

    filename = _photo_filename(photo.entry.date, photo.caption, photo.image.name)
    content_type, _ = mimetypes.guess_type(filename)
    date_label = photo.entry.date.strftime("%b %d, %Y")
    label = f"{photo.caption} ({date_label})" if photo.caption else f"Photo ({date_label})"

    ProgressPhotoDownload.objects.create(
        user=request.user,
        download_type=ProgressPhotoDownload.TYPE_SINGLE,
        entry_date=photo.entry.date,
        label=label[:140],
        photo_count=1,
    )

    response = HttpResponse(raw_bytes, content_type=content_type or "application/octet-stream")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response["X-Content-Type-Options"] = "nosniff"
    return response


@login_required
@require_GET
def download_entry_photos(request, entry_id: int):
    """Download all photos for a dated progress entry as a ZIP (or single image if only 1)."""
    entry = (
        ProgressEntry.objects.filter(pk=entry_id, user=request.user)
        .prefetch_related("photos")
        .first()
    )
    if not entry:
        raise Http404("Progress entry not found.")

    photos = list(entry.photos.all())
    if not photos:
        raise Http404("No photos found for this date.")

    if len(photos) == 1:
        return download_progress_photo(request, photos[0].id)

    buffer = io.BytesIO()
    used_names: set[str] = set()
    added_count = 0
    with zipfile.ZipFile(buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for idx, photo in enumerate(photos, start=1):
            try:
                raw_bytes = _read_photo_bytes(photo)
            except Exception:
                continue
            arc_name = _photo_filename(entry.date, photo.caption, photo.image.name, index=idx)
            if arc_name in used_names:
                stem, ext = os.path.splitext(arc_name)
                arc_name = f"{stem}-{photo.id}{ext}"
            used_names.add(arc_name)
            zf.writestr(arc_name, raw_bytes)
            added_count += 1

    if added_count == 0:
        raise Http404("No readable photo files found.")

    date_label = entry.date.strftime("%b %d, %Y")
    ProgressPhotoDownload.objects.create(
        user=request.user,
        download_type=ProgressPhotoDownload.TYPE_BUNCH,
        entry_date=entry.date,
        label=f"{date_label} — {added_count} photos (ZIP)"[:140],
        photo_count=added_count,
    )

    zip_filename = f"gymbook-{entry.date.isoformat()}-photos.zip"
    response = HttpResponse(buffer.getvalue(), content_type="application/zip")
    response["Content-Disposition"] = f'attachment; filename="{zip_filename}"'
    response["X-Content-Type-Options"] = "nosniff"
    return response


@login_required
@require_GET
def photo_downloads_json(request):
    """Return the signed-in user's recent photo download history as JSON."""
    qs = ProgressPhotoDownload.objects.filter(user=request.user)
    return JsonResponse(
        {
            "count": qs.count(),
            "unread_count": qs.filter(is_seen=False).count(),
            "items": [item.to_payload() for item in qs[:25]],
        }
    )


@login_required
@require_POST
def mark_photo_downloads_seen(request):
    """Mark all unread photo download notifications as seen for the signed-in user."""
    ProgressPhotoDownload.objects.filter(user=request.user, is_seen=False).update(is_seen=True)
    return JsonResponse({"unread_count": 0})


@login_required
@require_GET
def export_progress_history_pdf(request):
    """Export the currently filtered progress tracking history as a shareable PDF report."""
    plan, _ = ProgressPlanPreference.objects.get_or_create(user=request.user)
    view_mode = request.GET.get("view", "all").strip()
    if view_mode not in VALID_VIEW_MODES:
        view_mode = "all"
    date_filter = parse_history_date_filter(request.GET, single_date_param="history_date")

    all_entries = list(
        ProgressEntry.objects.filter(user=request.user)
        .prefetch_related("photos")
        .order_by("-date", "-updated_at")
    )
    summary_data = _build_entry_cards(all_entries, plan)
    filtered_cards = [
        card for card in summary_data["entry_cards"]
        if date_filter["matches"](card["date"])
    ]

    weighted = sorted(
        [card for card in filtered_cards if card["weight_kg"] is not None],
        key=lambda c: c["date"],
    )
    latest_w = f"{format_decimal_clean(weighted[-1]['weight_kg'])} kg" if weighted else "--"
    total_change = (
        _format_weight_delta(weighted[-1]["weight_kg"] - weighted[0]["weight_kg"])["text"]
        if len(weighted) > 1
        else "--"
    )
    target_txt = (
        f"{format_decimal_clean(plan.target_weight_kg)} kg"
        if plan.setup_completed and plan.target_weight_kg is not None
        else "--"
    )
    photos_count = sum(card["photo_count"] for card in filtered_cards)
    mode_label = {
        "all": "Daily Check-Ins",
        "weekly": "Weekly Summary",
        "monthly": "Monthly Summary",
        "yearly": "Yearly Summary",
    }[view_mode]

    summary_items = [
        ("Check-Ins", str(len(filtered_cards))),
        ("Latest Weight", latest_w),
        ("Weight Change", total_change),
        ("Photos", str(photos_count)),
    ]

    if view_mode == "all":
        columns = ["Date", "Weight / Delta", "Measurements & BMI", "Photos", "Notes"]
        col_widths_mm = [34, 28, 64, 18, 38]
        rows = []
        for card in filtered_cards:
            weight_str = card["weight_display"] or "-"
            if card["weight_delta"]:
                weight_str += f"\n({card['weight_delta']['text']})"
            details_str = ", ".join(
                f"{d['label']}: {d['value']}" for d in card["details"]
            ) or "-"
            rows.append(
                [
                    card["formatted_date"],
                    weight_str,
                    details_str,
                    str(card["photo_count"]),
                    card["notes"] or "-",
                ]
            )
    else:
        grouped_periods = _build_grouped_periods(filtered_cards, view_mode)
        columns = ["Period", "Check-Ins", "Avg / Latest Weight", "Change", "Latest Details"]
        col_widths_mm = [38, 20, 34, 22, 68]
        rows = []
        for period in grouped_periods:
            w_parts = []
            if period["avg_weight_display"]:
                w_parts.append(f"Avg: {period['avg_weight_display']}")
            if period["latest_weight_display"]:
                w_parts.append(f"Latest: {period['latest_weight_display']}")
            details_str = ", ".join(
                f"{d['label']}: {d['value']}" for d in period["latest_details"]
            ) or "-"
            rows.append(
                [
                    f"{period['title']}\n{period['subtitle']}",
                    f"{period['checkin_count']} ({period['photo_count']} photos)",
                    "\n".join(w_parts) or "-",
                    period["period_delta"]["text"] if period["period_delta"] else "-",
                    details_str,
                ]
            )

    goal_note = (
        f"Active goal: {plan.get_goal_type_display()} | Target: {target_txt}. "
        if plan.setup_completed
        else ""
    )
    return build_history_pdf_response(
        filename_prefix="gymbook-progress-history",
        title="Progress Tracking Report",
        user=request.user,
        filter_label=f"{mode_label} | {date_filter['label']}",
        summary_items=summary_items,
        columns=columns,
        rows=rows,
        col_widths_mm=col_widths_mm,
        note=f"{goal_note}Export includes only entries matching the selected view and date filter.",
    )
