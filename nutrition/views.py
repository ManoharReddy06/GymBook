"""Views for Diet, Calories & Protein Tracking with editable food library and OCR/PDF import."""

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
from workouts.models import format_decimal_clean

from .constants import (
    COUNTABLE_UNITS,
    FOOD_CATEGORIES,
    FOOD_CATEGORY_BY_KEY,
    INDIAN_GYM_FOODS,
    INDIAN_GYM_FOOD_BY_KEY,
    MEAL_SLOTS,
    MEAL_SLOT_BY_KEY,
    UNIT_DISPLAY,
)
from .importer import (
    ImportExtractionError,
    build_existing_food_match_index,
    extract_text_from_upload,
    find_duplicate_food_name,
    normalize_food_name,
    parse_diet_text,
)
from .models import (
    DEFAULT_CALORIES_GOAL,
    DEFAULT_CARBS_GOAL_G,
    DEFAULT_FAT_GOAL_G,
    DEFAULT_PROTEIN_GOAL_G,
    CustomFoodItem,
    FoodLog,
    NutritionGoalPreference,
)

IMPORT_SUMMARY_SESSION_KEY = "diet_import_summary"


def _parse_iso_date(raw_value: str | None) -> date | None:
    if not raw_value:
        return None
    try:
        return date.fromisoformat(raw_value.strip())
    except ValueError:
        return None


def _parse_decimal(raw_value: str | None, min_val: Decimal, max_val: Decimal) -> Decimal | None:
    if raw_value is None or not str(raw_value).strip():
        return None
    try:
        val = Decimal(str(raw_value).strip())
    except InvalidOperation:
        return None
    if val < min_val or val > max_val:
        return None
    return val


def _parse_optional_decimal(
    raw_value: str | None, min_val: Decimal, max_val: Decimal
) -> tuple[Decimal | None, bool]:
    """Return `(value, is_valid)`. Blank text returns `(None, True)`."""
    if raw_value is None or not str(raw_value).strip():
        return None, True
    val = _parse_decimal(raw_value, min_val, max_val)
    return val, val is not None


def _diet_redirect(selected_date: date | None, page: str = ""):
    params = {}
    if selected_date:
        params["date"] = selected_date.isoformat()
    if page and page.isdigit() and int(page) > 1:
        params["page"] = page
    url = reverse("nutrition:tracker")
    if params:
        url = f"{url}?{urlencode(params)}"
    return redirect(url)


def _clean_macro_display(val) -> str:
    if val is None:
        return ""
    return format_decimal_clean(Decimal(str(val)))


def _build_user_catalog(user) -> tuple[list[dict], int]:
    """Return `(visible_catalog_foods, hidden_defaults_count)` merging user overrides and customs."""
    user_rows = list(CustomFoodItem.objects.filter(user=user))
    custom_only = []
    overrides_by_key = {}
    hidden_defaults_count = 0

    for row in user_rows:
        if row.base_key:
            if row.is_hidden:
                hidden_defaults_count += 1
            overrides_by_key[row.base_key] = row
        elif not row.is_hidden:
            custom_only.append(row.as_card_dict())

    merged_raw = list(custom_only)
    for preset in INDIAN_GYM_FOODS:
        override = overrides_by_key.get(preset["key"])
        if override:
            if override.is_hidden:
                continue
            merged_raw.append(override.as_card_dict())
        else:
            merged_raw.append(
                {
                    **preset,
                    "custom_id": None,
                    "base_key": preset["key"],
                    "is_override": False,
                    "is_custom": False,
                    "needs_nutrition": False,
                }
            )

    catalog_foods = []
    for raw in merged_raw:
        unit = raw["unit"]
        short_u, full_u = UNIT_DISPLAY.get(unit, (unit, unit))
        base_str = format_decimal_clean(Decimal(str(raw["base_qty"])))
        kcal_clean = _clean_macro_display(raw.get("kcal"))
        protein_clean = _clean_macro_display(raw.get("protein"))
        carbs_clean = _clean_macro_display(raw.get("carbs"))
        fat_clean = _clean_macro_display(raw.get("fat"))
        needs_nutrition = bool(
            raw.get("needs_nutrition")
            or raw.get("kcal") is None
            or raw.get("protein") is None
        )
        cat_label = FOOD_CATEGORY_BY_KEY.get(raw["category"], {}).get("label", "")
        catalog_foods.append(
            {
                **raw,
                "category_label": cat_label,
                "unit_short": short_u,
                "unit_full": full_u,
                "is_countable": unit in COUNTABLE_UNITS,
                "base_label": f"per {base_str} {short_u}",
                "kcal_clean": kcal_clean,
                "protein_clean": protein_clean,
                "carbs_clean": carbs_clean,
                "fat_clean": fat_clean,
                "needs_nutrition": needs_nutrition,
                "search_text": f"{raw['name']} {raw.get('note', '')} {cat_label}".lower(),
            }
        )
    return catalog_foods, hidden_defaults_count


def _resolve_food_meta(user, food_key: str) -> dict | None:
    if food_key.startswith("custom_"):
        raw_id = food_key.removeprefix("custom_")
        if raw_id.isdigit():
            custom = CustomFoodItem.objects.filter(
                pk=int(raw_id), user=user, base_key="", is_hidden=False
            ).first()
            if custom:
                return custom.as_card_dict()
        return None

    override = CustomFoodItem.objects.filter(user=user, base_key=food_key).first()
    if override:
        if override.is_hidden:
            return None
        return override.as_card_dict()

    preset = INDIAN_GYM_FOOD_BY_KEY.get(food_key)
    if preset:
        return {
            **preset,
            "is_custom": False,
            "is_override": False,
            "needs_nutrition": False,
        }
    return None


def _collect_diet_history(user, params, cal_goal: int, prot_goal: int, selected_date: date | None = None):
    """Build filtered daily diet history and totals shared by page view and PDF export."""
    date_filter = parse_history_date_filter(params, single_date_param="history_date")
    logs_qs = FoodLog.objects.filter(user=user).order_by("-date", "created_at", "id")
    logs_qs = date_filter["filter_queryset"](logs_qs, "date")
    filtered_logs = list(logs_qs)

    grouped_hist = OrderedDict()
    for log in filtered_logs:
        iso = log.date.isoformat()
        if iso not in grouped_hist:
            grouped_hist[iso] = {
                "date": log.date,
                "date_iso": iso,
                "formatted_date": log.date.strftime("%A, %b %d, %Y"),
                "kcal": Decimal("0"),
                "protein": Decimal("0"),
                "carbs": Decimal("0"),
                "fat": Decimal("0"),
                "items_count": 0,
                "slots_seen": set(),
                "item_labels": [],
            }
        g = grouped_hist[iso]
        g["kcal"] += log.calories
        g["protein"] += log.protein_g
        g["carbs"] += log.carbs_g
        g["fat"] += log.fat_g
        g["items_count"] += 1
        g["slots_seen"].add(log.meal_slot)
        g["item_labels"].append(
            f"{log.food_name} ({log.quantity_display})"
        )

    history_days = []
    cal_total = Decimal("0")
    prot_total = Decimal("0")
    prot_hit_days = 0
    cal_hit_days = 0
    for g in grouped_hist.values():
        cal_total += g["kcal"]
        prot_total += g["protein"]
        met_prot = g["protein"] >= Decimal(prot_goal)
        met_cal = g["kcal"] >= Decimal(cal_goal)
        if met_prot:
            prot_hit_days += 1
        if met_cal:
            cal_hit_days += 1
        history_days.append(
            {
                "date_iso": g["date_iso"],
                "formatted_date": g["formatted_date"],
                "kcal_display": format_decimal_clean(g["kcal"]),
                "protein_display": format_decimal_clean(g["protein"]),
                "carbs_display": format_decimal_clean(g["carbs"]),
                "fat_display": format_decimal_clean(g["fat"]),
                "items_count": g["items_count"],
                "meals_count": len(g["slots_seen"]),
                "met_protein": met_prot,
                "met_calories": met_cal,
                "is_selected": selected_date is not None and g["date"] == selected_date,
                "items_summary": ", ".join(g["item_labels"]),
            }
        )

    days_count = len(history_days)
    avg_kcal = (cal_total / Decimal(days_count)).quantize(Decimal("1")) if days_count else Decimal("0")
    avg_prot = (prot_total / Decimal(days_count)).quantize(Decimal("0.1")) if days_count else Decimal("0")

    return {
        "date_filter": date_filter,
        "history_days": history_days,
        "days_count": days_count,
        "avg_kcal_display": format_decimal_clean(avg_kcal),
        "avg_protein_display": format_decimal_clean(avg_prot),
        "prot_hit_days": prot_hit_days,
        "cal_hit_days": cal_hit_days,
    }


@login_required
@require_http_methods(["GET", "POST"])
def diet_tracker(request):
    """Render and handle food logging, library editing/deletion, OCR/PDF import, and goals."""
    goal_pref, _ = NutritionGoalPreference.objects.get_or_create(
        user=request.user,
        defaults={
            "daily_calories_goal": DEFAULT_CALORIES_GOAL,
            "daily_protein_goal_g": DEFAULT_PROTEIN_GOAL_G,
            "daily_carbs_goal_g": DEFAULT_CARBS_GOAL_G,
            "daily_fat_goal_g": DEFAULT_FAT_GOAL_G,
        },
    )

    if request.method == "POST":
        action = request.POST.get("action", "").strip()
        selected_date = _parse_iso_date(request.POST.get("date")) or timezone.localdate()
        current_page = request.POST.get("page", "").strip()

        if action == "add_food":
            food_key = request.POST.get("food_key", "").strip()
            meal_slot = request.POST.get("meal_slot", "breakfast").strip()
            if meal_slot not in MEAL_SLOT_BY_KEY:
                meal_slot = "breakfast"

            food = _resolve_food_meta(request.user, food_key)
            if not food:
                messages.error(request, "Please select a valid food item.")
                return _diet_redirect(selected_date, current_page)

            if food.get("kcal") is None:
                messages.info(
                    request,
                    f"Add calories & protein for '{food['name']}' using the Edit button before logging it.",
                )
                return _diet_redirect(selected_date, current_page)

            qty = _parse_decimal(
                request.POST.get("quantity"), Decimal("0.01"), Decimal("5000")
            )
            if qty is None:
                messages.error(request, "Please enter a valid quantity.")
                return _diet_redirect(selected_date, current_page)

            base_qty = Decimal(str(food["base_qty"]))
            factor = qty / (base_qty if base_qty > 0 else Decimal("1"))
            calories = (Decimal(str(food["kcal"])) * factor).quantize(Decimal("0.1"))
            protein_g = (Decimal(str(food.get("protein") or 0)) * factor).quantize(Decimal("0.1"))
            carbs_g = (Decimal(str(food.get("carbs") or 0)) * factor).quantize(Decimal("0.1"))
            fat_g = (Decimal(str(food.get("fat") or 0)) * factor).quantize(Decimal("0.1"))

            FoodLog.objects.create(
                user=request.user,
                date=selected_date,
                meal_slot=meal_slot,
                food_key=food["key"],
                food_name=food["name"],
                category=food["category"],
                quantity=qty,
                unit=food["unit"],
                calories=calories,
                protein_g=protein_g,
                carbs_g=carbs_g,
                fat_g=fat_g,
            )
            slot_label = MEAL_SLOT_BY_KEY[meal_slot]["label"]
            messages.success(
                request,
                f"Added {food['name']} to {slot_label} "
                f"({format_decimal_clean(calories)} kcal, {format_decimal_clean(protein_g)} g protein)!",
            )
            return _diet_redirect(selected_date, current_page)

        if action == "delete_log":
            log_id = request.POST.get("log_id", "").strip()
            if log_id.isdigit():
                deleted, _ = FoodLog.objects.filter(pk=int(log_id), user=request.user).delete()
                if deleted:
                    messages.info(request, "Removed food item from log.")
            return _diet_redirect(selected_date, current_page)

        if action == "update_goals":
            cal_goal = _parse_decimal(
                request.POST.get("daily_calories_goal"), Decimal("800"), Decimal("10000")
            )
            prot_goal = _parse_decimal(
                request.POST.get("daily_protein_goal_g"), Decimal("20"), Decimal("500")
            )
            if cal_goal is None or prot_goal is None:
                messages.error(
                    request,
                    "Please enter valid goals (Calories: 800–10,000 kcal, Protein: 20–500 g).",
                )
                return _diet_redirect(selected_date, current_page)

            goal_pref.daily_calories_goal = int(cal_goal)
            goal_pref.daily_protein_goal_g = int(prot_goal)
            goal_pref.save(update_fields=["daily_calories_goal", "daily_protein_goal_g", "updated_at"])
            messages.success(
                request,
                f"Updated daily goals: {goal_pref.daily_calories_goal} kcal / {goal_pref.daily_protein_goal_g} g protein.",
            )
            return _diet_redirect(selected_date, current_page)

        if action == "add_custom_food":
            name = request.POST.get("custom_name", "").strip()[:80]
            category = request.POST.get("custom_category", "grains_breakfast").strip()
            unit = request.POST.get("custom_unit", "g").strip()
            if category not in FOOD_CATEGORY_BY_KEY:
                category = "grains_breakfast"
            if unit not in UNIT_DISPLAY:
                unit = "g"
            is_veg = request.POST.get("custom_is_veg") == "1"
            base_qty = _parse_decimal(
                request.POST.get("custom_base_qty"), Decimal("0.01"), Decimal("5000")
            )
            kcal, kcal_ok = _parse_optional_decimal(
                request.POST.get("custom_kcal"), Decimal("0"), Decimal("5000")
            )
            protein, prot_ok = _parse_optional_decimal(
                request.POST.get("custom_protein"), Decimal("0"), Decimal("500")
            )
            carbs, carbs_ok = _parse_optional_decimal(
                request.POST.get("custom_carbs"), Decimal("0"), Decimal("500")
            )
            fat, fat_ok = _parse_optional_decimal(
                request.POST.get("custom_fat"), Decimal("0"), Decimal("500")
            )
            if not name or base_qty is None or not (kcal_ok and prot_ok and carbs_ok and fat_ok):
                messages.error(request, "Please fill name, serving size, and valid nutrition values.")
                return _diet_redirect(selected_date, current_page)

            CustomFoodItem.objects.create(
                user=request.user,
                name=name,
                category=category,
                unit=unit,
                base_qty=base_qty,
                kcal_per_base=kcal,
                protein_per_base=protein,
                carbs_per_base=carbs,
                fat_per_base=fat,
                is_veg=is_veg,
            )
            messages.success(request, f"Saved custom food '{name}' to your food library!")
            return _diet_redirect(selected_date, current_page)

        if action == "edit_food":
            food_key = request.POST.get("food_key", "").strip()
            name = request.POST.get("edit_name", "").strip()[:80]
            category = request.POST.get("edit_category", "grains_breakfast").strip()
            unit = request.POST.get("edit_unit", "g").strip()
            note = request.POST.get("edit_note", "").strip()[:120]
            if category not in FOOD_CATEGORY_BY_KEY:
                category = "grains_breakfast"
            if unit not in UNIT_DISPLAY:
                unit = "g"
            is_veg = request.POST.get("edit_is_veg") == "1"
            base_qty = _parse_decimal(
                request.POST.get("edit_base_qty"), Decimal("0.01"), Decimal("5000")
            )
            kcal, kcal_ok = _parse_optional_decimal(
                request.POST.get("edit_kcal"), Decimal("0"), Decimal("5000")
            )
            protein, prot_ok = _parse_optional_decimal(
                request.POST.get("edit_protein"), Decimal("0"), Decimal("500")
            )
            carbs, carbs_ok = _parse_optional_decimal(
                request.POST.get("edit_carbs"), Decimal("0"), Decimal("500")
            )
            fat, fat_ok = _parse_optional_decimal(
                request.POST.get("edit_fat"), Decimal("0"), Decimal("500")
            )
            if not name or base_qty is None or not (kcal_ok and prot_ok and carbs_ok and fat_ok):
                messages.error(request, "Please enter a valid food name, serving size, and nutrition numbers.")
                return _diet_redirect(selected_date, current_page)

            if food_key.startswith("custom_"):
                raw_id = food_key.removeprefix("custom_")
                item = (
                    CustomFoodItem.objects.filter(
                        pk=int(raw_id), user=request.user, base_key=""
                    ).first()
                    if raw_id.isdigit()
                    else None
                )
                if not item:
                    messages.error(request, "Could not find that food item to edit.")
                    return _diet_redirect(selected_date, current_page)
                item.name = name
                item.category = category
                item.unit = unit
                item.base_qty = base_qty
                item.kcal_per_base = kcal
                item.protein_per_base = protein
                item.carbs_per_base = carbs
                item.fat_per_base = fat
                item.is_veg = is_veg
                item.note = note
                item.is_hidden = False
                item.save()
                messages.success(request, f"Updated '{item.name}' in your food library.")
                return _diet_redirect(selected_date, current_page)

            if food_key in INDIAN_GYM_FOOD_BY_KEY:
                preset = INDIAN_GYM_FOOD_BY_KEY[food_key]
                CustomFoodItem.objects.update_or_create(
                    user=request.user,
                    base_key=food_key,
                    defaults={
                        "is_hidden": False,
                        "name": name,
                        "category": category,
                        "emoji": preset.get("emoji", "\U0001f37d\ufe0f"),
                        "unit": unit,
                        "base_qty": base_qty,
                        "kcal_per_base": kcal,
                        "protein_per_base": protein,
                        "carbs_per_base": carbs,
                        "fat_per_base": fat,
                        "is_veg": is_veg,
                        "note": note,
                    },
                )
                messages.success(request, f"Updated '{name}' in your food library.")
                return _diet_redirect(selected_date, current_page)

            messages.error(request, "Could not find that food item to edit.")
            return _diet_redirect(selected_date, current_page)

        if action in {"delete_food", "delete_custom_food"}:
            food_key = request.POST.get("food_key", "").strip()
            custom_id = request.POST.get("custom_id", "").strip()
            if not food_key and custom_id.isdigit():
                food_key = f"custom_{custom_id}"

            if food_key.startswith("custom_"):
                raw_id = food_key.removeprefix("custom_")
                if raw_id.isdigit():
                    item = CustomFoodItem.objects.filter(
                        pk=int(raw_id), user=request.user, base_key=""
                    ).first()
                    if item:
                        label = item.name
                        item.delete()
                        messages.info(request, f"Deleted '{label}' from your food library.")
                return _diet_redirect(selected_date, current_page)

            if food_key in INDIAN_GYM_FOOD_BY_KEY:
                preset = INDIAN_GYM_FOOD_BY_KEY[food_key]
                existing = CustomFoodItem.objects.filter(user=request.user, base_key=food_key).first()
                if existing:
                    label = existing.name
                    existing.is_hidden = True
                    existing.save(update_fields=["is_hidden"])
                else:
                    label = preset["name"]
                    CustomFoodItem.objects.create(
                        user=request.user,
                        base_key=food_key,
                        is_hidden=True,
                        name=preset["name"],
                        category=preset["category"],
                        emoji=preset.get("emoji", "\U0001f37d\ufe0f"),
                        unit=preset["unit"],
                        base_qty=Decimal(str(preset["base_qty"])),
                        kcal_per_base=Decimal(str(preset["kcal"])),
                        protein_per_base=Decimal(str(preset["protein"])),
                        carbs_per_base=Decimal(str(preset["carbs"])),
                        fat_per_base=Decimal(str(preset["fat"])),
                        is_veg=preset["is_veg"],
                        note=preset.get("note", ""),
                    )
                messages.info(request, f"Deleted '{label}' from your food library.")
                return _diet_redirect(selected_date, current_page)

            messages.error(request, "Could not find that food item to delete.")
            return _diet_redirect(selected_date, current_page)

        if action == "restore_hidden_defaults":
            restored, _ = CustomFoodItem.objects.filter(
                user=request.user, is_hidden=True
            ).exclude(base_key="").delete()
            if restored:
                messages.success(request, f"Restored {restored} default food item{'s' if restored != 1 else ''}.")
            return _diet_redirect(selected_date, current_page)

        if action == "import_foods_file":
            uploaded = request.FILES.get("diet_file")
            try:
                raw_text = extract_text_from_upload(uploaded)
            except ImportExtractionError as exc:
                messages.error(request, str(exc))
                return _diet_redirect(selected_date, current_page)

            candidates = parse_diet_text(raw_text)
            if not candidates:
                messages.warning(
                    request,
                    "Text was read, but no food items could be detected. Try a clearer image or PDF with one food per line.",
                )
                return _diet_redirect(selected_date, current_page)

            existing_foods, _ = _build_user_catalog(request.user)
            match_index = build_existing_food_match_index(existing_foods)

            added_items = []
            skipped_items = []
            for cand in candidates:
                dup_name = find_duplicate_food_name(cand["name"], match_index)
                if dup_name:
                    skipped_items.append({"name": cand["name"], "matched": dup_name})
                    continue

                created = CustomFoodItem.objects.create(
                    user=request.user,
                    base_key="",
                    is_hidden=False,
                    name=cand["name"],
                    category=cand["category"],
                    emoji=cand["emoji"],
                    unit=cand["unit"],
                    base_qty=cand["base_qty"],
                    kcal_per_base=cand["kcal"],
                    protein_per_base=cand["protein"],
                    carbs_per_base=cand["carbs"],
                    fat_per_base=cand["fat"],
                    is_veg=cand["is_veg"],
                    note="Imported from diet file" if not (cand["kcal"] is None and cand["protein"] is None) else "Imported • add nutrition details",
                )
                norm = normalize_food_name(created.name)
                match_index[norm] = created.name
                added_items.append(
                    {
                        "key": created.effective_key,
                        "name": created.name,
                        "needs_nutrition": created.needs_nutrition,
                    }
                )

            request.session[IMPORT_SUMMARY_SESSION_KEY] = {
                "filename": getattr(uploaded, "name", "uploaded file"),
                "added": added_items,
                "skipped": skipped_items,
                "added_count": len(added_items),
                "skipped_count": len(skipped_items),
                "needs_data_count": sum(1 for item in added_items if item["needs_nutrition"]),
            }
            if added_items:
                messages.success(
                    request,
                    f"Imported {len(added_items)} new food item{'s' if len(added_items) != 1 else ''}"
                    f"{f', skipped {len(skipped_items)} existing' if skipped_items else ''}.",
                )
            else:
                messages.info(
                    request,
                    f"All {len(skipped_items)} detected item{'s' if len(skipped_items) != 1 else ''} already exist in your food library.",
                )
            return _diet_redirect(selected_date, current_page)

        messages.error(request, "Unsupported diet tracker action.")
        return _diet_redirect(selected_date, current_page)

    today = timezone.localdate()
    selected_date = _parse_iso_date(request.GET.get("date")) or today
    import_summary = request.session.pop(IMPORT_SUMMARY_SESSION_KEY, None)

    catalog_foods, hidden_defaults_count = _build_user_catalog(request.user)
    needs_nutrition_count = sum(1 for item in catalog_foods if item["needs_nutrition"])

    all_logs = list(FoodLog.objects.filter(user=request.user).order_by("-date", "created_at", "id"))
    day_logs = [log for log in all_logs if log.date == selected_date]

    total_kcal = sum((log.calories for log in day_logs), Decimal("0"))
    total_protein = sum((log.protein_g for log in day_logs), Decimal("0"))
    total_carbs = sum((log.carbs_g for log in day_logs), Decimal("0"))
    total_fat = sum((log.fat_g for log in day_logs), Decimal("0"))

    cal_goal = goal_pref.daily_calories_goal
    prot_goal = goal_pref.daily_protein_goal_g
    cal_pct = min(100, int(round((float(total_kcal) / cal_goal) * 100))) if cal_goal > 0 else 0
    prot_pct = min(100, int(round((float(total_protein) / prot_goal) * 100))) if prot_goal > 0 else 0
    cal_remaining = max(Decimal("0"), Decimal(cal_goal) - total_kcal)
    prot_remaining = max(Decimal("0"), Decimal(prot_goal) - total_protein)

    meal_groups = []
    for slot in MEAL_SLOTS:
        slot_items = [log for log in day_logs if log.meal_slot == slot["key"]]
        if not slot_items:
            continue
        slot_kcal = sum((it.calories for it in slot_items), Decimal("0"))
        slot_prot = sum((it.protein_g for it in slot_items), Decimal("0"))
        meal_groups.append(
            {
                "key": slot["key"],
                "label": slot["label"],
                "emoji": slot["emoji"],
                "total_kcal": format_decimal_clean(slot_kcal),
                "total_protein": format_decimal_clean(slot_prot),
                "items": [
                    {
                        "id": it.id,
                        "food_name": it.food_name,
                        "quantity_display": it.quantity_display,
                        "calories": format_decimal_clean(it.calories),
                        "protein_g": format_decimal_clean(it.protein_g),
                        "carbs_g": format_decimal_clean(it.carbs_g),
                        "fat_g": format_decimal_clean(it.fat_g),
                    }
                    for it in slot_items
                ],
            }
        )

    history_data = _collect_diet_history(
        request.user, request.GET, cal_goal, prot_goal, selected_date=selected_date
    )
    history_days = history_data["history_days"]
    date_filter = history_data["date_filter"]

    page_obj = Paginator(history_days, 5).get_page(request.GET.get("page"))
    pagination_params = {"date": selected_date.isoformat()}
    pagination_params.update(date_filter["query_params"])
    pagination_query = urlencode(pagination_params)

    export_params = dict(date_filter["query_params"])
    export_pdf_url = reverse("nutrition:export_diet_history_pdf")
    if export_params:
        export_pdf_url = f"{export_pdf_url}?{urlencode(export_params)}"
    clear_url = f"{reverse('nutrition:tracker')}?date={selected_date.isoformat()}#diet-history"

    context = {
        "meal_slots": MEAL_SLOTS,
        "food_categories": FOOD_CATEGORIES,
        "unit_options": [(k, v[1]) for k, v in UNIT_DISPLAY.items()],
        "catalog_foods": catalog_foods,
        "total_foods_count": len(catalog_foods),
        "hidden_defaults_count": hidden_defaults_count,
        "needs_nutrition_count": needs_nutrition_count,
        "import_summary": import_summary,
        "selected_date_iso": selected_date.isoformat(),
        "selected_date_display": selected_date.strftime("%A, %b %d, %Y"),
        "is_today": selected_date == today,
        "total_kcal_display": format_decimal_clean(total_kcal),
        "total_protein_display": format_decimal_clean(total_protein),
        "total_carbs_display": format_decimal_clean(total_carbs),
        "total_fat_display": format_decimal_clean(total_fat),
        "cal_goal": cal_goal,
        "prot_goal": prot_goal,
        "cal_pct": cal_pct,
        "prot_pct": prot_pct,
        "cal_remaining_display": format_decimal_clean(cal_remaining),
        "prot_remaining_display": format_decimal_clean(prot_remaining),
        "cal_reached": total_kcal >= Decimal(cal_goal),
        "prot_reached": total_protein >= Decimal(prot_goal),
        "meal_groups": meal_groups,
        "day_items_count": len(day_logs),
        "history_days": page_obj.object_list,
        "page_obj": page_obj,
        "pagination_query": pagination_query,
        "date_filter": date_filter,
        "export_pdf_url": export_pdf_url,
        "clear_url": clear_url,
    }
    return render(request, "nutrition/diet_tracker.html", context)


@login_required
def export_diet_history_pdf(request):
    """Export the currently filtered diet & calories history as a shareable PDF report."""
    goal_pref, _ = NutritionGoalPreference.objects.get_or_create(
        user=request.user,
        defaults={
            "daily_calories_goal": DEFAULT_CALORIES_GOAL,
            "daily_protein_goal_g": DEFAULT_PROTEIN_GOAL_G,
            "daily_carbs_goal_g": DEFAULT_CARBS_GOAL_G,
            "daily_fat_goal_g": DEFAULT_FAT_GOAL_G,
        },
    )
    cal_goal = goal_pref.daily_calories_goal
    prot_goal = goal_pref.daily_protein_goal_g
    data = _collect_diet_history(request.user, request.GET, cal_goal, prot_goal)

    summary_items = [
        ("Tracked Days", str(data["days_count"])),
        ("Avg Calories", f"{data['avg_kcal_display']} kcal"),
        ("Avg Protein", f"{data['avg_protein_display']} g"),
        ("Protein Goal Hit", f"{data['prot_hit_days']} / {data['days_count']}"),
    ]

    rows = []
    for day in data["history_days"]:
        rows.append(
            [
                day["formatted_date"],
                f"{day['kcal_display']} kcal{' (Goal)' if day['met_calories'] else ''}",
                f"{day['protein_display']} g{' (Goal)' if day['met_protein'] else ''}",
                f"C: {day['carbs_display']} g\nF: {day['fat_display']} g",
                f"{day['meals_count']} meals: {day['items_summary']}" if day["items_summary"] else "-",
            ]
        )

    return build_history_pdf_response(
        filename_prefix="gymbook-diet-history",
        title="Diet & Calories History Report",
        user=request.user,
        filter_label=data["date_filter"]["label"],
        summary_items=summary_items,
        columns=["Date", "Calories", "Protein", "Carbs / Fat", "Meals & Food Items"],
        rows=rows,
        col_widths_mm=[34, 24, 22, 22, 80],
        note=f"Daily goals: {cal_goal} kcal | {prot_goal} g protein. Export includes only entries matching the selected filter.",
    )
