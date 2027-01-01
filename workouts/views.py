"""Views for Workout Tracking, per-set logging, and Workout History."""

from collections import OrderedDict
from datetime import date
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from gymtracker.history_utils import (
    build_history_pdf_response,
    parse_history_date_filter,
)

from .constants import (
    DAYS_OF_WEEK,
    DAY_NAME_BY_INDEX,
    SKIPPED_KEY,
    SKIPPED_OPTION,
    SPLIT_OPTIONS,
    SPLIT_OPTION_BY_KEY,
    VARIATION_LOOKUP,
    WORKOUT_VARIATIONS,
)
from .models import (
    WorkoutDateOverride,
    WorkoutLog,
    WorkoutPlanPreference,
    WorkoutSet,
    WorkoutSplit,
    format_decimal_clean,
)


def _parse_selected_splits(request):
    """Extract and validate split keys and optional custom note from POST data."""
    raw_keys = request.POST.getlist("splits")
    selected_keys = list(dict.fromkeys(key for key in raw_keys if key in SPLIT_OPTION_BY_KEY))
    custom_note = request.POST.get("custom_note", "").strip()[:80]
    return selected_keys, custom_note


def _parse_iso_date(raw_value):
    """Parse an ISO YYYY-MM-DD date string safely, returning None on invalid input."""
    if not raw_value:
        return None
    try:
        return date.fromisoformat(raw_value.strip())
    except ValueError:
        return None


def _parse_cardio_duration(request):
    """Validate and parse cardio duration in minutes from POST payload."""
    raw_minutes = request.POST.get("duration_minutes", "").strip()
    try:
        minutes = int(raw_minutes)
    except ValueError:
        return None, "Please enter a valid duration between 1 and 600 minutes."

    if minutes < 1 or minutes > 600:
        return None, "Cardio duration must be between 1 and 600 minutes."

    return minutes, None


def _parse_logged_sets(request, tracking_mode="weighted", optional_weight=False):
    """Validate and parse per-set weights (kg) and reps from POST payload."""
    reps_raw = request.POST.getlist("set_reps")
    weights_raw = request.POST.getlist("set_weight")
    weight_mode = request.POST.get("weight_mode", "").strip()

    if tracking_mode == "bodyweight":
        use_weights = optional_weight and weight_mode == "weighted"
    else:
        use_weights = not (optional_weight and weight_mode == "bodyweight")

    if not reps_raw or len(reps_raw) > 20:
        return None, "Please enter between 1 and 20 valid sets."

    if not use_weights:
        parsed_sets = []
        for idx, r_raw in enumerate(reps_raw, start=1):
            try:
                reps = int(r_raw.strip())
            except ValueError:
                return None, f"Set {idx} must have whole-number reps."
            if reps < 1 or reps > 500:
                return None, f"Set {idx} reps must be between 1 and 500."
            parsed_sets.append((Decimal("0"), reps))
        return parsed_sets, None

    if not weights_raw or len(weights_raw) != len(reps_raw):
        return None, "Please enter between 1 and 20 valid sets with weight and reps."

    parsed_sets = []
    for idx, (w_raw, r_raw) in enumerate(zip(weights_raw, reps_raw), start=1):
        try:
            weight = Decimal(w_raw.strip())
            reps = int(r_raw.strip())
        except (InvalidOperation, ValueError):
            return None, f"Set {idx} must have a valid numeric weight and whole-number reps."

        if weight < Decimal("0") or weight > Decimal("2000"):
            return None, f"Set {idx} weight must be between 0 and 2000 kg."
        if reps < 1 or reps > 500:
            return None, f"Set {idx} reps must be between 1 and 500."

        parsed_sets.append((weight, reps))

    return parsed_sets, None


def _build_day_cards(user):
    """Build ordered Monday-Sunday split card data for a user."""
    existing_by_day = {
        split.day_of_week: split
        for split in WorkoutSplit.objects.filter(user=user)
    }
    today_index = timezone.localdate().weekday()
    cards = []

    for day in DAYS_OF_WEEK:
        split = existing_by_day.get(day["index"])
        display_items = split.display_items() if split else []
        selected_keys = [
            key
            for key in (split.selected_splits if split else [])
            if key in SPLIT_OPTION_BY_KEY
        ]
        cards.append(
            {
                "index": day["index"],
                "name": day["name"],
                "short": day["short"],
                "icon": day["icon"],
                "is_today": day["index"] == today_index,
                "is_saved": bool(display_items),
                "display_items": display_items,
                "summary_text": split.summary_text() if split else "",
                "selected_keys": selected_keys,
                "selected_keys_csv": ",".join(selected_keys),
                "custom_note": split.custom_note if split else "",
            }
        )
    return cards


def _resolve_date_workout(user, target_date, day_cards):
    """Resolve active split items, keys, and override status for a chosen date."""
    if target_date is None:
        return {
            "has_date": False,
            "is_override": False,
            "is_rest_only": False,
            "is_skipped": False,
            "day_name": "",
            "formatted_date": "",
            "active_keys": set(),
            "selected_keys_csv": "",
            "custom_note": "",
            "summary_text": "",
        }

    day_index = target_date.weekday()
    day_name = DAY_NAME_BY_INDEX[day_index]
    formatted_date = target_date.strftime("%A, %b %d, %Y")
    override = WorkoutDateOverride.objects.filter(user=user, date=target_date).first()
    allowed_override_keys = set(SPLIT_OPTION_BY_KEY) | {SKIPPED_KEY}

    if override:
        keys = [k for k in (override.selected_splits or []) if k in allowed_override_keys]
        summary_text = override.summary_text()
        custom_note = override.custom_note
        is_override = True
    else:
        day_card = next((c for c in day_cards if c["index"] == day_index), None)
        keys = list(day_card["selected_keys"]) if day_card else []
        summary_text = day_card["summary_text"] if day_card else ""
        custom_note = day_card["custom_note"] if day_card else ""
        is_override = False

    active_keys = set(keys)
    is_skipped = SKIPPED_KEY in active_keys
    is_rest_only = active_keys == {"rest"}
    return {
        "has_date": True,
        "is_override": is_override,
        "is_rest_only": is_rest_only,
        "is_skipped": is_skipped,
        "day_name": day_name,
        "formatted_date": formatted_date,
        "active_keys": active_keys,
        "selected_keys_csv": ",".join(keys),
        "custom_note": custom_note,
        "summary_text": summary_text,
    }


def _build_logged_workouts_by_date(user):
    """Map ISO dates -> 'category::variation' -> {duration_minutes, sets}."""
    logs = WorkoutLog.objects.filter(user=user).prefetch_related("sets")
    by_date = {}
    for log_entry in logs:
        date_key = log_entry.date.isoformat()
        var_key = f"{log_entry.category_key}::{log_entry.variation_name}"
        by_date.setdefault(date_key, {})[var_key] = {
            "duration_minutes": log_entry.duration_minutes,
            "sets": [
                {
                    "weight": s.weight_display(),
                    "reps": s.reps,
                }
                for s in log_entry.sets.all()
            ],
        }
    return by_date


def _build_variation_sections(active_keys, selected_date_logs):
    """Build ordered variation sections, putting enabled categories first when active."""
    sections = []
    for category in WORKOUT_VARIATIONS:
        cat_key = category["category_key"]
        is_enabled = cat_key in active_keys
        variations = []
        for item in category["variations"]:
            var_key = f"{cat_key}::{item['name']}"
            entry_data = selected_date_logs.get(var_key) or {}
            logged_sets = entry_data.get("sets", [])
            logged_duration = entry_data.get("duration_minutes")
            variations.append(
                {
                    **item,
                    "tracking_mode": item.get("tracking_mode", "weighted"),
                    "optional_weight": bool(item.get("optional_weight", False)),
                    "logged_count": len(logged_sets),
                    "logged_duration": logged_duration,
                }
            )
        sections.append(
            {
                **category,
                "variations": variations,
                "is_enabled": is_enabled,
            }
        )
    if active_keys:
        sections.sort(key=lambda section: not section["is_enabled"])
    return sections


def _build_schedule_payload(user, day_cards, logged_workouts):
    """Build JSON payload for instant client-side date selection and set pre-filling."""
    weekly = {
        str(card["index"]): {
            "day_name": card["name"],
            "keys": card["selected_keys"],
            "custom_note": card["custom_note"],
            "summary_text": card["summary_text"],
        }
        for card in day_cards
    }
    allowed_override_keys = set(SPLIT_OPTION_BY_KEY) | {SKIPPED_KEY}
    overrides = {
        ov.date.isoformat(): {
            "keys": [k for k in (ov.selected_splits or []) if k in allowed_override_keys],
            "custom_note": ov.custom_note,
            "summary_text": ov.summary_text(),
        }
        for ov in WorkoutDateOverride.objects.filter(user=user)
    }
    return {
        "weekly": weekly,
        "overrides": overrides,
        "logged_workouts": logged_workouts,
    }


@login_required
@require_http_methods(["GET", "POST"])
def workout_tracking(request):
    """Render and manage weekly splits, date selection, and per-set exercise logs."""
    preference, _ = WorkoutPlanPreference.objects.get_or_create(user=request.user)

    if request.method == "POST":
        action = request.POST.get("action", "save_day")

        if action == "save_day":
            try:
                day_index = int(request.POST.get("day_of_week", ""))
            except (TypeError, ValueError):
                day_index = -1

            if day_index not in DAY_NAME_BY_INDEX:
                messages.error(request, "Please choose a valid day of the week.")
                return redirect("workouts:workout_tracking")

            selected_keys, custom_note = _parse_selected_splits(request)
            if not selected_keys and not custom_note:
                messages.error(
                    request,
                    f"Please select at least one split or enter a split for {DAY_NAME_BY_INDEX[day_index]}.",
                )
                return redirect("workouts:workout_tracking")

            WorkoutSplit.objects.update_or_create(
                user=request.user,
                day_of_week=day_index,
                defaults={
                    "selected_splits": selected_keys,
                    "custom_note": custom_note,
                },
            )

            configured_count = WorkoutSplit.objects.filter(user=request.user).count()
            if configured_count >= len(DAYS_OF_WEEK):
                preference.setup_completed = True
                preference.save(update_fields=["setup_completed", "updated_at"])
                messages.success(request, "Weekly workout splits saved!")
            else:
                messages.success(
                    request,
                    f"{DAY_NAME_BY_INDEX[day_index]} split saved!",
                )
            return redirect("workouts:workout_tracking")

        if action == "complete_setup":
            if not WorkoutSplit.objects.filter(user=request.user).exists():
                messages.error(
                    request,
                    "Please select and save at least one day's workout split first.",
                )
                return redirect("workouts:workout_tracking")
            preference.setup_completed = True
            preference.save(update_fields=["setup_completed", "updated_at"])
            messages.success(request, "Weekly workout splits saved!")
            return redirect("workouts:workout_tracking")

        if action == "reopen_setup":
            preference.setup_completed = False
            preference.save(update_fields=["setup_completed", "updated_at"])
            return redirect("workouts:workout_tracking")

        if action == "edit_date_workout":
            selected_date = _parse_iso_date(request.POST.get("selected_date", ""))
            if not selected_date:
                messages.error(request, "Please select a valid date first.")
                return redirect("workouts:workout_tracking")

            redirect_url = f"{reverse('workouts:workout_tracking')}?date={selected_date.isoformat()}"
            scope = request.POST.get("scope", "this_day")

            if scope == "skipped":
                skip_reason = request.POST.get("custom_note", "").strip()[:80]
                WorkoutDateOverride.objects.update_or_create(
                    user=request.user,
                    date=selected_date,
                    defaults={
                        "selected_splits": [SKIPPED_KEY],
                        "custom_note": skip_reason,
                    },
                )
                messages.info(
                    request,
                    f"Marked {selected_date.strftime('%b %d, %Y')} as skipped.",
                )
                return redirect(redirect_url)

            selected_keys, custom_note = _parse_selected_splits(request)
            if not selected_keys and not custom_note:
                messages.error(
                    request,
                    "Please select at least one workout split before saving.",
                )
                return redirect(redirect_url)

            if scope == "entire_split":
                day_index = selected_date.weekday()
                WorkoutSplit.objects.update_or_create(
                    user=request.user,
                    day_of_week=day_index,
                    defaults={
                        "selected_splits": selected_keys,
                        "custom_note": custom_note,
                    },
                )
                WorkoutDateOverride.objects.filter(
                    user=request.user,
                    date=selected_date,
                ).delete()
                messages.success(
                    request,
                    f"Updated {DAY_NAME_BY_INDEX[day_index]} split across your entire weekly plan.",
                )
            else:
                WorkoutDateOverride.objects.update_or_create(
                    user=request.user,
                    date=selected_date,
                    defaults={
                        "selected_splits": selected_keys,
                        "custom_note": custom_note,
                    },
                )
                messages.success(
                    request,
                    f"Updated workout split for {selected_date.strftime('%b %d, %Y')} only.",
                )
            return redirect(redirect_url)

        if action == "log_exercise":
            selected_date = _parse_iso_date(request.POST.get("selected_date", ""))
            if not selected_date:
                messages.error(request, "Please select a valid date before logging sets.")
                return redirect("workouts:workout_tracking")

            redirect_url = f"{reverse('workouts:workout_tracking')}?date={selected_date.isoformat()}"
            category_key = request.POST.get("category_key", "").strip()
            variation_name = request.POST.get("variation_name", "").strip()

            if (category_key, variation_name) not in VARIATION_LOOKUP:
                messages.error(request, "Please choose a valid workout variation.")
                return redirect(redirect_url)

            day_cards = _build_day_cards(request.user)
            date_info = _resolve_date_workout(request.user, selected_date, day_cards)
            if category_key not in date_info["active_keys"]:
                messages.error(
                    request,
                    "That variation is disabled for the selected date's workout split.",
                )
                return redirect(redirect_url)

            meta = VARIATION_LOOKUP[(category_key, variation_name)]
            tracking_mode = meta["tracking_mode"]
            optional_weight = meta["optional_weight"]

            if tracking_mode == "cardio":
                minutes, error_msg = _parse_cardio_duration(request)
                if error_msg:
                    messages.error(request, error_msg)
                    return redirect(redirect_url)

                with transaction.atomic():
                    log_entry, _ = WorkoutLog.objects.update_or_create(
                        user=request.user,
                        date=selected_date,
                        category_key=category_key,
                        variation_name=variation_name,
                        defaults={"duration_minutes": minutes},
                    )
                    log_entry.sets.all().delete()

                messages.success(
                    request,
                    f"Saved {variation_name} ({minutes} min)!",
                )
                return redirect(redirect_url)

            parsed_sets, error_msg = _parse_logged_sets(
                request,
                tracking_mode=tracking_mode,
                optional_weight=optional_weight,
            )
            if error_msg:
                messages.error(request, error_msg)
                return redirect(redirect_url)

            with transaction.atomic():
                log_entry, _ = WorkoutLog.objects.update_or_create(
                    user=request.user,
                    date=selected_date,
                    category_key=category_key,
                    variation_name=variation_name,
                    defaults={"duration_minutes": None},
                )
                log_entry.sets.all().delete()
                WorkoutSet.objects.bulk_create(
                    [
                        WorkoutSet(
                            workout_log=log_entry,
                            set_number=idx,
                            weight_kg=weight,
                            reps=reps,
                        )
                        for idx, (weight, reps) in enumerate(parsed_sets, start=1)
                    ]
                )

            set_word = "set" if len(parsed_sets) == 1 else "sets"
            messages.success(
                request,
                f"Saved {variation_name} ({len(parsed_sets)} {set_word})!",
            )
            return redirect(redirect_url)

    day_cards = _build_day_cards(request.user)
    saved_days = [card for card in day_cards if card["is_saved"]]
    selected_date = _parse_iso_date(request.GET.get("date", ""))
    date_info = _resolve_date_workout(request.user, selected_date, day_cards)
    logged_workouts = _build_logged_workouts_by_date(request.user)
    selected_date_iso = selected_date.isoformat() if selected_date else ""
    selected_date_logs = logged_workouts.get(selected_date_iso, {})
    variation_sections = _build_variation_sections(
        date_info["active_keys"],
        selected_date_logs,
    )
    schedule_payload = _build_schedule_payload(
        request.user,
        day_cards,
        logged_workouts,
    )

    context = {
        "show_onboarding": not preference.setup_completed,
        "day_cards": day_cards,
        "saved_days": saved_days,
        "saved_days_count": len(saved_days),
        "split_options": SPLIT_OPTIONS,
        "selected_date_iso": selected_date_iso,
        "date_info": date_info,
        "variation_sections": variation_sections,
        "schedule_payload": schedule_payload,
    }
    return render(request, "workouts/workout_tracking.html", context)


def _collect_workout_history(user, params):
    """Build filtered workout history groups and totals shared by page view and PDF export."""
    filter_category = (params.get("category") or "").strip()
    date_filter = parse_history_date_filter(params, single_date_param="date")

    if filter_category == SKIPPED_KEY:
        logs = []
    else:
        logs_qs = WorkoutLog.objects.filter(user=user).prefetch_related("sets")
        if filter_category and filter_category in SPLIT_OPTION_BY_KEY:
            logs_qs = logs_qs.filter(category_key=filter_category)
        else:
            filter_category = ""
        logs_qs = date_filter["filter_queryset"](logs_qs, "date")
        logs = list(logs_qs)

    day_cards = _build_day_cards(user)
    grouped = OrderedDict()

    total_sets = 0
    total_volume = Decimal("0")
    total_cardio_minutes = 0

    for log_entry in logs:
        iso_date = log_entry.date.isoformat()
        if iso_date not in grouped:
            date_info = _resolve_date_workout(user, log_entry.date, day_cards)
            grouped[iso_date] = {
                "date_iso": iso_date,
                "formatted_date": date_info["formatted_date"],
                "split_summary": date_info["summary_text"],
                "is_override": date_info["is_override"],
                "is_skipped": date_info["is_skipped"],
                "skip_override_id": None,
                "skip_note": "",
                "entries": [],
                "day_volume": Decimal("0"),
                "day_cardio_minutes": 0,
            }

        is_cardio = log_entry.duration_minutes is not None
        meta = log_entry.metadata
        if is_cardio:
            duration_min = log_entry.duration_minutes or 0
            total_cardio_minutes += duration_min
            grouped[iso_date]["day_cardio_minutes"] += duration_min
            sets_list = []
            entry_volume = Decimal("0")
            is_bodyweight_only = False
            total_reps = 0
        else:
            sets_list = [
                {
                    "set_number": s.set_number,
                    "weight": s.weight_display(),
                    "reps": s.reps,
                    "is_bodyweight": s.weight_kg == Decimal("0"),
                }
                for s in log_entry.sets.all()
            ]
            entry_volume = log_entry.total_volume()
            total_sets += len(sets_list)
            total_volume += entry_volume
            grouped[iso_date]["day_volume"] += entry_volume
            is_bodyweight_only = bool(sets_list) and entry_volume == Decimal("0")
            total_reps = sum(s["reps"] for s in sets_list)

        grouped[iso_date]["entries"].append(
            {
                "id": log_entry.pk,
                "variation_name": log_entry.variation_name,
                "emoji": meta["emoji"],
                "category_label": meta["category_label"],
                "category_emoji": meta["category_emoji"],
                "tag": meta["tag"],
                "is_cardio": is_cardio,
                "duration_minutes": log_entry.duration_minutes or 0,
                "is_bodyweight_only": is_bodyweight_only,
                "total_reps": total_reps,
                "sets": sets_list,
                "sets_count": len(sets_list),
                "volume_display": format_decimal_clean(entry_volume),
            }
        )

    if filter_category in ("", SKIPPED_KEY):
        overrides_qs = WorkoutDateOverride.objects.filter(user=user)
        overrides_qs = date_filter["filter_queryset"](overrides_qs, "date")
        for ov in overrides_qs:
            if SKIPPED_KEY not in (ov.selected_splits or []):
                continue
            iso_date = ov.date.isoformat()
            if iso_date not in grouped:
                date_info = _resolve_date_workout(user, ov.date, day_cards)
                grouped[iso_date] = {
                    "date_iso": iso_date,
                    "formatted_date": date_info["formatted_date"],
                    "split_summary": date_info["summary_text"],
                    "is_override": True,
                    "is_skipped": True,
                    "skip_override_id": ov.pk,
                    "skip_note": ov.custom_note,
                    "entries": [],
                    "day_volume": Decimal("0"),
                    "day_cardio_minutes": 0,
                }
            else:
                grouped[iso_date]["is_skipped"] = True
                grouped[iso_date]["skip_override_id"] = ov.pk
                grouped[iso_date]["skip_note"] = ov.custom_note

    history_days = sorted(
        grouped.values(),
        key=lambda day_group: day_group["date_iso"],
        reverse=True,
    )
    for day_group in history_days:
        day_group["day_volume_display"] = format_decimal_clean(day_group["day_volume"])

    logged_workout_days = sum(1 for day_group in history_days if day_group["entries"])

    query_params = {}
    if filter_category:
        query_params["category"] = filter_category
    query_params.update(date_filter["query_params"])

    active_category_label = ""
    if filter_category == SKIPPED_KEY:
        active_category_label = "Skipped Days"
    elif filter_category in SPLIT_OPTION_BY_KEY:
        active_category_label = SPLIT_OPTION_BY_KEY[filter_category]["label"]

    return {
        "filter_category": filter_category,
        "active_category_label": active_category_label,
        "date_filter": date_filter,
        "query_params": query_params,
        "history_days": history_days,
        "total_days": logged_workout_days,
        "total_exercises": len(logs),
        "total_sets": total_sets,
        "total_volume": total_volume,
        "total_volume_display": format_decimal_clean(total_volume),
        "total_cardio_minutes": total_cardio_minutes,
    }


@login_required
@require_http_methods(["GET", "POST"])
def workout_history(request):
    """Display chronological workout logs and skipped days with range filters and PDF export."""
    if request.method == "POST":
        action = request.POST.get("action", "")
        if action == "delete_log":
            try:
                log_id = int(request.POST.get("log_id", ""))
            except (TypeError, ValueError):
                log_id = None
            if log_id:
                deleted, _ = WorkoutLog.objects.filter(
                    pk=log_id,
                    user=request.user,
                ).delete()
                if deleted:
                    messages.info(request, "Workout entry removed from history.")
            return redirect("workouts:workout_history")

        if action == "delete_skip":
            try:
                override_id = int(request.POST.get("override_id", ""))
            except (TypeError, ValueError):
                override_id = None
            if override_id:
                deleted, _ = WorkoutDateOverride.objects.filter(
                    pk=override_id,
                    user=request.user,
                ).delete()
                if deleted:
                    messages.info(request, "Skipped status cleared for that date.")
            return redirect("workouts:workout_history")

    data = _collect_workout_history(request.user, request.GET)
    paginator = Paginator(data["history_days"], 5)
    page_obj = paginator.get_page(request.GET.get("page"))

    filter_categories = [
        {"key": cat["category_key"], "label": cat["category_label"], "emoji": cat["category_emoji"]}
        for cat in WORKOUT_VARIATIONS
    ]
    filter_categories.append(
        {
            "key": SKIPPED_KEY,
            "label": "Skipped Days",
            "emoji": SKIPPED_OPTION["emoji"],
        }
    )

    query_str = urlencode(data["query_params"])
    export_pdf_url = reverse("workouts:export_workout_history_pdf")
    if query_str:
        export_pdf_url = f"{export_pdf_url}?{query_str}"

    context = {
        "history_days": page_obj.object_list,
        "page_obj": page_obj,
        "pagination_query": query_str,
        "total_days": data["total_days"],
        "total_exercises": data["total_exercises"],
        "total_sets": data["total_sets"],
        "total_volume_display": data["total_volume_display"],
        "total_cardio_minutes": data["total_cardio_minutes"],
        "filter_categories": filter_categories,
        "active_category": data["filter_category"],
        "active_category_label": data["active_category_label"],
        "active_date_iso": data["date_filter"]["single_date_iso"],
        "date_filter": data["date_filter"],
        "export_pdf_url": export_pdf_url,
        "clear_url": reverse("workouts:workout_history"),
    }
    return render(request, "workouts/workout_history.html", context)


@login_required
def export_workout_history_pdf(request):
    """Export the currently filtered workout history as a shareable PDF report."""
    data = _collect_workout_history(request.user, request.GET)
    label_parts = []
    if data["active_category_label"]:
        label_parts.append(data["active_category_label"])
    label_parts.append(data["date_filter"]["label"])
    filter_label = " | ".join(label_parts)

    summary_items = [
        ("Workout Days", str(data["total_days"])),
        ("Exercises", str(data["total_exercises"])),
        ("Total Sets", str(data["total_sets"])),
        ("Total Volume", f"{data['total_volume_display']} kg"),
    ]
    if data["total_cardio_minutes"]:
        summary_items.append(("Cardio Time", f"{data['total_cardio_minutes']} min"))

    rows = []
    for day in data["history_days"]:
        split_label = day["split_summary"] or "-"
        if day["is_skipped"]:
            split_label = f"{split_label} (Skipped)" if day["split_summary"] else "Skipped"
        elif day["is_override"]:
            split_label = f"{split_label} (Changed)"

        if not day["entries"]:
            note = f"Note: {day['skip_note']}" if day["skip_note"] else "Workout skipped"
            rows.append([day["formatted_date"], split_label, note, "-", "-"])
            continue

        for entry in day["entries"]:
            if entry["is_cardio"]:
                sets_text = f"{entry['duration_minutes']} min"
                vol_text = "Cardio"
            else:
                parts = []
                for s in entry["sets"]:
                    if s["is_bodyweight"]:
                        parts.append(f"S{s['set_number']}: {s['reps']} reps (BW)")
                    else:
                        parts.append(f"S{s['set_number']}: {s['weight']} kg x {s['reps']}")
                sets_text = ", ".join(parts)
                vol_text = "Bodyweight" if entry["is_bodyweight_only"] else f"{entry['volume_display']} kg"

            rows.append(
                [
                    day["formatted_date"],
                    split_label,
                    f"{entry['variation_name']}\n({entry['category_label']})",
                    sets_text,
                    vol_text,
                ]
            )

    return build_history_pdf_response(
        filename_prefix="gymbook-workout-history",
        title="Workout History Report",
        user=request.user,
        filter_label=filter_label,
        summary_items=summary_items,
        columns=["Date", "Split / Status", "Exercise", "Sets / Duration", "Volume"],
        rows=rows,
        col_widths_mm=[34, 28, 44, 54, 22],
        note="Includes only workout sessions matching the selected category and date filter.",
    )
