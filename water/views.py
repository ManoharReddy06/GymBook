"""Views for daily water consumption tracking with container preset cards."""

from collections import OrderedDict
from datetime import date
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from gymtracker.history_utils import (
    build_history_pdf_response,
    parse_history_date_filter,
)

from .constants import WATER_CONTAINER_BY_KEY, WATER_CONTAINERS
from .models import (
    DEFAULT_DAILY_WATER_GOAL_ML,
    WaterGoalPreference,
    WaterLog,
    format_water_volume,
)


def _parse_iso_date(raw_value: str | None) -> date | None:
    if not raw_value:
        return None
    try:
        return date.fromisoformat(raw_value.strip())
    except ValueError:
        return None


def _water_redirect(selected_date: date | None, page: str = ""):
    params = {}
    if selected_date:
        params["date"] = selected_date.isoformat()
    if page and page.isdigit() and int(page) > 1:
        params["page"] = page
    url = reverse("water:tracker")
    if params:
        url = f"{url}?{urlencode(params)}"
    return redirect(url)


def _collect_water_history(user, params, goal_ml: int, selected_date: date | None = None):
    """Build filtered daily water intake history and totals shared by page view and PDF export."""
    date_filter = parse_history_date_filter(params, single_date_param="history_date")
    logs_qs = WaterLog.objects.filter(user=user).order_by("-date", "-created_at", "-id")
    logs_qs = date_filter["filter_queryset"](logs_qs, "date")
    filtered_logs = list(logs_qs)

    grouped = OrderedDict()
    for log in filtered_logs:
        iso = log.date.isoformat()
        if iso not in grouped:
            grouped[iso] = {
                "date": log.date,
                "date_iso": iso,
                "formatted_date": log.date.strftime("%A, %b %d, %Y"),
                "total_ml": 0,
                "entries": [],
            }
        grouped[iso]["total_ml"] += log.amount_ml
        grouped[iso]["entries"].append(
            {
                "id": log.id,
                "label": log.container_label,
                "volume_display": format_water_volume(log.amount_ml),
                "time_display": timezone.localtime(log.created_at).strftime("%I:%M %p"),
            }
        )

    history_days = []
    goal_met_days = 0
    for day in grouped.values():
        t_ml = day["total_ml"]
        pct = min(100, int(round((t_ml / goal_ml) * 100))) if goal_ml > 0 else 0
        met_goal = t_ml >= goal_ml and goal_ml > 0
        if met_goal:
            goal_met_days += 1
        history_days.append(
            {
                "date_iso": day["date_iso"],
                "formatted_date": day["formatted_date"],
                "total_ml": t_ml,
                "total_display": format_water_volume(t_ml),
                "entry_count": len(day["entries"]),
                "entries": day["entries"],
                "progress_pct": pct,
                "met_goal": met_goal,
                "is_selected": selected_date is not None and day["date"] == selected_date,
            }
        )

    total_ml = sum(day["total_ml"] for day in history_days)
    total_drinks = sum(day["entry_count"] for day in history_days)
    avg_ml = int(round(total_ml / len(history_days))) if history_days else 0

    return {
        "date_filter": date_filter,
        "history_days": history_days,
        "total_ml": total_ml,
        "total_display": format_water_volume(total_ml),
        "avg_daily_display": format_water_volume(avg_ml),
        "total_drinks": total_drinks,
        "goal_met_days": goal_met_days,
    }


@login_required
@require_http_methods(["GET", "POST"])
def water_tracker(request):
    """Render and handle Water Tracker container logging, goal settings, and daily history."""
    goal_pref, _ = WaterGoalPreference.objects.get_or_create(
        user=request.user,
        defaults={"daily_goal_ml": DEFAULT_DAILY_WATER_GOAL_ML},
    )

    if request.method == "POST":
        action = request.POST.get("action", "").strip()
        selected_date = _parse_iso_date(request.POST.get("date")) or timezone.localdate()
        current_page = request.POST.get("page", "").strip()

        if action == "add_water":
            container_key = request.POST.get("container_key", "").strip()
            if container_key == "custom":
                raw_amount = request.POST.get("custom_ml", "").strip()
                try:
                    amount_ml = int(Decimal(raw_amount))
                except (InvalidOperation, ValueError):
                    amount_ml = 0
                if amount_ml < 10 or amount_ml > 5000:
                    messages.error(request, "Please enter a custom water amount between 10 ml and 5000 ml.")
                    return _water_redirect(selected_date, current_page)
                container_label = f"Custom ({format_water_volume(amount_ml)})"
            else:
                preset = WATER_CONTAINER_BY_KEY.get(container_key)
                if not preset:
                    messages.error(request, "Please choose a valid water container.")
                    return _water_redirect(selected_date, current_page)
                amount_ml = preset["amount_ml"]
                container_label = preset["label"]

            WaterLog.objects.create(
                user=request.user,
                date=selected_date,
                amount_ml=amount_ml,
                container_key=container_key,
                container_label=container_label,
            )
            day_total = sum(
                WaterLog.objects.filter(user=request.user, date=selected_date).values_list(
                    "amount_ml", flat=True
                )
            )
            messages.success(
                request,
                f"Added {container_label}! Total for {selected_date.strftime('%b %d')}: {format_water_volume(day_total)}.",
            )
            return _water_redirect(selected_date, current_page)

        if action == "delete_log":
            log_id = request.POST.get("log_id", "").strip()
            if log_id.isdigit():
                deleted, _ = WaterLog.objects.filter(pk=int(log_id), user=request.user).delete()
                if deleted:
                    messages.info(request, "Removed water entry.")
            return _water_redirect(selected_date, current_page)

        if action == "undo_last":
            latest = (
                WaterLog.objects.filter(user=request.user, date=selected_date)
                .order_by("-created_at", "-id")
                .first()
            )
            if latest:
                removed_label = latest.container_label
                latest.delete()
                messages.info(request, f"Undid {removed_label}.")
            return _water_redirect(selected_date, current_page)

        if action == "update_goal":
            raw_goal_l = request.POST.get("daily_goal_l", "").strip()
            try:
                goal_liters = Decimal(raw_goal_l)
            except (InvalidOperation, ValueError):
                goal_liters = Decimal("0")
            goal_ml = int((goal_liters * Decimal("1000")).quantize(Decimal("1")))
            if goal_ml < 500 or goal_ml > 15000:
                messages.error(request, "Please set a daily goal between 0.5 L and 15 L.")
                return _water_redirect(selected_date, current_page)
            goal_pref.daily_goal_ml = goal_ml
            goal_pref.save(update_fields=["daily_goal_ml", "updated_at"])
            messages.success(request, f"Daily water goal updated to {format_water_volume(goal_ml)}.")
            return _water_redirect(selected_date, current_page)

        messages.error(request, "Unsupported water tracker action.")
        return _water_redirect(selected_date, current_page)

    today = timezone.localdate()
    selected_date = _parse_iso_date(request.GET.get("date")) or today

    all_logs = list(WaterLog.objects.filter(user=request.user).order_by("-date", "-created_at", "-id"))
    day_logs_raw = [log for log in all_logs if log.date == selected_date]
    day_total_ml = sum(log.amount_ml for log in day_logs_raw)

    goal_ml = goal_pref.daily_goal_ml
    remaining_ml = max(0, goal_ml - day_total_ml)
    progress_pct = min(100, int(round((day_total_ml / goal_ml) * 100))) if goal_ml > 0 else 0
    goal_reached = day_total_ml >= goal_ml and goal_ml > 0

    day_logs = [
        {
            "id": log.id,
            "container_label": log.container_label,
            "volume_display": format_water_volume(log.amount_ml),
            "time_display": timezone.localtime(log.created_at).strftime("%I:%M %p"),
            "image": WATER_CONTAINER_BY_KEY.get(log.container_key, {}).get("image", ""),
        }
        for log in day_logs_raw
    ]

    # Group daily history newest first (5 days per page) with unified date filter
    history_data = _collect_water_history(request.user, request.GET, goal_ml, selected_date=selected_date)
    history_days = history_data["history_days"]
    date_filter = history_data["date_filter"]
    total_logged_days = len({log.date for log in all_logs})

    page_obj = Paginator(history_days, 5).get_page(request.GET.get("page"))
    pagination_params = {"date": selected_date.isoformat()}
    pagination_params.update(date_filter["query_params"])
    pagination_query = urlencode(pagination_params)

    export_params = dict(date_filter["query_params"])
    export_pdf_url = reverse("water:export_water_history_pdf")
    if export_params:
        export_pdf_url = f"{export_pdf_url}?{urlencode(export_params)}"
    clear_url = f"{reverse('water:tracker')}?date={selected_date.isoformat()}#water-history"

    goal_liters_input = str((Decimal(goal_ml) / Decimal("1000")).normalize())

    context = {
        "containers": WATER_CONTAINERS,
        "selected_date_iso": selected_date.isoformat(),
        "selected_date_display": selected_date.strftime("%A, %b %d, %Y"),
        "is_today": selected_date == today,
        "day_total_ml": day_total_ml,
        "day_total_display": format_water_volume(day_total_ml),
        "goal_ml": goal_ml,
        "goal_display": format_water_volume(goal_ml),
        "goal_liters_input": goal_liters_input,
        "remaining_display": format_water_volume(remaining_ml),
        "progress_pct": progress_pct,
        "goal_reached": goal_reached,
        "day_logs": day_logs,
        "day_logs_count": len(day_logs),
        "total_logged_days": total_logged_days,
        "history_days": page_obj.object_list,
        "page_obj": page_obj,
        "pagination_query": pagination_query,
        "date_filter": date_filter,
        "export_pdf_url": export_pdf_url,
        "clear_url": clear_url,
    }
    return render(request, "water/water_tracker.html", context)


@login_required
def export_water_history_pdf(request):
    """Export the currently filtered water intake history as a shareable PDF report."""
    goal_pref, _ = WaterGoalPreference.objects.get_or_create(
        user=request.user,
        defaults={"daily_goal_ml": DEFAULT_DAILY_WATER_GOAL_ML},
    )
    goal_ml = goal_pref.daily_goal_ml
    data = _collect_water_history(request.user, request.GET, goal_ml)

    summary_items = [
        ("Tracked Days", str(len(data["history_days"]))),
        ("Total Intake", data["total_display"]),
        ("Avg / Day", data["avg_daily_display"]),
        ("Goal Hit Days", f"{data['goal_met_days']} / {len(data['history_days'])}"),
    ]

    rows = []
    for day in data["history_days"]:
        entries_text = ", ".join(
            f"{e['time_display']}: {e['volume_display']}" for e in day["entries"]
        )
        rows.append(
            [
                day["formatted_date"],
                day["total_display"],
                f"{day['progress_pct']}%{' (Goal)' if day['met_goal'] else ''}",
                str(day["entry_count"]),
                entries_text or "-",
            ]
        )

    return build_history_pdf_response(
        filename_prefix="gymbook-water-history",
        title="Water Intake History Report",
        user=request.user,
        filter_label=data["date_filter"]["label"],
        summary_items=summary_items,
        columns=["Date", "Total Intake", "Goal %", "Drinks", "Drink Logs (Time & Volume)"],
        rows=rows,
        col_widths_mm=[38, 25, 22, 16, 81],
        note=f"Daily hydration goal: {format_water_volume(goal_ml)}. Export includes only entries matching the selected filter.",
    )
