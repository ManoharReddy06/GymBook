"""Views aggregating Workout Tracking and Progress Tracking metrics for Analytics charts."""

import calendar
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_GET

from progress.models import (
    MEASUREMENT_SPECS,
    ProgressEntry,
    ProgressPlanPreference,
    compute_bmi,
)
from water.models import (
    DEFAULT_DAILY_WATER_GOAL_ML,
    WaterGoalPreference,
    WaterLog,
    format_water_volume,
)
from nutrition.models import (
    DEFAULT_CALORIES_GOAL,
    DEFAULT_PROTEIN_GOAL_G,
    FoodLog,
    NutritionGoalPreference,
)
from workouts.constants import SKIPPED_KEY, SPLIT_OPTION_BY_KEY, SPLIT_OPTIONS
from workouts.models import WorkoutDateOverride, WorkoutLog, WorkoutSplit, format_decimal_clean

RANGE_OPTIONS = [
    ("30", "Last 30 Days"),
    ("90", "Last 90 Days"),
    ("365", "Last 1 Year"),
    ("all", "All Time"),
]
VALID_RANGES = {key for key, _ in RANGE_OPTIONS}

MOVEMENT_GROUPS = [
    ("push", "Pushing / Pressing", {"chest", "shoulders", "triceps"}),
    ("pull", "Pulling", {"back", "biceps"}),
    ("legs", "Lower Body / Legs", {"legs"}),
    ("core_cardio", "Core & Cardio", {"core", "cardio"}),
]


def _format_signed_delta(diff: Decimal, unit: str) -> dict[str, str]:
    """Return formatted growth/loss badge payload for a numeric delta."""
    clean = format_decimal_clean(abs(diff))
    if diff > Decimal("0"):
        return {"text": f"+{clean} {unit}", "trend": "up"}
    if diff < Decimal("0"):
        return {"text": f"-{clean} {unit}", "trend": "down"}
    return {"text": f"0 {unit}", "trend": "flat"}


def _build_body_analytics(user, plan: ProgressPlanPreference, cutoff_date):
    """Aggregate body weight, BMI, and circumference growth/loss trends."""
    qs = ProgressEntry.objects.filter(user=user).order_by("date", "created_at")
    if cutoff_date:
        qs = qs.filter(date__gte=cutoff_date)
    entries = list(qs)

    effective_height = plan.height_cm
    weight_series = []
    prev_weight: Decimal | None = None

    measurement_points = []
    first_meas: dict[str, tuple[Decimal, str]] = {}
    last_meas: dict[str, tuple[Decimal, str]] = {}

    for entry in entries:
        if entry.height_cm is not None:
            effective_height = entry.height_cm

        if entry.weight_kg is not None:
            bmi_info = compute_bmi(entry.weight_kg, effective_height)
            delta_val = (
                float((entry.weight_kg - prev_weight).quantize(Decimal("0.1")))
                if prev_weight is not None
                else None
            )
            weight_series.append(
                {
                    "date": entry.date.isoformat(),
                    "label": entry.date.strftime("%b %d"),
                    "weight": float(entry.weight_kg),
                    "bmi": float(bmi_info["value"]) if bmi_info else None,
                    "delta": delta_val,
                }
            )
            prev_weight = entry.weight_kg

        row_values = {}
        for spec in MEASUREMENT_SPECS:
            field_name = spec["field"]
            raw_val = getattr(entry, field_name)
            if raw_val is not None:
                row_values[field_name] = float(raw_val)
                if field_name not in first_meas:
                    first_meas[field_name] = (raw_val, entry.measurement_unit)
                last_meas[field_name] = (raw_val, entry.measurement_unit)

        if row_values:
            measurement_points.append(
                {
                    "date": entry.date.isoformat(),
                    "label": entry.date.strftime("%b %d"),
                    "unit": entry.measurement_unit,
                    "values": row_values,
                }
            )

    measurement_deltas = []
    for spec in MEASUREMENT_SPECS:
        field_name = spec["field"]
        if field_name in first_meas and field_name in last_meas:
            start_v, _ = first_meas[field_name]
            end_v, unit = last_meas[field_name]
            diff_v = end_v - start_v
            measurement_deltas.append(
                {
                    "field": field_name,
                    "label": spec["label"],
                    "start": f"{format_decimal_clean(start_v)} {unit}",
                    "latest": f"{format_decimal_clean(end_v)} {unit}",
                    "delta": _format_signed_delta(diff_v, unit),
                }
            )

    weight_change_info = None
    latest_weight_display = "--"
    if len(weight_series) >= 1:
        latest_w = Decimal(str(weight_series[-1]["weight"]))
        latest_weight_display = f"{format_decimal_clean(latest_w)} kg"
        baseline_w = (
            Decimal(str(weight_series[0]["weight"]))
            if len(weight_series) > 1
            else plan.starting_weight_kg
        )
        if baseline_w is not None:
            weight_change_info = _format_signed_delta(latest_w - baseline_w, "kg")
    elif plan.starting_weight_kg is not None:
        latest_weight_display = f"{format_decimal_clean(plan.starting_weight_kg)} kg"

    return {
        "weight_series": weight_series,
        "target_weight": float(plan.target_weight_kg) if plan.target_weight_kg else None,
        "goal_type": plan.goal_type if plan.setup_completed else "bulk",
        "measurement_points": measurement_points,
        "measurement_deltas": measurement_deltas,
        "latest_weight_display": latest_weight_display,
        "weight_change_info": weight_change_info,
    }


def _build_workout_analytics(user, cutoff_date, category_filter: str):
    """Aggregate day-wise, split/category, push/pull, and variation-wise lifting data."""
    logs_qs = (
        WorkoutLog.objects.filter(user=user)
        .prefetch_related("sets")
        .order_by("date", "created_at")
    )
    if cutoff_date:
        logs_qs = logs_qs.filter(date__gte=cutoff_date)
    if category_filter and category_filter in SPLIT_OPTION_BY_KEY:
        logs_qs = logs_qs.filter(category_key=category_filter)
    logs = list(logs_qs)

    skipped_qs = WorkoutDateOverride.objects.filter(user=user)
    if cutoff_date:
        skipped_qs = skipped_qs.filter(date__gte=cutoff_date)
    skipped_days_count = sum(
        1 for override in skipped_qs if SKIPPED_KEY in (override.selected_splits or [])
    )

    day_buckets = defaultdict(
        lambda: {"volume": Decimal("0"), "sets": 0, "reps": 0, "cardio_minutes": 0, "categories": set()}
    )
    category_buckets = defaultdict(
        lambda: {
            "volume": Decimal("0"),
            "sets": 0,
            "reps": 0,
            "cardio_minutes": 0,
            "dates": set(),
            "max_weight": Decimal("0"),
        }
    )
    variation_buckets = defaultdict(list)

    total_volume = Decimal("0")
    total_sets = 0
    total_reps = 0
    total_cardio_minutes = 0
    peak_lift_weight = Decimal("0")
    peak_lift_label = "--"
    workout_dates = set()

    for log in logs:
        sets = list(log.sets.all())
        is_cardio = log.duration_minutes is not None
        if not sets and not is_cardio:
            continue

        workout_dates.add(log.date)
        day_b = day_buckets[log.date]
        cat_b = category_buckets[log.category_key]
        var_key = f"{log.category_key}::{log.variation_name}"

        if is_cardio:
            duration_min = log.duration_minutes or 0
            total_cardio_minutes += duration_min
            day_b["cardio_minutes"] += duration_min
            day_b["categories"].add(log.category_key)
            cat_b["cardio_minutes"] += duration_min
            cat_b["dates"].add(log.date)
            variation_buckets[var_key].append(
                {
                    "date": log.date,
                    "category_key": log.category_key,
                    "variation_name": log.variation_name,
                    "is_cardio": True,
                    "duration_minutes": duration_min,
                    "max_weight": Decimal("0"),
                    "avg_weight": Decimal("0"),
                    "volume": Decimal("0"),
                    "sets": 0,
                    "reps": 0,
                }
            )
            continue

        log_vol = sum((s.weight_kg * s.reps for s in sets), Decimal("0"))
        log_reps = sum(s.reps for s in sets)
        log_max_w = max(s.weight_kg for s in sets)
        log_avg_w = (sum((s.weight_kg for s in sets), Decimal("0")) / Decimal(len(sets))).quantize(
            Decimal("0.1")
        )

        total_volume += log_vol
        total_sets += len(sets)
        total_reps += log_reps

        if log_max_w > Decimal("0") and log_max_w >= peak_lift_weight:
            peak_lift_weight = log_max_w
            best_reps_at_peak = max(s.reps for s in sets if s.weight_kg == log_max_w)
            peak_lift_label = (
                f"{format_decimal_clean(log_max_w)} kg \u00d7 {best_reps_at_peak} ({log.variation_name})"
            )

        day_b["volume"] += log_vol
        day_b["sets"] += len(sets)
        day_b["reps"] += log_reps
        day_b["categories"].add(log.category_key)

        cat_b["volume"] += log_vol
        cat_b["sets"] += len(sets)
        cat_b["reps"] += log_reps
        cat_b["dates"].add(log.date)
        if log_max_w > cat_b["max_weight"]:
            cat_b["max_weight"] = log_max_w

        variation_buckets[var_key].append(
            {
                "date": log.date,
                "category_key": log.category_key,
                "variation_name": log.variation_name,
                "is_cardio": False,
                "duration_minutes": 0,
                "max_weight": log_max_w,
                "avg_weight": log_avg_w,
                "volume": log_vol,
                "sets": len(sets),
                "reps": log_reps,
            }
        )

    day_series = []
    for d in sorted(day_buckets.keys()):
        b = day_buckets[d]
        cat_names = [
            SPLIT_OPTION_BY_KEY[k]["label"]
            for k in sorted(b["categories"])
            if k in SPLIT_OPTION_BY_KEY
        ]
        day_series.append(
            {
                "date": d.isoformat(),
                "label": d.strftime("%b %d"),
                "volume": float(b["volume"]),
                "sets": b["sets"],
                "reps": b["reps"],
                "cardio_minutes": b["cardio_minutes"],
                "split_label": ", ".join(cat_names) or "Workout",
            }
        )

    volume_trend_info = None
    if len(day_series) >= 2:
        first_vol = Decimal(str(day_series[0]["volume"]))
        last_vol = Decimal(str(day_series[-1]["volume"]))
        volume_trend_info = _format_signed_delta(last_vol - first_vol, "kg vs 1st day")

    category_breakdown = []
    for opt in SPLIT_OPTIONS:
        k = opt["key"]
        if k == "rest" or k not in category_buckets:
            continue
        cb = category_buckets[k]
        share_pct = (
            int(((cb["volume"] / total_volume) * Decimal("100")).quantize(Decimal("1")))
            if total_volume > 0
            else 0
        )
        category_breakdown.append(
            {
                "key": k,
                "label": opt["label"],
                "emoji": opt["emoji"],
                "volume": float(cb["volume"]),
                "volume_display": format_decimal_clean(cb["volume"]),
                "sets": cb["sets"],
                "reps": cb["reps"],
                "cardio_minutes": cb["cardio_minutes"],
                "sessions": len(cb["dates"]),
                "max_weight": format_decimal_clean(cb["max_weight"]),
                "share_pct": share_pct,
            }
        )
    category_breakdown.sort(key=lambda item: (item["volume"], item["cardio_minutes"]), reverse=True)

    movement_breakdown = []
    for group_key, group_label, member_keys in MOVEMENT_GROUPS:
        grp_vol = sum((category_buckets[k]["volume"] for k in member_keys if k in category_buckets), Decimal("0"))
        grp_sets = sum((category_buckets[k]["sets"] for k in member_keys if k in category_buckets), 0)
        grp_cardio = sum((category_buckets[k]["cardio_minutes"] for k in member_keys if k in category_buckets), 0)
        if grp_vol > 0 or grp_sets > 0 or grp_cardio > 0:
            pct = (
                int(((grp_vol / total_volume) * Decimal("100")).quantize(Decimal("1")))
                if total_volume > 0
                else 0
            )
            movement_breakdown.append(
                {
                    "key": group_key,
                    "label": group_label,
                    "volume": float(grp_vol),
                    "volume_display": format_decimal_clean(grp_vol),
                    "sets": grp_sets,
                    "cardio_minutes": grp_cardio,
                    "share_pct": pct,
                }
            )

    variation_rows = []
    variation_series_map = {}
    for var_key, points in variation_buckets.items():
        points_sorted = sorted(points, key=lambda p: p["date"])
        cat_key = points_sorted[0]["category_key"]
        var_name = points_sorted[0]["variation_name"]
        cat_meta = SPLIT_OPTION_BY_KEY.get(cat_key, {"label": cat_key.title(), "emoji": "\U0001f4aa"})

        is_cardio_var = any(p["is_cardio"] for p in points_sorted)
        best_w = max(p["max_weight"] for p in points_sorted)
        var_vol = sum((p["volume"] for p in points_sorted), Decimal("0"))
        var_reps = sum(p["reps"] for p in points_sorted)
        var_sets = sum(p["sets"] for p in points_sorted)

        if is_cardio_var:
            first_m = points_sorted[0]["duration_minutes"]
            last_m = points_sorted[-1]["duration_minutes"]
            best_m = max(p["duration_minutes"] for p in points_sorted)
            total_m = sum(p["duration_minutes"] for p in points_sorted)
            diff_m = Decimal(last_m - first_m)
            pct_text = ""
            if first_m > 0 and diff_m != 0:
                pct_val = ((diff_m / Decimal(first_m)) * Decimal("100")).quantize(Decimal("0.1"))
                sign = "+" if pct_val > 0 else ""
                pct_text = f" ({sign}{format_decimal_clean(pct_val)}%)"
            delta_info = _format_signed_delta(diff_m, "min")
            delta_info["full_text"] = f"{delta_info['text']}{pct_text}"

            variation_rows.append(
                {
                    "key": var_key,
                    "category_key": cat_key,
                    "category_label": cat_meta["label"],
                    "category_emoji": cat_meta["emoji"],
                    "variation_name": var_name,
                    "unit": "min",
                    "sessions": len(points_sorted),
                    "sets": var_sets,
                    "reps": var_reps,
                    "first_weight": "0",
                    "latest_weight": "0",
                    "best_weight": "0",
                    "total_volume": "0",
                    "start_latest_display": f"{first_m} \u2192 {last_m} min",
                    "best_display": f"{best_m} min",
                    "total_display": f"{total_m} min",
                    "growth": delta_info,
                }
            )
            variation_series_map[var_key] = [
                {
                    "date": p["date"].isoformat(),
                    "label": p["date"].strftime("%b %d"),
                    "unit": "min",
                    "duration_minutes": p["duration_minutes"],
                    "max_weight": 0,
                    "avg_weight": 0,
                    "volume": 0,
                    "sets": 0,
                    "reps": 0,
                }
                for p in points_sorted
            ]
        elif best_w == Decimal("0"):
            first_r = points_sorted[0]["reps"]
            last_r = points_sorted[-1]["reps"]
            best_r = max(p["reps"] for p in points_sorted)
            diff_r = Decimal(last_r - first_r)
            pct_text = ""
            if first_r > 0 and diff_r != 0:
                pct_val = ((diff_r / Decimal(first_r)) * Decimal("100")).quantize(Decimal("0.1"))
                sign = "+" if pct_val > 0 else ""
                pct_text = f" ({sign}{format_decimal_clean(pct_val)}%)"
            delta_info = _format_signed_delta(diff_r, "reps")
            delta_info["full_text"] = f"{delta_info['text']}{pct_text}"

            variation_rows.append(
                {
                    "key": var_key,
                    "category_key": cat_key,
                    "category_label": cat_meta["label"],
                    "category_emoji": cat_meta["emoji"],
                    "variation_name": var_name,
                    "unit": "reps",
                    "sessions": len(points_sorted),
                    "sets": var_sets,
                    "reps": var_reps,
                    "first_weight": "0",
                    "latest_weight": "0",
                    "best_weight": "0",
                    "total_volume": "0",
                    "start_latest_display": f"{first_r} \u2192 {last_r} reps",
                    "best_display": f"{best_r} reps",
                    "total_display": f"{var_reps} reps",
                    "growth": delta_info,
                }
            )
            variation_series_map[var_key] = [
                {
                    "date": p["date"].isoformat(),
                    "label": p["date"].strftime("%b %d"),
                    "unit": "reps",
                    "duration_minutes": 0,
                    "max_weight": 0,
                    "avg_weight": 0,
                    "volume": 0,
                    "sets": p["sets"],
                    "reps": p["reps"],
                }
                for p in points_sorted
            ]
        else:
            first_w = points_sorted[0]["max_weight"]
            last_w = points_sorted[-1]["max_weight"]
            diff_w = last_w - first_w
            pct_text = ""
            if first_w > 0 and diff_w != 0:
                pct_val = ((diff_w / first_w) * Decimal("100")).quantize(Decimal("0.1"))
                sign = "+" if pct_val > 0 else ""
                pct_text = f" ({sign}{format_decimal_clean(pct_val)}%)"
            delta_info = _format_signed_delta(diff_w, "kg")
            delta_info["full_text"] = f"{delta_info['text']}{pct_text}"

            first_disp = format_decimal_clean(first_w)
            latest_disp = format_decimal_clean(last_w)
            best_disp = format_decimal_clean(best_w)
            vol_disp = format_decimal_clean(var_vol)

            variation_rows.append(
                {
                    "key": var_key,
                    "category_key": cat_key,
                    "category_label": cat_meta["label"],
                    "category_emoji": cat_meta["emoji"],
                    "variation_name": var_name,
                    "unit": "kg",
                    "sessions": len(points_sorted),
                    "sets": var_sets,
                    "reps": var_reps,
                    "first_weight": first_disp,
                    "latest_weight": latest_disp,
                    "best_weight": best_disp,
                    "total_volume": vol_disp,
                    "start_latest_display": f"{first_disp} \u2192 {latest_disp} kg",
                    "best_display": f"{best_disp} kg",
                    "total_display": f"{vol_disp} kg",
                    "growth": delta_info,
                }
            )
            variation_series_map[var_key] = [
                {
                    "date": p["date"].isoformat(),
                    "label": p["date"].strftime("%b %d"),
                    "unit": "kg",
                    "duration_minutes": 0,
                    "max_weight": float(p["max_weight"]),
                    "avg_weight": float(p["avg_weight"]),
                    "volume": float(p["volume"]),
                    "sets": p["sets"],
                    "reps": p["reps"],
                }
                for p in points_sorted
            ]

    variation_rows.sort(
        key=lambda r: (r["sessions"], Decimal(r["total_volume"]), r["reps"]),
        reverse=True,
    )

    return {
        "workout_days": len(workout_dates),
        "skipped_days": skipped_days_count,
        "total_sets": total_sets,
        "total_reps": total_reps,
        "total_cardio_minutes": total_cardio_minutes,
        "total_volume_display": format_decimal_clean(total_volume),
        "peak_lift_label": peak_lift_label,
        "volume_trend_info": volume_trend_info,
        "day_series": day_series,
        "category_breakdown": category_breakdown,
        "movement_breakdown": movement_breakdown,
        "variation_rows": variation_rows,
        "variation_series_map": variation_series_map,
    }


def _build_water_analytics(user, cutoff_date):
    """Aggregate daily water intake totals, averages, and goal-hit metrics."""
    goal_pref = WaterGoalPreference.objects.filter(user=user).first()
    goal_ml = goal_pref.daily_goal_ml if goal_pref else DEFAULT_DAILY_WATER_GOAL_ML
    goal_liters = round(goal_ml / 1000.0, 2)

    qs = WaterLog.objects.filter(user=user).order_by("date", "created_at")
    if cutoff_date:
        qs = qs.filter(date__gte=cutoff_date)

    buckets = defaultdict(lambda: {"ml": 0, "entries": 0})
    total_ml = 0
    for log in qs:
        buckets[log.date]["ml"] += log.amount_ml
        buckets[log.date]["entries"] += 1
        total_ml += log.amount_ml

    day_series = []
    goal_hit_days = 0
    best_day_date = None
    best_day_ml = 0
    for d in sorted(buckets.keys()):
        b = buckets[d]
        ml_val = b["ml"]
        met_goal = ml_val >= goal_ml and goal_ml > 0
        if met_goal:
            goal_hit_days += 1
        if ml_val > best_day_ml:
            best_day_ml = ml_val
            best_day_date = d
        day_series.append(
            {
                "date": d.isoformat(),
                "label": d.strftime("%b %d"),
                "ml": ml_val,
                "liters": round(ml_val / 1000.0, 2),
                "display": format_water_volume(ml_val),
                "entries": b["entries"],
                "met_goal": met_goal,
            }
        )

    days_logged = len(day_series)
    avg_daily_ml = int(round(total_ml / days_logged)) if days_logged else 0
    return {
        "total_ml": total_ml,
        "total_display": format_water_volume(total_ml) if total_ml else "0 ml",
        "avg_daily_ml": avg_daily_ml,
        "avg_daily_display": f"{format_water_volume(avg_daily_ml)}/day" if days_logged else "--",
        "best_day_display": (
            f"{format_water_volume(best_day_ml)} ({best_day_date.strftime('%b %d')})"
            if best_day_date
            else "--"
        ),
        "days_logged": days_logged,
        "goal_ml": goal_ml,
        "goal_liters": goal_liters,
        "goal_display": format_water_volume(goal_ml),
        "goal_hit_days": goal_hit_days,
        "day_series": day_series,
    }


MONTHLY_PIE_CATEGORY_COLORS = {
    "chest": "#2563eb",
    "back": "#7c63e6",
    "legs": "#0ea5e9",
    "shoulders": "#10b981",
    "biceps": "#f43f5e",
    "triceps": "#6366f1",
    "core": "#14b8a6",
    "cardio": "#fb7185",
    "rest": "#94a3b8",
    "skipped": "#f59e0b",
}

MONTHLY_PIE_VARIATION_PALETTE = [
    "#2563eb",
    "#7c63e6",
    "#0ea5e9",
    "#10b981",
    "#6366f1",
    "#14b8a6",
    "#f43f5e",
    "#ec4899",
    "#8b5cf6",
    "#3b82f6",
    "#06b6d4",
    "#84cc16",
    "#f97316",
]


def _parse_month_param(raw_value: str | None, today: date) -> tuple[int, int]:
    """Parse YYYY-MM query param safely, defaulting to today's year and month."""
    if raw_value:
        parts = raw_value.strip().split("-")
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            yr, mo = int(parts[0]), int(parts[1])
            if 2000 <= yr <= 2100 and 1 <= mo <= 12:
                return yr, mo
    return today.year, today.month


PIE_PERIOD_OPTIONS = [
    ("this_month", "Current Month"),
    ("last_30", "Last 30 Days"),
    ("recent_month", "Specific Month"),
    ("last_90", "Recent 3 Months"),
    ("this_year", "Current Year"),
    ("year", "Specific Year"),
    ("custom", "Custom Dates"),
]
VALID_PIE_PERIODS = {key for key, _ in PIE_PERIOD_OPTIONS}


def _parse_iso_date_safe(raw_value: str | None) -> date | None:
    if not raw_value:
        return None
    try:
        return date.fromisoformat(raw_value.strip())
    except ValueError:
        return None


def _resolve_pie_period(request, today: date):
    """Resolve pie chart period criteria into exact start/end dates and display labels."""
    raw_period = request.GET.get("pie_period", "").strip()
    raw_month = (request.GET.get("pie_month") or request.GET.get("month") or "").strip()
    raw_year = request.GET.get("pie_year", "").strip()
    raw_start = request.GET.get("pie_start", "").strip()
    raw_end = request.GET.get("pie_end", "").strip()

    if not raw_period:
        raw_period = "recent_month" if raw_month else "this_month"
    if raw_period not in VALID_PIE_PERIODS:
        raw_period = "this_month"

    pie_year_val = today.year
    if raw_year.isdigit() and 2000 <= int(raw_year) <= 2100:
        pie_year_val = int(raw_year)

    mo_year, mo_month = _parse_month_param(raw_month, today)
    month_value = f"{mo_year:04d}-{mo_month:02d}"

    if raw_period == "last_30":
        end_date = today
        start_date = today - timedelta(days=29)
        period_label = "Last 30 Days"
        center_sub = "Last 30d"
    elif raw_period == "last_90":
        end_date = today
        start_date = today - timedelta(days=89)
        period_label = "Recent 3 Months"
        center_sub = "Last 90d"
    elif raw_period == "this_year":
        start_date = date(today.year, 1, 1)
        end_date = today
        period_label = f"Year {today.year}"
        center_sub = str(today.year)
    elif raw_period == "year":
        start_date = date(pie_year_val, 1, 1)
        last_of_year = date(pie_year_val, 12, 31)
        end_date = min(last_of_year, today) if pie_year_val == today.year else last_of_year
        period_label = f"Year {pie_year_val}"
        center_sub = str(pie_year_val)
    elif raw_period == "recent_month":
        days_in_mo = calendar.monthrange(mo_year, mo_month)[1]
        start_date = date(mo_year, mo_month, 1)
        mo_end = date(mo_year, mo_month, days_in_mo)
        end_date = min(mo_end, today) if (mo_year, mo_month) == (today.year, today.month) else mo_end
        period_label = start_date.strftime("%B %Y")
        center_sub = start_date.strftime("%b %Y")
    elif raw_period == "custom":
        parsed_s = _parse_iso_date_safe(raw_start)
        parsed_e = _parse_iso_date_safe(raw_end)
        if parsed_s and parsed_e:
            start_date, end_date = (parsed_s, parsed_e) if parsed_s <= parsed_e else (parsed_e, parsed_s)
        elif parsed_s:
            start_date, end_date = parsed_s, max(parsed_s, today)
        elif parsed_e:
            start_date, end_date = parsed_e - timedelta(days=29), parsed_e
        else:
            start_date, end_date = today - timedelta(days=29), today
        if (end_date - start_date).days > 3660:
            start_date = end_date - timedelta(days=3660)
        period_label = f"{start_date.strftime('%b %d, %Y')} – {end_date.strftime('%b %d, %Y')}"
        center_sub = "Custom"
    else:
        raw_period = "this_month"
        start_date = date(today.year, today.month, 1)
        end_date = today
        period_label = start_date.strftime("%B %Y")
        center_sub = start_date.strftime("%b %Y")

    return {
        "period_key": raw_period,
        "start_date": start_date,
        "end_date": end_date,
        "period_label": period_label,
        "center_sub": center_sub,
        "month_value": month_value,
        "year_value": str(pie_year_val),
        "start_iso": start_date.isoformat(),
        "end_iso": end_date.isoformat(),
    }


def _build_nutrition_analytics(user, cutoff_date):
    """Aggregate daily calorie and protein totals, averages, and goal-hit metrics."""
    pref = NutritionGoalPreference.objects.filter(user=user).first()
    cal_goal = pref.daily_calories_goal if pref else DEFAULT_CALORIES_GOAL
    prot_goal = pref.daily_protein_goal_g if pref else DEFAULT_PROTEIN_GOAL_G

    qs = FoodLog.objects.filter(user=user).order_by("date", "created_at")
    if cutoff_date:
        qs = qs.filter(date__gte=cutoff_date)

    buckets = defaultdict(lambda: {"kcal": Decimal("0"), "protein": Decimal("0"), "items": 0})
    total_kcal = Decimal("0")
    total_protein = Decimal("0")
    for log in qs:
        buckets[log.date]["kcal"] += log.calories
        buckets[log.date]["protein"] += log.protein_g
        buckets[log.date]["items"] += 1
        total_kcal += log.calories
        total_protein += log.protein_g

    day_series = []
    prot_hit_days = 0
    best_prot_day = None
    best_prot_val = Decimal("0")
    for d in sorted(buckets.keys()):
        b = buckets[d]
        hit_prot = b["protein"] >= Decimal(prot_goal)
        if hit_prot:
            prot_hit_days += 1
        if b["protein"] > best_prot_val:
            best_prot_val = b["protein"]
            best_prot_day = d
        day_series.append(
            {
                "date": d.isoformat(),
                "label": d.strftime("%b %d"),
                "kcal": float(b["kcal"].quantize(Decimal("0.1"))),
                "protein": float(b["protein"].quantize(Decimal("0.1"))),
                "items": b["items"],
                "met_protein": hit_prot,
            }
        )

    days_logged = len(day_series)
    avg_kcal = (total_kcal / Decimal(days_logged)).quantize(Decimal("1")) if days_logged else Decimal("0")
    avg_prot = (total_protein / Decimal(days_logged)).quantize(Decimal("0.1")) if days_logged else Decimal("0")
    return {
        "days_logged": days_logged,
        "cal_goal": cal_goal,
        "prot_goal": prot_goal,
        "avg_kcal_display": f"{format_decimal_clean(avg_kcal)} kcal/day" if days_logged else "--",
        "avg_protein_display": f"{format_decimal_clean(avg_prot)} g/day" if days_logged else "--",
        "avg_kcal_short": f"{format_decimal_clean(avg_kcal)} kcal" if days_logged else "--",
        "best_protein_display": (
            f"{format_decimal_clean(best_prot_val)} g ({best_prot_day.strftime('%b %d')})"
            if best_prot_day
            else "--"
        ),
        "protein_hit_days": prot_hit_days,
        "day_series": day_series,
    }


def _build_monthly_pie_analytics(user, period_info: dict):
    """Build day & variation percentage slices with exact clickable dates for any period."""
    start_date: date = period_info["start_date"]
    end_date: date = period_info["end_date"]

    logs_by_day = defaultdict(list)
    logs_qs = (
        WorkoutLog.objects.filter(user=user, date__gte=start_date, date__lte=end_date)
        .prefetch_related("sets")
        .order_by("date", "created_at")
    )
    for log in logs_qs:
        sets = list(log.sets.all())
        if log.duration_minutes is None and not sets:
            continue
        logs_by_day[log.date].append((log, sets))

    overrides_by_day = {
        ov.date: ov
        for ov in WorkoutDateOverride.objects.filter(
            user=user, date__gte=start_date, date__lte=end_date
        )
    }

    eval_days = (end_date - start_date).days + 1
    period_note = (
        f"{start_date.strftime('%b %d, %Y')} – {end_date.strftime('%b %d, %Y')} "
        f"({eval_days} day{'s' if eval_days != 1 else ''})"
    )

    skipped_days = 0
    rest_days = 0
    workout_days = 0
    total_variations_logged = 0

    skipped_dates = []
    rest_dates = []
    cat_credits = defaultdict(float)
    cat_counts = defaultdict(int)
    cat_dates_map = defaultdict(lambda: defaultdict(list))
    var_credits = defaultdict(float)
    var_counts = defaultdict(int)
    var_meta = {}
    var_dates_map = defaultdict(list)

    for offset in range(eval_days):
        d = start_date + timedelta(days=offset)
        ov = overrides_by_day.get(d)
        ov_keys = ov.selected_splits if ov else None
        day_entries = logs_by_day.get(d, [])
        d_iso = d.isoformat()
        d_label = d.strftime("%a, %b %d, %Y")
        d_url = f"/workouts/?date={d_iso}"

        if ov_keys and SKIPPED_KEY in ov_keys:
            skipped_days += 1
            skipped_dates.append(
                {
                    "date_iso": d_iso,
                    "label": d_label,
                    "detail": ov.custom_note or "Marked as skipped",
                    "url": d_url,
                }
            )
        elif day_entries:
            workout_days += 1
            share = 1.0 / len(day_entries)
            for log, sets in day_entries:
                total_variations_logged += 1
                cat_credits[log.category_key] += share
                cat_counts[log.category_key] += 1
                cat_dates_map[log.category_key][d].append(log.variation_name)

                vkey = f"{log.category_key}::{log.variation_name}"
                var_credits[vkey] += share
                var_counts[vkey] += 1
                cat_label = SPLIT_OPTION_BY_KEY.get(log.category_key, {}).get(
                    "label", log.category_key.title()
                )
                var_meta[vkey] = f"{log.variation_name} ({cat_label})"
                if log.duration_minutes is not None:
                    var_detail = f"{log.duration_minutes} min cardio"
                else:
                    max_w = max((s.weight_kg for s in sets), default=Decimal("0"))
                    if max_w > Decimal("0"):
                        var_detail = f"{len(sets)} set{'s' if len(sets) != 1 else ''} • top {format_decimal_clean(max_w)} kg"
                    else:
                        total_r = sum(s.reps for s in sets)
                        var_detail = f"{len(sets)} set{'s' if len(sets) != 1 else ''} • {total_r} reps (bodyweight)"
                var_dates_map[vkey].append(
                    {
                        "date_iso": d_iso,
                        "label": d_label,
                        "detail": var_detail,
                        "url": d_url,
                    }
                )
        else:
            rest_days += 1
            rest_dates.append(
                {
                    "date_iso": d_iso,
                    "label": d_label,
                    "detail": "Rest / no workout logged",
                    "url": d_url,
                }
            )

    skipped_dates.reverse()
    rest_dates.reverse()
    denom = float(eval_days) if eval_days > 0 else 1.0

    def pct_of(val: float) -> float:
        return round((val / denom) * 100.0, 1)

    category_slices = []
    for cat_key, credit in sorted(cat_credits.items(), key=lambda kv: kv[1], reverse=True):
        meta = SPLIT_OPTION_BY_KEY.get(cat_key, {"label": cat_key.title(), "emoji": ""})
        count = cat_counts[cat_key]
        cat_day_list = [
            {
                "date_iso": dt.isoformat(),
                "label": dt.strftime("%a, %b %d, %Y"),
                "detail": ", ".join(var_names),
                "url": f"/workouts/?date={dt.isoformat()}",
            }
            for dt, var_names in sorted(cat_dates_map[cat_key].items(), reverse=True)
        ]
        category_slices.append(
            {
                "key": cat_key,
                "label": meta["label"],
                "color": MONTHLY_PIE_CATEGORY_COLORS.get(cat_key, "#3b82f6"),
                "days": round(credit, 2),
                "count": count,
                "pct": pct_of(credit),
                "detail": f"{len(cat_day_list)} day{'s' if len(cat_day_list) != 1 else ''} • {count} variation{'s' if count != 1 else ''}",
                "dates": cat_day_list,
            }
        )

    rest_slice = {
        "key": "rest",
        "label": "Rest Days",
        "color": MONTHLY_PIE_CATEGORY_COLORS["rest"],
        "days": float(rest_days),
        "count": rest_days,
        "pct": pct_of(rest_days),
        "detail": f"{rest_days} day{'s' if rest_days != 1 else ''}",
        "dates": rest_dates,
    }
    skipped_slice = {
        "key": "skipped",
        "label": "Skipped Days",
        "color": MONTHLY_PIE_CATEGORY_COLORS["skipped"],
        "days": float(skipped_days),
        "count": skipped_days,
        "pct": pct_of(skipped_days),
        "detail": f"{skipped_days} day{'s' if skipped_days != 1 else ''}",
        "dates": skipped_dates,
    }
    if rest_days > 0:
        category_slices.append(rest_slice)
    if skipped_days > 0:
        category_slices.append(skipped_slice)

    variation_slices = []
    for idx, (vkey, credit) in enumerate(
        sorted(var_credits.items(), key=lambda kv: kv[1], reverse=True)
    ):
        count = var_counts[vkey]
        v_dates = list(reversed(var_dates_map[vkey]))
        variation_slices.append(
            {
                "key": vkey,
                "label": var_meta[vkey],
                "color": MONTHLY_PIE_VARIATION_PALETTE[idx % len(MONTHLY_PIE_VARIATION_PALETTE)],
                "days": round(credit, 2),
                "count": count,
                "pct": pct_of(credit),
                "detail": f"{count} session{'s' if count != 1 else ''} • {credit:.1f}d eq.",
                "dates": v_dates,
            }
        )
    if rest_days > 0:
        variation_slices.append(rest_slice)
    if skipped_days > 0:
        variation_slices.append(skipped_slice)

    return {
        "period_key": period_info["period_key"],
        "period_label": period_info["period_label"],
        "month_value": period_info["month_value"],
        "year_value": period_info["year_value"],
        "start_iso": period_info["start_iso"],
        "end_iso": period_info["end_iso"],
        "month_short": period_info["center_sub"],
        "period_note": period_note,
        "eval_days": eval_days,
        "workout_days": workout_days,
        "rest_days": rest_days,
        "skipped_days": skipped_days,
        "skipped_pct": pct_of(skipped_days),
        "rest_pct": pct_of(rest_days),
        "workout_pct": pct_of(workout_days),
        "total_variations_logged": total_variations_logged,
        "category_slices": category_slices,
        "variation_slices": variation_slices,
    }


def _build_single_consistency_window(
    start_date: date,
    end_date: date,
    label: str,
    short_label: str,
    trained_dates: set[date],
    skipped_map: dict[date, str],
    food_totals_by_day: dict[date, tuple[Decimal, Decimal]],
    cal_goal: int,
    prot_goal: int,
) -> dict:
    """Compute Gym, Calories, and Protein consistency percentages & clickable dates for a window."""
    eval_days = (end_date - start_date).days + 1
    denom = float(eval_days) if eval_days > 0 else 1.0
    cal_goal_dec = Decimal(cal_goal)
    prot_goal_dec = Decimal(prot_goal)

    def pct(count: int) -> float:
        return round((count / denom) * 100.0, 1)

    gym_trained_dates, gym_rest_dates, gym_skipped_dates = [], [], []
    cal_done_dates, cal_under_dates, cal_missed_dates = [], [], []
    prot_done_dates, prot_under_dates, prot_missed_dates = [], [], []

    for offset in range(eval_days):
        d = start_date + timedelta(days=offset)
        d_iso = d.isoformat()
        d_label = d.strftime("%a, %b %d, %Y")
        w_url = f"/workouts/?date={d_iso}"
        f_url = f"/diet/?date={d_iso}"

        # 1. Gym consistency: consistent = non-skipped days (trained + rest days).
        if d in skipped_map:
            gym_skipped_dates.append(
                {
                    "date_iso": d_iso,
                    "label": d_label,
                    "detail": skipped_map[d] or "Marked as skipped",
                    "url": w_url,
                }
            )
        elif d in trained_dates:
            gym_trained_dates.append(
                {
                    "date_iso": d_iso,
                    "label": d_label,
                    "detail": "Workout completed",
                    "url": w_url,
                }
            )
        else:
            gym_rest_dates.append(
                {
                    "date_iso": d_iso,
                    "label": d_label,
                    "detail": "Rest / not skipped",
                    "url": w_url,
                }
            )

        # 2. Calories & Protein consistency
        day_kcal, day_prot = food_totals_by_day.get(d, (None, None))
        if day_kcal is None:
            cal_missed_dates.append(
                {
                    "date_iso": d_iso,
                    "label": d_label,
                    "detail": "No food logged",
                    "url": f_url,
                }
            )
            prot_missed_dates.append(
                {
                    "date_iso": d_iso,
                    "label": d_label,
                    "detail": "No food logged",
                    "url": f_url,
                }
            )
        else:
            kcal_txt = f"{format_decimal_clean(day_kcal)} / {cal_goal} kcal"
            if day_kcal >= cal_goal_dec:
                cal_done_dates.append(
                    {"date_iso": d_iso, "label": d_label, "detail": f"Completed • {kcal_txt}", "url": f_url}
                )
            else:
                cal_under_dates.append(
                    {"date_iso": d_iso, "label": d_label, "detail": f"Below goal • {kcal_txt}", "url": f_url}
                )

            prot_txt = f"{format_decimal_clean(day_prot)} / {prot_goal} g protein"
            if day_prot >= prot_goal_dec:
                prot_done_dates.append(
                    {"date_iso": d_iso, "label": d_label, "detail": f"Completed • {prot_txt}", "url": f_url}
                )
            else:
                prot_under_dates.append(
                    {"date_iso": d_iso, "label": d_label, "detail": f"Below goal • {prot_txt}", "url": f_url}
                )

    for lst in (
        gym_trained_dates,
        gym_rest_dates,
        gym_skipped_dates,
        cal_done_dates,
        cal_under_dates,
        cal_missed_dates,
        prot_done_dates,
        prot_under_dates,
        prot_missed_dates,
    ):
        lst.reverse()

    gym_consistent_days = len(gym_trained_dates) + len(gym_rest_dates)
    gym_pct = pct(gym_consistent_days)
    cal_pct = pct(len(cal_done_dates))
    prot_pct = pct(len(prot_done_dates))
    overall_pct = round((gym_pct + cal_pct + prot_pct) / 3.0, 1)

    def _build_slices(items: list[tuple[str, str, str, list[dict]]]) -> list[dict]:
        return [
            {
                "key": key,
                "label": s_label,
                "color": color,
                "days": len(d_list),
                "count": len(d_list),
                "pct": pct(len(d_list)),
                "detail": f"{len(d_list)} day{'s' if len(d_list) != 1 else ''}",
                "dates": d_list,
            }
            for key, s_label, color, d_list in items
            if d_list
        ]

    return {
        "label": label,
        "short_label": short_label,
        "date_range": f"{start_date.strftime('%b %d, %Y')} – {end_date.strftime('%b %d, %Y')}",
        "eval_days": eval_days,
        "overall_pct": overall_pct,
        "gym": {
            "pct": gym_pct,
            "consistent_days": gym_consistent_days,
            "trained_days": len(gym_trained_dates),
            "rest_days": len(gym_rest_dates),
            "skipped_days": len(gym_skipped_dates),
            "summary": f"{gym_consistent_days} / {eval_days} days not skipped ({len(gym_skipped_dates)} skipped)",
            "subtext": f"{len(gym_trained_dates)} trained • {len(gym_rest_dates)} rest • {len(gym_skipped_dates)} skipped",
            "slices": _build_slices(
                [
                    ("gym_trained", "Workout Logged", "#10b981", gym_trained_dates),
                    ("gym_rest", "Rest (Not Skipped)", "#60a5fa", gym_rest_dates),
                    ("gym_skipped", "Skipped Days", "#f59e0b", gym_skipped_dates),
                ]
            ),
        },
        "calories": {
            "pct": cal_pct,
            "completed_days": len(cal_done_dates),
            "under_days": len(cal_under_dates),
            "missed_days": len(cal_missed_dates),
            "summary": f"{len(cal_done_dates)} / {eval_days} days hit {cal_goal} kcal",
            "subtext": f"{len(cal_done_dates)} hit • {len(cal_under_dates)} below goal • {len(cal_missed_dates)} not logged",
            "slices": _build_slices(
                [
                    ("cal_done", "Calories Completed", "#6d5ce7", cal_done_dates),
                    ("cal_under", "Logged Below Goal", "#c4b5fd", cal_under_dates),
                    ("cal_missed", "Not Logged", "#cbd5e1", cal_missed_dates),
                ]
            ),
        },
        "protein": {
            "pct": prot_pct,
            "completed_days": len(prot_done_dates),
            "under_days": len(prot_under_dates),
            "missed_days": len(prot_missed_dates),
            "summary": f"{len(prot_done_dates)} / {eval_days} days hit {prot_goal} g protein",
            "subtext": f"{len(prot_done_dates)} hit • {len(prot_under_dates)} below goal • {len(prot_missed_dates)} not logged",
            "slices": _build_slices(
                [
                    ("prot_done", "Protein Completed", "#0f8a5f", prot_done_dates),
                    ("prot_under", "Logged Below Goal", "#93c5fd", prot_under_dates),
                    ("prot_missed", "Not Logged", "#cbd5e1", prot_missed_dates),
                ]
            ),
        },
    }


def _build_consistency_analytics(user, today: date, consistency_month_param: str | None = None) -> dict:
    """Build Weekly, Monthly, and Yearly consistency payloads for Gym, Calories, and Protein."""
    pref = NutritionGoalPreference.objects.filter(user=user).first()
    cal_goal = pref.daily_calories_goal if pref else DEFAULT_CALORIES_GOAL
    prot_goal = pref.daily_protein_goal_g if pref else DEFAULT_PROTEIN_GOAL_G

    week_start = today - timedelta(days=6)
    week_end = today

    mo_year, mo_month = _parse_month_param(consistency_month_param, today)
    days_in_mo = calendar.monthrange(mo_year, mo_month)[1]
    month_start = date(mo_year, mo_month, 1)
    mo_calendar_end = date(mo_year, mo_month, days_in_mo)
    month_end = (
        min(mo_calendar_end, today)
        if (mo_year, mo_month) == (today.year, today.month)
        else mo_calendar_end
    )
    month_label = month_start.strftime("%B %Y")
    month_short = month_start.strftime("%b %Y")

    year_start = date(today.year, 1, 1)
    year_end = today

    earliest = min(week_start, month_start, year_start)
    latest = max(week_end, month_end, year_end)

    trained_dates = set()
    for log in WorkoutLog.objects.filter(
        user=user, date__gte=earliest, date__lte=latest
    ).prefetch_related("sets"):
        if log.duration_minutes is not None or log.sets.exists():
            trained_dates.add(log.date)

    skipped_map = {}
    for ov in WorkoutDateOverride.objects.filter(user=user, date__gte=earliest, date__lte=latest):
        if SKIPPED_KEY in (ov.selected_splits or []):
            skipped_map[ov.date] = ov.custom_note or "Marked as skipped"

    food_buckets: dict[date, list[Decimal]] = {}
    for f_log in FoodLog.objects.filter(user=user, date__gte=earliest, date__lte=latest):
        cur = food_buckets.get(f_log.date)
        if cur is None:
            food_buckets[f_log.date] = [f_log.calories, f_log.protein_g]
        else:
            cur[0] += f_log.calories
            cur[1] += f_log.protein_g
    food_totals_by_day = {d: (vals[0], vals[1]) for d, vals in food_buckets.items()}

    return {
        "cal_goal": cal_goal,
        "prot_goal": prot_goal,
        "month_value": f"{mo_year:04d}-{mo_month:02d}",
        "default_period": "monthly",
        "weekly": _build_single_consistency_window(
            week_start,
            week_end,
            "Weekly (Last 7 Days)",
            "Last 7d",
            trained_dates,
            skipped_map,
            food_totals_by_day,
            cal_goal,
            prot_goal,
        ),
        "monthly": _build_single_consistency_window(
            month_start,
            month_end,
            f"Monthly ({month_label})",
            month_short,
            trained_dates,
            skipped_map,
            food_totals_by_day,
            cal_goal,
            prot_goal,
        ),
        "yearly": _build_single_consistency_window(
            year_start,
            year_end,
            f"Yearly ({today.year})",
            str(today.year),
            trained_dates,
            skipped_map,
            food_totals_by_day,
            cal_goal,
            prot_goal,
        ),
    }


@login_required
@require_GET
def analytics_dashboard(request):
    """Render workout volume, variation lift progression, and body measurement graphs."""
    active_range = request.GET.get("range", "all").strip()
    if active_range not in VALID_RANGES:
        active_range = "all"

    active_category = request.GET.get("category", "").strip()
    if active_category not in SPLIT_OPTION_BY_KEY or active_category == "rest":
        active_category = ""

    today = timezone.localdate()
    cutoff_date = None
    if active_range != "all":
        cutoff_date = today - timedelta(days=int(active_range))

    plan, _ = ProgressPlanPreference.objects.get_or_create(user=request.user)
    pie_period_info = _resolve_pie_period(request, today)
    body_data = _build_body_analytics(request.user, plan, cutoff_date)
    workout_data = _build_workout_analytics(request.user, cutoff_date, active_category)
    water_data = _build_water_analytics(request.user, cutoff_date)
    nutrition_data = _build_nutrition_analytics(request.user, cutoff_date)
    monthly_pie = _build_monthly_pie_analytics(request.user, pie_period_info)
    consistency_data = _build_consistency_analytics(
        request.user, today, request.GET.get("consistency_month")
    )

    requested_variation = request.GET.get("variation", "").strip()
    default_variation_key = (
        requested_variation
        if requested_variation in workout_data["variation_series_map"]
        else (workout_data["variation_rows"][0]["key"] if workout_data["variation_rows"] else "")
    )

    chart_payload = {
        "weight_series": body_data["weight_series"],
        "target_weight": body_data["target_weight"],
        "goal_type": body_data["goal_type"],
        "measurement_points": body_data["measurement_points"],
        "day_series": workout_data["day_series"],
        "category_breakdown": workout_data["category_breakdown"],
        "movement_breakdown": workout_data["movement_breakdown"],
        "variation_series_map": workout_data["variation_series_map"],
        "default_variation_key": default_variation_key,
        "water_day_series": water_data["day_series"],
        "water_goal_liters": water_data["goal_liters"],
        "nutrition_day_series": nutrition_data["day_series"],
        "nutrition_cal_goal": nutrition_data["cal_goal"],
        "nutrition_prot_goal": nutrition_data["prot_goal"],
        "monthly_pie": monthly_pie,
        "consistency": consistency_data,
    }

    filter_categories = [
        opt for opt in SPLIT_OPTIONS if opt["key"] != "rest"
    ]

    context = {
        "range_options": RANGE_OPTIONS,
        "pie_period_options": PIE_PERIOD_OPTIONS,
        "active_range": active_range,
        "filter_categories": filter_categories,
        "active_category": active_category,
        "default_variation_key": default_variation_key,
        "body_data": body_data,
        "workout_data": workout_data,
        "water_data": water_data,
        "nutrition_data": nutrition_data,
        "monthly_pie": monthly_pie,
        "consistency_data": consistency_data,
        "chart_payload": chart_payload,
    }
    return render(request, "analytics/analytics.html", context)
