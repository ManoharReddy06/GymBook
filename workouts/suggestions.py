"""Helpers to build same-weekday workout reminder notifications for the Dashboard."""

from decimal import Decimal

from .constants import DAY_NAME_BY_INDEX, SKIPPED_KEY, SPLIT_OPTION_BY_KEY
from .models import WorkoutDateOverride, WorkoutLog, WorkoutSplit, format_decimal_clean


def _format_label_list(labels):
    """Join category labels naturally (e.g. 'Back', 'Back & Biceps', 'Chest, Shoulders & Triceps')."""
    if not labels:
        return ""
    if len(labels) == 1:
        return labels[0]
    if len(labels) == 2:
        return f"{labels[0]} & {labels[1]}"
    return f"{', '.join(labels[:-1])} & {labels[-1]}"


def _get_planned_split_summary(user, target_date):
    """Return planned split info for target_date from override or weekly split."""
    override = WorkoutDateOverride.objects.filter(user=user, date=target_date).first()
    if override:
        keys = list(override.selected_splits or [])
        return {
            "summary_text": override.summary_text(),
            "is_rest_only": set(keys) == {"rest"},
            "is_skipped": SKIPPED_KEY in keys,
        }

    split = WorkoutSplit.objects.filter(user=user, day_of_week=target_date.weekday()).first()
    if split:
        keys = list(split.selected_splits or [])
        return {
            "summary_text": split.summary_text(),
            "is_rest_only": set(keys) == {"rest"},
            "is_skipped": False,
        }

    return {"summary_text": "", "is_rest_only": False, "is_skipped": False}


def _serialize_suggested_variation(log_entry, logged_today_keys):
    """Build a display-ready variation card dict with image, sets, weights, and reps."""
    meta = log_entry.metadata
    is_cardio = log_entry.duration_minutes is not None
    var_key = f"{log_entry.category_key}::{log_entry.variation_name}"
    logged_today = var_key in logged_today_keys

    if is_cardio:
        duration_min = log_entry.duration_minutes or 0
        return {
            "category_key": log_entry.category_key,
            "category_label": meta["category_label"],
            "category_emoji": meta["category_emoji"],
            "variation_name": log_entry.variation_name,
            "emoji": meta["emoji"],
            "tag": meta["tag"],
            "image": meta.get("image", ""),
            "is_cardio": True,
            "is_bodyweight_only": False,
            "summary_badge": f"{duration_min} min",
            "volume_badge": "Cardio Session",
            "sets": [],
            "duration_minutes": duration_min,
            "logged_today": logged_today,
        }

    sets_qs = list(log_entry.sets.all())
    sets_display = [
        {
            "set_number": s.set_number,
            "weight": s.weight_display(),
            "reps": s.reps,
            "is_bodyweight": s.weight_kg == Decimal("0"),
        }
        for s in sets_qs
    ]
    entry_volume = sum((s.weight_kg * s.reps for s in sets_qs), Decimal("0"))
    total_reps = sum(s.reps for s in sets_qs)
    is_bodyweight_only = bool(sets_qs) and entry_volume == Decimal("0")
    set_word = "set" if len(sets_qs) == 1 else "sets"

    if is_bodyweight_only:
        summary_badge = f"{len(sets_qs)} {set_word} • {total_reps} reps"
        volume_badge = "Bodyweight"
    else:
        top_weight = max((s.weight_kg for s in sets_qs), default=Decimal("0"))
        summary_badge = f"{len(sets_qs)} {set_word} • Top {format_decimal_clean(top_weight)} kg"
        volume_badge = f"{format_decimal_clean(entry_volume)} kg volume"

    return {
        "category_key": log_entry.category_key,
        "category_label": meta["category_label"],
        "category_emoji": meta["category_emoji"],
        "variation_name": log_entry.variation_name,
        "emoji": meta["emoji"],
        "tag": meta["tag"],
        "image": meta.get("image", ""),
        "is_cardio": False,
        "is_bodyweight_only": is_bodyweight_only,
        "summary_badge": summary_badge,
        "volume_badge": volume_badge,
        "sets": sets_display,
        "duration_minutes": 0,
        "logged_today": logged_today,
    }


def build_same_day_workout_suggestion(user, today):
    """Build Dashboard suggestion payload from the latest logged session on the same weekday."""
    weekday_index = today.weekday()
    weekday_name = DAY_NAME_BY_INDEX[weekday_index]
    today_iso = today.isoformat()
    today_plan = _get_planned_split_summary(user, today)

    past_logs = (
        WorkoutLog.objects.filter(user=user, date__lt=today)
        .prefetch_related("sets")
        .order_by("-date", "created_at")
    )

    last_same_day_date = None
    same_day_logs = []
    for log_entry in past_logs:
        if log_entry.date.weekday() != weekday_index:
            continue
        has_data = log_entry.duration_minutes is not None or bool(log_entry.sets.all())
        if not has_data:
            continue
        if last_same_day_date is None:
            last_same_day_date = log_entry.date
        if log_entry.date == last_same_day_date:
            same_day_logs.append(log_entry)
        elif log_entry.date < last_same_day_date:
            break

    if not same_day_logs:
        if not today_plan["summary_text"] or today_plan["is_rest_only"] or today_plan["is_skipped"]:
            return None
        return {
            "has_history": False,
            "today_iso": today_iso,
            "weekday_name": weekday_name,
            "today_split_summary": today_plan["summary_text"],
            "headline": f"Today is {weekday_name} — Scheduled Plan: {today_plan['summary_text']}",
            "subtext": (
                f"No previous {weekday_name} workouts logged yet. Log today's session in "
                "Workout Tracking so future reminders can suggest your weights and reps automatically."
            ),
            "variations": [],
        }

    logged_today_keys = {
        f"{log.category_key}::{log.variation_name}"
        for log in WorkoutLog.objects.filter(user=user, date=today).only(
            "category_key",
            "variation_name",
        )
    }

    variations = [
        _serialize_suggested_variation(entry, logged_today_keys)
        for entry in same_day_logs
    ]

    category_labels = []
    for entry in same_day_logs:
        opt = SPLIT_OPTION_BY_KEY.get(entry.category_key)
        label = opt["label"] if opt else entry.category_key.title()
        if label not in category_labels:
            category_labels.append(label)

    past_split_label = _format_label_list(category_labels)
    days_ago = (today - last_same_day_date).days
    formatted_past_date = last_same_day_date.strftime("%b %d, %Y")
    recency_prefix = (
        f"Last {weekday_name}"
        if days_ago == 7
        else f"Previous {weekday_name}"
    )

    total_variations = len(variations)
    var_word = "variation" if total_variations == 1 else "variations"
    total_sets = sum(len(v["sets"]) for v in variations)
    total_cardio_min = sum(v["duration_minutes"] for v in variations if v["is_cardio"])

    stats_parts = [f"{total_variations} {var_word}"]
    if total_sets:
        stats_parts.append(f"{total_sets} {'set' if total_sets == 1 else 'sets'}")
    if total_cardio_min:
        stats_parts.append(f"{total_cardio_min} min cardio")

    if today_plan["is_skipped"]:
        status_note = f"Today ({weekday_name}) is currently marked Skipped — past session shown for reference."
    elif today_plan["is_rest_only"]:
        status_note = f"Today ({weekday_name}) is set as Rest Day — past session shown for reference."
    elif today_plan["summary_text"]:
        status_note = f"Today's plan: {today_plan['summary_text']} • {recency_prefix} ({formatted_past_date}) you completed {' • '.join(stats_parts)}."
    else:
        status_note = f"On {recency_prefix.lower()} ({formatted_past_date}) you completed {' • '.join(stats_parts)}."

    return {
        "has_history": True,
        "today_iso": today_iso,
        "weekday_name": weekday_name,
        "recency_prefix": recency_prefix,
        "past_date_formatted": formatted_past_date,
        "past_split_label": past_split_label,
        "today_split_summary": today_plan["summary_text"],
        "headline": f"On {recency_prefix} ({formatted_past_date}), your workout was {past_split_label}",
        "subtext": status_note,
        "variations": variations,
        "all_logged_today": bool(variations) and all(v["logged_today"] for v in variations),
    }
