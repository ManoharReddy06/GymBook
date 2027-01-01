"""Shared date-range filter parsing and ReportLab PDF export helpers for GymBook histories."""

from __future__ import annotations

import calendar
from datetime import date, timedelta
import io
import re
from xml.sax.saxutils import escape as xml_escape

from django.http import HttpResponse
from django.utils import timezone
from django.utils.text import slugify
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

HISTORY_PERIOD_CHOICES = [
    ("all", "All Time"),
    ("last_30", "Last 30 Days"),
    ("month", "Specific Month"),
    ("year", "Specific Year"),
    ("range", "Custom Date Range"),
    ("single", "Single Date"),
]

VALID_HISTORY_PERIODS = {key for key, _ in HISTORY_PERIOD_CHOICES}


def parse_iso_date(raw_value: str | None) -> date | None:
    """Parse an ISO YYYY-MM-DD date safely, returning None on empty/invalid input."""
    if not raw_value:
        return None
    try:
        return date.fromisoformat(str(raw_value).strip())
    except ValueError:
        return None


def parse_year_month(raw_value: str | None) -> tuple[int, int] | None:
    """Parse a YYYY-MM string safely, returning (year, month) or None."""
    if not raw_value:
        return None
    match = re.fullmatch(r"(\d{4})-(\d{2})", str(raw_value).strip())
    if not match:
        return None
    year, month = int(match.group(1)), int(match.group(2))
    if 2000 <= year <= 2100 and 1 <= month <= 12:
        return year, month
    return None


def parse_year(raw_value: str | None) -> int | None:
    """Parse a 4-digit year safely."""
    if not raw_value:
        return None
    cleaned = str(raw_value).strip()
    if not cleaned.isdigit():
        return None
    year = int(cleaned)
    return year if 2000 <= year <= 2100 else None


def parse_history_date_filter(
    params,
    *,
    today: date | None = None,
    single_date_param: str = "history_date",
) -> dict:
    """Parse unified history filter query params into start/end dates, UI state, and label."""
    ref_today = today or timezone.localdate()
    raw_period = (params.get("period") or "").strip().lower()
    single_date = parse_iso_date(params.get(single_date_param))
    month_raw = (params.get("month") or "").strip()
    year_raw = (params.get("year") or "").strip()
    date_from = parse_iso_date(params.get("date_from"))
    date_to = parse_iso_date(params.get("date_to"))

    # Infer filter mode gracefully for legacy links without ?period=
    if raw_period not in VALID_HISTORY_PERIODS:
        if single_date:
            period = "single"
        elif date_from or date_to:
            period = "range"
        elif parse_year_month(month_raw):
            period = "month"
        elif parse_year(year_raw):
            period = "year"
        else:
            period = "all"
    else:
        period = raw_period

    start_date: date | None = None
    end_date: date | None = None
    label = "All Time"
    query_params: dict[str, str] = {}
    month_value = ref_today.strftime("%Y-%m")
    year_value = str(ref_today.year)
    date_from_iso = ""
    date_to_iso = ""
    single_date_iso = ""

    if period == "last_30":
        start_date = ref_today - timedelta(days=29)
        end_date = ref_today
        label = f"Last 30 Days ({start_date.strftime('%b %d, %Y')} - {end_date.strftime('%b %d, %Y')})"
        query_params["period"] = "last_30"
    elif period == "month":
        ym = parse_year_month(month_raw) or (ref_today.year, ref_today.month)
        y, m = ym
        last_day = calendar.monthrange(y, m)[1]
        start_date = date(y, m, 1)
        end_date = date(y, m, last_day)
        month_value = f"{y:04d}-{m:02d}"
        year_value = str(y)
        label = start_date.strftime("%B %Y")
        query_params["period"] = "month"
        query_params["month"] = month_value
    elif period == "year":
        y = parse_year(year_raw) or ref_today.year
        start_date = date(y, 1, 1)
        end_date = date(y, 12, 31)
        year_value = str(y)
        label = f"Year {y}"
        query_params["period"] = "year"
        query_params["year"] = year_value
    elif period == "range":
        if date_from and date_to and date_from > date_to:
            date_from, date_to = date_to, date_from
        start_date = date_from
        end_date = date_to
        date_from_iso = date_from.isoformat() if date_from else ""
        date_to_iso = date_to.isoformat() if date_to else ""
        if date_from and date_to:
            label = f"{date_from.strftime('%b %d, %Y')} - {date_to.strftime('%b %d, %Y')}"
            query_params["period"] = "range"
            query_params["date_from"] = date_from_iso
            query_params["date_to"] = date_to_iso
        elif date_from:
            label = f"From {date_from.strftime('%b %d, %Y')}"
            query_params["period"] = "range"
            query_params["date_from"] = date_from_iso
        elif date_to:
            label = f"Up to {date_to.strftime('%b %d, %Y')}"
            query_params["period"] = "range"
            query_params["date_to"] = date_to_iso
        else:
            period = "all"
            label = "All Time"
    elif period == "single":
        if single_date:
            start_date = single_date
            end_date = single_date
            single_date_iso = single_date.isoformat()
            label = single_date.strftime("%b %d, %Y")
            query_params[single_date_param] = single_date_iso
        else:
            period = "all"
            label = "All Time"

    def matches(d: date) -> bool:
        if start_date and d < start_date:
            return False
        if end_date and d > end_date:
            return False
        return True

    def filter_queryset(qs, field_name: str = "date"):
        if start_date:
            qs = qs.filter(**{f"{field_name}__gte": start_date})
        if end_date:
            qs = qs.filter(**{f"{field_name}__lte": end_date})
        return qs

    return {
        "period": period,
        "period_choices": HISTORY_PERIOD_CHOICES,
        "start_date": start_date,
        "end_date": end_date,
        "month_value": month_value,
        "year_value": year_value,
        "date_from_iso": date_from_iso,
        "date_to_iso": date_to_iso,
        "single_date_iso": single_date_iso,
        "single_date_param": single_date_param,
        "label": label,
        "has_filter": period != "all",
        "query_params": query_params,
        "matches": matches,
        "filter_queryset": filter_queryset,
        "year_options": [str(y) for y in range(ref_today.year + 1, max(ref_today.year - 6, 2020) - 1, -1)],
    }


def get_profile_display_name(user) -> str:
    """Return user's full name (with @username when distinct) or username for PDF headers."""
    full_name = (user.get_full_name() or "").strip()
    username = (user.get_username() or "").strip()
    if full_name and full_name.lower() != username.lower():
        return f"{full_name} (@{username})"
    return full_name or username or "GymBook User"


def _pdf_safe(text: str | int | float | None) -> str:
    """Normalize text for ReportLab's built-in Helvetica (WinAnsi) font with no missing glyphs."""
    if text is None:
        return ""
    s = str(text)
    replacements = {
        "→": "->",
        "←": "<-",
        "×": "x",
        "÷": "/",
        "–": "-",
        "—": "-",
        "•": "|",
        "“": '"',
        "”": '"',
        "’": "'",
        "‘": "'",
        "\u00a0": " ",
        "\ufe0f": "",
    }
    for src, dst in replacements.items():
        s = s.replace(src, dst)
    # Strip characters outside printable WinAnsi / Latin-1 (e.g., emojis)
    cleaned = "".join(ch if ch == "\n" or (32 <= ord(ch) <= 255) else "" for ch in s)
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    return cleaned.strip()


def _p_html(text: str | int | float | None) -> str:
    """Escape text for ReportLab Paragraph XML preserving explicit newlines as <br/>."""
    return xml_escape(_pdf_safe(text)).replace("\n", "<br/>")


class _GymBookNumberedCanvas(canvas.Canvas):
    """Canvas subclass that stamps subtle GymBook footer + Page X of Y on every PDF page."""

    def __init__(self, *args, profile_label: str = "", **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict] = []
        self._profile_label = _pdf_safe(profile_label)

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_footer(total_pages)
            super().showPage()
        super().save()

    def _draw_footer(self, total_pages: int):
        page_w, _ = A4
        self.saveState()
        self.setStrokeColor(colors.HexColor("#d4d4d8"))
        self.setLineWidth(0.5)
        self.line(14 * mm, 13 * mm, page_w - 14 * mm, 13 * mm)
        self.setFont("Helvetica", 7.5)
        self.setFillColor(colors.HexColor("#71717a"))
        left_text = f"GymBook  |  Profile: {self._profile_label}"
        self.drawString(14 * mm, 8.5 * mm, left_text)
        right_text = f"Page {self._pageNumber} of {total_pages}"
        self.drawRightString(page_w - 14 * mm, 8.5 * mm, right_text)
        self.restoreState()


def build_history_pdf_response(
    *,
    filename_prefix: str,
    title: str,
    user,
    filter_label: str,
    summary_items: list[tuple[str, str]],
    columns: list[str],
    rows: list[list[str]],
    col_widths_mm: list[float] | None = None,
    note: str = "",
) -> HttpResponse:
    """Build and return a clean, print-ready A4 PDF download for any filtered GymBook history."""
    buffer = io.BytesIO()
    page_w, page_h = A4
    left_margin = 14 * mm
    right_margin = 14 * mm
    usable_w = page_w - left_margin - right_margin

    profile_name = get_profile_display_name(user)
    user_email = (getattr(user, "email", "") or "").strip()
    generated_at = timezone.localtime(timezone.now()).strftime("%b %d, %Y at %I:%M %p")

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=left_margin,
        rightMargin=right_margin,
        topMargin=14 * mm,
        bottomMargin=19 * mm,
        title=_pdf_safe(f"{title} - {profile_name}"),
        author="GymBook",
    )

    styles = getSampleStyleSheet()
    brand_style = ParagraphStyle(
        "GBBrand",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=9,
        textColor=colors.HexColor("#a1a1aa"),
        spaceAfter=2,
    )
    title_style = ParagraphStyle(
        "GBTitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=17,
        leading=21,
        textColor=colors.white,
        spaceAfter=3,
    )
    sub_style = ParagraphStyle(
        "GBSub",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=12,
        textColor=colors.HexColor("#d4d4d8"),
    )
    profile_label_style = ParagraphStyle(
        "GBProfileLabel",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=7.2,
        textColor=colors.HexColor("#a1a1aa"),
        spaceAfter=1,
        alignment=2,
    )
    profile_name_style = ParagraphStyle(
        "GBProfileName",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=14,
        textColor=colors.white,
        alignment=2,
    )
    profile_meta_style = ParagraphStyle(
        "GBProfileMeta",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=7.6,
        leading=10.5,
        textColor=colors.HexColor("#a1a1aa"),
        alignment=2,
    )
    stat_label_style = ParagraphStyle(
        "GBStatLabel",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=7,
        textColor=colors.HexColor("#52525b"),
        spaceAfter=2,
    )
    stat_val_style = ParagraphStyle(
        "GBStatVal",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=12.5,
        leading=15,
        textColor=colors.HexColor("#121212"),
    )
    th_style = ParagraphStyle(
        "GBTh",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8,
        leading=10,
        textColor=colors.white,
    )
    td_style = ParagraphStyle(
        "GBTd",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=7.8,
        leading=10.5,
        textColor=colors.HexColor("#18181b"),
    )
    td_bold_style = ParagraphStyle(
        "GBTdBold",
        parent=td_style,
        fontName="Helvetica-Bold",
        textColor=colors.HexColor("#121212"),
    )
    note_style = ParagraphStyle(
        "GBNote",
        parent=styles["Normal"],
        fontName="Helvetica-Oblique",
        fontSize=7.8,
        leading=11,
        textColor=colors.HexColor("#52525b"),
    )

    story = []

    # 1. Dark Matte Obsidian Banner with prominent Profile Name at top
    right_cell_content = [
        Paragraph("PROFILE", profile_label_style),
        Paragraph(_p_html(profile_name), profile_name_style),
    ]
    if user_email:
        right_cell_content.append(Paragraph(_p_html(user_email), profile_meta_style))
    right_cell_content.append(Paragraph(_p_html(f"Generated: {generated_at}"), profile_meta_style))

    header_table = Table(
        [
            [
                [
                    Paragraph("GYMBOOK  |  EXPORTED REPORT", brand_style),
                    Paragraph(_p_html(title), title_style),
                    Paragraph(_p_html(f"Filter: {filter_label}"), sub_style),
                ],
                right_cell_content,
            ]
        ],
        colWidths=[usable_w * 0.58, usable_w * 0.42],
    )
    header_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#141416")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 12),
                ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                ("TOPPADDING", (0, 0), (-1, -1), 11),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 11),
                ("ROUNDEDCORNERS", [8, 8, 8, 8]),
            ]
        )
    )
    story.append(header_table)
    story.append(Spacer(1, 5 * mm))

    # 2. Summary KPI Strip
    if summary_items:
        count = len(summary_items)
        summary_cells = [
            [
                Paragraph(_p_html(lbl.upper()), stat_label_style),
                Paragraph(_p_html(val), stat_val_style),
            ]
            for lbl, val in summary_items
        ]
        summary_table = Table([summary_cells], colWidths=[usable_w / count] * count)
        summary_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f4f4f5")),
                    ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#d4d4d8")),
                    ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#e4e4e7")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 8),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                    ("TOPPADDING", (0, 0), (-1, -1), 7),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ]
            )
        )
        story.append(summary_table)
        story.append(Spacer(1, 5 * mm))

    # 3. Data Table
    if col_widths_mm and len(col_widths_mm) == len(columns):
        total_mm = sum(col_widths_mm)
        col_widths = [usable_w * (w / total_mm) for w in col_widths_mm]
    else:
        col_widths = [usable_w / max(1, len(columns))] * len(columns)

    table_data = [[Paragraph(_p_html(col.upper()), th_style) for col in columns]]
    if rows:
        for row in rows:
            rendered_row = []
            for idx, cell in enumerate(row):
                st = td_bold_style if idx == 0 else td_style
                rendered_row.append(Paragraph(_p_html(cell), st))
            table_data.append(rendered_row)
    else:
        empty_row = [Paragraph("No entries match the selected filter.", td_style)] + [
            Paragraph("", td_style) for _ in range(len(columns) - 1)
        ]
        table_data.append(empty_row)

    data_table = Table(table_data, colWidths=col_widths, repeatRows=1)
    style_cmds = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f1f24")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, 0), 7),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 7),
        ("TOPPADDING", (0, 1), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 1), (-1, -1), 6),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d4d4d8")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8f8fa")]),
    ]
    if not rows and len(columns) > 1:
        style_cmds.append(("SPAN", (0, 1), (-1, 1)))
        style_cmds.append(("ALIGN", (0, 1), (-1, 1), "CENTER"))
    data_table.setStyle(TableStyle(style_cmds))
    story.append(data_table)

    if note:
        story.append(Spacer(1, 4 * mm))
        story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#e4e4e7")))
        story.append(Spacer(1, 2 * mm))
        story.append(Paragraph(_p_html(note), note_style))

    def _canvas_factory(*args, **kwargs):
        return _GymBookNumberedCanvas(*args, profile_label=profile_name, **kwargs)

    doc.build(story, canvasmaker=_canvas_factory)

    safe_prefix = slugify(filename_prefix) or "gymbook-history"
    safe_user = slugify(user.get_username()) or "user"
    stamp = timezone.localdate().isoformat()
    filename = f"{safe_prefix}-{safe_user}-{stamp}.pdf"

    response = HttpResponse(buffer.getvalue(), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response["X-Content-Type-Options"] = "nosniff"
    return response
