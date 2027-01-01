"""Local deterministic text reader and diet-plan parser for uploaded images and PDFs.

No external AI/LLM APIs are used:
- PDFs: extracts embedded text via `pypdf`, falling back to OCR on embedded images.
- Images: uses `pytesseract` (if available) or Windows built-in WinRT OCR (`Windows.Media.Ocr.OcrEngine`)
  with row-preserving Y-coordinate sorting so tabular diet charts stay aligned.
"""

from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
from decimal import Decimal, InvalidOperation
from pathlib import Path

from PIL import Image, ImageOps

ALLOWED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
ALLOWED_PDF_EXTS = {".pdf"}
ALLOWED_UPLOAD_EXTS = ALLOWED_IMAGE_EXTS | ALLOWED_PDF_EXTS
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB


class ImportExtractionError(Exception):
    """Raised when an uploaded file cannot be read for food text."""


_WINDOWS_OCR_SCRIPT = r"""
param([Parameter(Mandatory=$true)][string]$ImagePath)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[void][Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime]
[void][Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
[void][Windows.Media.Ocr.OcrEngine, Windows.Media.Ocr, ContentType=WindowsRuntime]
[void][Windows.Storage.Streams.IRandomAccessStream, Windows.Storage.Streams, ContentType=WindowsRuntime]
[void][Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
[void][Windows.Media.Ocr.OcrResult, Windows.Media.Ocr, ContentType=WindowsRuntime]

$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]

function Await-WinRT($AsyncOp, $ResultType) {
    $task = $asTaskGeneric.MakeGenericMethod($ResultType).Invoke($null, @($AsyncOp))
    $task.Wait() | Out-Null
    return $task.Result
}

$fullPath = (Resolve-Path -LiteralPath $ImagePath).Path
$netStream = [System.IO.File]::OpenRead($fullPath)
try {
    $stream = [System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($netStream)
    $decoder = Await-WinRT ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bitmap = Await-WinRT ($decoder.GetSoftwareBitmapAsync([Windows.Graphics.Imaging.BitmapPixelFormat]::Bgra8, [Windows.Graphics.Imaging.BitmapAlphaMode]::Premultiplied)) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
    if ($null -eq $engine) {
        [void][Windows.Globalization.Language, Windows.Globalization, ContentType=WindowsRuntime]
        $lang = New-Object Windows.Globalization.Language('en-US')
        $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($lang)
    }
    if ($null -eq $engine) {
        throw 'No Windows OCR language pack is available.'
    }
    $result = Await-WinRT ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
} finally {
    $netStream.Dispose()
}

# Rebuild visual rows by word vertical center so table columns stay on the same line.
$words = @()
foreach ($line in $result.Lines) {
    foreach ($w in $line.Words) {
        $rect = $w.BoundingRect
        $words += [PSCustomObject]@{
            Text = $w.Text
            X = [double]$rect.X
            Y = [double]$rect.Y
            H = [double]$rect.Height
            MidY = ([double]$rect.Y + ([double]$rect.Height / 2.0))
        }
    }
}
if ($words.Count -eq 0) {
    exit 0
}
$sorted = $words | Sort-Object MidY, X
$rows = @()
foreach ($w in $sorted) {
    $placed = $false
    foreach ($row in $rows) {
        $tol = [Math]::Max(8.0, [Math]::Min($row.AvgH, $w.H) * 0.65)
        if ([Math]::Abs($w.MidY - $row.AvgY) -le $tol) {
            $row.Items.Add($w)
            $count = $row.Items.Count
            $row.AvgY = (($row.AvgY * ($count - 1)) + $w.MidY) / $count
            $row.AvgH = (($row.AvgH * ($count - 1)) + $w.H) / $count
            $placed = $true
            break
        }
    }
    if (-not $placed) {
        $list = New-Object System.Collections.Generic.List[object]
        $list.Add($w)
        $rows += [PSCustomObject]@{
            AvgY = $w.MidY
            AvgH = $w.H
            Items = $list
        }
    }
}
$outLines = foreach ($row in ($rows | Sort-Object AvgY)) {
    (($row.Items | Sort-Object X) | ForEach-Object { $_.Text }) -join ' '
}
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$outLines -join "`n"
"""


def _prepare_image_for_ocr(image_bytes: bytes) -> str:
    """Normalize EXIF orientation, upscale small screenshots, and write a temp PNG."""
    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            img = ImageOps.exif_transpose(img)
            if img.mode in ("RGBA", "LA", "P"):
                bg = Image.new("RGB", img.size, (255, 255, 255))
                converted = img.convert("RGBA")
                bg.paste(converted, mask=converted.split()[-1])
                img = bg
            else:
                img = img.convert("RGB")
            w, h = img.size
            if w > 0 and h > 0 and max(w, h) < 1200:
                scale = 2 if max(w, h) >= 400 else 3
                img = img.resize((w * scale, h * scale), Image.Resampling.LANCZOS)
            fd, tmp_path = tempfile.mkstemp(suffix=".png", prefix="gymbook_ocr_")
            os.close(fd)
            img.save(tmp_path, format="PNG")
            return tmp_path
    except Exception as exc:
        raise ImportExtractionError(f"Could not open image file: {exc}") from exc


def _ocr_with_tesseract(image_path: str) -> str:
    import pytesseract  # type: ignore[import-not-found]

    with Image.open(image_path) as img:
        return pytesseract.image_to_string(img, config="--psm 6") or ""


def _ocr_with_windows_winrt(image_path: str) -> str:
    fd, ps_path = tempfile.mkstemp(suffix=".ps1", prefix="gymbook_ocr_")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(_WINDOWS_OCR_SCRIPT)
        proc = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                ps_path,
                "-ImagePath",
                image_path,
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=45,
            check=False,
        )
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "").strip()
            raise ImportExtractionError(f"Windows OCR failed: {err[:180]}")
        return proc.stdout or ""
    except subprocess.TimeoutExpired as exc:
        raise ImportExtractionError("Image text reading timed out. Try a smaller or clearer image.") from exc
    finally:
        try:
            os.remove(ps_path)
        except OSError:
            pass


def extract_text_from_image_bytes(image_bytes: bytes) -> str:
    """Extract text from image bytes using Tesseract (preferred if installed) or Windows OCR."""
    tmp_img = _prepare_image_for_ocr(image_bytes)
    try:
        if shutil.which("tesseract"):
            try:
                return _ocr_with_tesseract(tmp_img)
            except ImportError:
                pass
        if sys.platform == "win32":
            return _ocr_with_windows_winrt(tmp_img)
        raise ImportExtractionError(
            "Image OCR is not configured on this server yet. "
            "Upload a text-based PDF, or install tesseract-ocr on the server."
        )
    finally:
        try:
            os.remove(tmp_img)
        except OSError:
            pass


def extract_text_from_pdf_bytes(pdf_bytes: bytes) -> str:
    """Extract text from a PDF via pypdf, with OCR fallback for scanned image-only PDFs."""
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise ImportExtractionError(
            "PDF reading library (pypdf) is not installed on this environment."
        ) from exc

    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
    except Exception as exc:
        raise ImportExtractionError(f"Could not read PDF file: {exc}") from exc

    chunks = []
    for page in reader.pages[:20]:
        text = page.extract_text() or ""
        if text.strip():
            chunks.append(text)

    combined = "\n".join(chunks).strip()
    if combined:
        return combined

    # Scanned PDF fallback: OCR embedded images if available.
    ocr_chunks = []
    images_seen = 0
    for page in reader.pages[:10]:
        for img_file in getattr(page, "images", []):
            if images_seen >= 6:
                break
            images_seen += 1
            try:
                text = extract_text_from_image_bytes(img_file.data)
            except ImportExtractionError:
                continue
            if text.strip():
                ocr_chunks.append(text)
        if images_seen >= 6:
            break

    if ocr_chunks:
        return "\n".join(ocr_chunks).strip()

    raise ImportExtractionError(
        "No readable text was found inside this PDF. Try a sharper image or a text-based PDF."
    )


def extract_text_from_upload(uploaded_file) -> str:
    """Validate an uploaded image or PDF file and return extracted raw text."""
    if not uploaded_file:
        raise ImportExtractionError("Please choose an image (PNG, JPG, WEBP) or PDF file to upload.")
    name = (getattr(uploaded_file, "name", "") or "").strip()
    ext = Path(name).suffix.lower()
    if ext not in ALLOWED_UPLOAD_EXTS:
        raise ImportExtractionError(
            "Unsupported file type. Upload a PNG, JPG, JPEG, WEBP, BMP, TIFF, or PDF file."
        )
    size = getattr(uploaded_file, "size", 0) or 0
    if size > MAX_UPLOAD_BYTES:
        raise ImportExtractionError("File is too large. Please upload a file under 10 MB.")
    raw_bytes = uploaded_file.read()
    if not raw_bytes:
        raise ImportExtractionError("The uploaded file is empty.")
    if ext in ALLOWED_PDF_EXTS:
        return extract_text_from_pdf_bytes(raw_bytes)
    return extract_text_from_image_bytes(raw_bytes)


# ---------------------------------------------------------------------------
# Deterministic diet-text parser & duplicate matcher
# ---------------------------------------------------------------------------

_IGNORE_EXACT_LINES = {
    "diet",
    "diet plan",
    "diet chart",
    "meal plan",
    "meal chart",
    "food plan",
    "food list",
    "food items",
    "breakfast",
    "morning breakfast",
    "early morning",
    "mid morning",
    "mid-morning",
    "pre workout",
    "pre-workout",
    "post workout",
    "post-workout",
    "lunch",
    "afternoon lunch",
    "evening snack",
    "evening snacks",
    "evening",
    "snack",
    "snacks",
    "dinner",
    "night dinner",
    "night",
    "late night",
    "bedtime",
    "total",
    "totals",
    "daily total",
    "grand total",
    "notes",
    "note",
    "water",
    "hydration",
    "macros",
    "nutrition",
    "calories",
    "protein",
    "carbs",
    "fat",
    "fats",
    "quantity",
    "qty",
    "item",
    "items",
    "food",
    "foods",
    "time",
    "meal",
    "meals",
    "s no",
    "sl no",
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
}

_MEAL_PREFIX_RE = re.compile(
    r"^(?:early\s+morning|mid[\s-]?morning|morning\s+breakfast|morning|pre[\s-]?workout|"
    r"post[\s-]?workout|afternoon\s+lunch|afternoon|evening\s+snacks?|evening|"
    r"night\s+dinner|late\s+night|breakfast|lunch|dinner|snacks?|bedtime|meal\s*\d+)\s*[:\-–—]\s*",
    re.IGNORECASE,
)

_TIME_PREFIX_RE = re.compile(
    r"^\d{1,2}(?:[:.]\d{2})?\s*(?:am|pm)(?:\s*[-–—]\s*\d{1,2}(?:[:.]\d{2})?\s*(?:am|pm))?\s*[:\-–—]?\s*",
    re.IGNORECASE,
)

_BULLET_PREFIX_RE = re.compile(r"^(?:[\u2022\u2023\u25e6\u2043\u2219•*✓✔▪▫►➤\-–—]+|\d+[.)])\s*")

_CAL_RE = re.compile(
    r"(?:(?P<label_first>(?:calories|calorie|kcal|cals|cal)\s*[:=-]?\s*)(?P<val1>\d+(?:\.\d+)?)\b|"
    r"(?P<val2>\d+(?:\.\d+)?)\s*(?:kcal|calories|calorie|cals|cal)\b)",
    re.IGNORECASE,
)

_PROT_RE = re.compile(
    r"(?:(?P<label_first>(?:protein|prot|pro)\s*[:=-]?\s*)(?P<val1>\d+(?:\.\d+)?)\s*g?\b|"
    r"(?P<val2>\d+(?:\.\d+)?)\s*(?:g\s*)?(?:protein|prot|pro|p)\b)",
    re.IGNORECASE,
)

_CARB_RE = re.compile(
    r"(?:(?P<label_first>(?:carbohydrates|carbs|carb|cho)\s*[:=-]?\s*)(?P<val1>\d+(?:\.\d+)?)\s*g?\b|"
    r"(?P<val2>\d+(?:\.\d+)?)\s*(?:g\s*)?(?:carbohydrates|carbs|carb|c)\b)",
    re.IGNORECASE,
)

_FAT_RE = re.compile(
    r"(?:(?P<label_first>(?:fats|fat)\s*[:=-]?\s*)(?P<val1>\d+(?:\.\d+)?)\s*g?\b|"
    r"(?P<val2>\d+(?:\.\d+)?)\s*(?:g\s*)?(?:fats|fat|f)\b)",
    re.IGNORECASE,
)

_QTY_UNIT_RE = re.compile(
    r"\b(?P<qty>\d+(?:\.\d+)?)\s*(?P<unit>kg|ml|gms|gm|grams|gram|g|scoops|scoop|slices|slice|"
    r"tbsp|tsp|pieces|piece|pcs|pc|cups|cup|bowls|bowl|glasses|glass|katori)\b",
    re.IGNORECASE,
)

_LEADING_COUNT_RE = re.compile(r"^(?P<qty>\d+(?:\.\d+)?)\s+(?=[a-zA-Z])")

_UNIT_MAP = {
    "g": "g",
    "gm": "g",
    "gms": "g",
    "gram": "g",
    "grams": "g",
    "kg": "g",
    "ml": "ml",
    "scoop": "scoop",
    "scoops": "scoop",
    "slice": "slice",
    "slices": "slice",
    "tbsp": "tbsp",
    "tsp": "tsp",
    "pc": "piece",
    "pcs": "piece",
    "piece": "piece",
    "pieces": "piece",
    "cup": "piece",
    "cups": "piece",
    "bowl": "piece",
    "bowls": "piece",
    "glass": "piece",
    "glasses": "piece",
    "katori": "piece",
}

_COUNTABLE_SET = {"piece", "slice", "scoop", "tbsp", "tsp"}

_NON_VEG_KEYWORDS = {
    "egg", "eggs", "eggfry", "omelette", "omelet", "bhurji", "chicken", "fish",
    "prawn", "prawns", "mutton", "tuna", "salmon", "meat", "beef", "pork", "turkey", "shrimp",
}

_CATEGORY_KEYWORDS = [
    ("protein_meat", {"egg", "eggs", "eggfry", "omelette", "omelet", "bhurji", "chicken", "fish", "prawn", "prawns", "mutton", "tuna", "salmon", "meat", "shrimp"}),
    ("dairy_supps", {"milk", "curd", "dahi", "yogurt", "yoghurt", "paneer", "tofu", "whey", "creatine", "protein", "lassi", "buttermilk", "chaas", "cheese", "gainer"}),
    ("dals_soya", {"dal", "dhal", "rajma", "chole", "chana", "sprout", "sprouts", "soya", "soy", "moong", "toor", "masoor", "lentil", "lentils", "sattu", "chickpea", "chickpeas", "bean", "beans"}),
    ("fruits_veggies", {"banana", "apple", "orange", "papaya", "mango", "berry", "berries", "guava", "kiwi", "grape", "grapes", "date", "dates", "khajoor", "cucumber", "kheera", "carrot", "gajar", "salad", "veg", "vegetable", "vegetables", "sabzi", "curry", "broccoli", "spinach", "palak", "tomato", "onion", "beetroot", "cabbage"}),
    ("fats_nuts", {"almond", "almonds", "badam", "walnut", "walnuts", "akhrot", "peanut", "peanuts", "moongfali", "cashew", "pistachio", "seed", "seeds", "chia", "flax", "ghee", "butter", "oil", "honey", "avocado", "nut", "nuts"}),
]

_GENERIC_BUILT_IN_ALIASES = {
    "boiled_egg": {"egg", "eggs", "whole egg", "whole eggs", "boiled egg", "boiled eggs"},
    "egg_white": {"egg white", "egg whites"},
    "toned_milk": {"milk"},
    "oats_dry": {"oats"},
    "white_rice_cooked": {"rice", "white rice"},
    "curd_dahi": {"curd", "dahi"},
    "roti_chapati": {"roti", "chapati", "phulka"},
    "paneer": {"paneer"},
    "whey_protein": {"whey", "whey protein"},
    "chicken_breast_cooked": {"chicken breast"},
    "peanut_butter": {"peanut butter"},
    "banana": {"banana", "bananas"},
    "apple": {"apple", "apples"},
    "cucumber": {"cucumber", "kheera"},
    "carrot": {"carrot", "gajar"},
    "almonds": {"almond", "almonds", "badam"},
    "dates": {"date", "dates", "khajoor"},
    "walnuts": {"walnut", "walnuts", "akhrot"},
    "roasted_peanuts": {"peanut", "peanuts", "moongfali"},
    "vegetable_curry": {"sabzi", "veg curry", "vegetable curry"},
    "buttermilk": {"buttermilk", "chaas"},
}


def normalize_food_name(name: str) -> str:
    """Normalize a food name for case/punctuation-insensitive comparison."""
    text = (name or "").lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _singular_plural_variants(norm: str) -> set[str]:
    out = {norm}
    if not norm or " " in norm:
        return out
    if len(norm) > 3 and norm.endswith("ies"):
        out.add(norm[:-3] + "y")
    elif len(norm) > 3 and norm.endswith("es"):
        out.add(norm[:-2])
        out.add(norm[:-1])
    elif len(norm) > 2 and norm.endswith("s") and norm not in {"oats", "sprouts", "seeds", "beans", "prawns", "nuts"}:
        out.add(norm[:-1])
    else:
        out.add(norm + "s")
    return out


def build_existing_food_match_index(catalog_foods: list[dict]) -> dict[str, str]:
    """Map normalized names & unambiguous aliases to existing food display names."""
    index: dict[str, str] = {}
    for food in catalog_foods:
        display = food["name"]
        key = food.get("key", "")
        candidates = set()
        raw_name = food["name"]
        candidates.add(normalize_food_name(raw_name))
        no_paren = re.sub(r"\([^)]*\)", " ", raw_name)
        candidates.add(normalize_food_name(no_paren))
        for part in no_paren.split("/"):
            p = normalize_food_name(part)
            if p:
                candidates.add(p)
        if key in _GENERIC_BUILT_IN_ALIASES:
            candidates.update(_GENERIC_BUILT_IN_ALIASES[key])
        expanded = set()
        for c in candidates:
            if c:
                expanded.update(_singular_plural_variants(c))
        for c in expanded:
            index.setdefault(c, display)
    return index


def find_duplicate_food_name(candidate_name: str, match_index: dict[str, str]) -> str | None:
    """Return existing food's display name if `candidate_name` already exists in library."""
    norm = normalize_food_name(candidate_name)
    if not norm:
        return None
    for variant in _singular_plural_variants(norm):
        if variant in match_index:
            return match_index[variant]
    return None


def _to_decimal(raw: str | None, max_val: Decimal) -> Decimal | None:
    if not raw:
        return None
    try:
        val = Decimal(raw)
    except InvalidOperation:
        return None
    if val < 0 or val > max_val:
        return None
    return val.quantize(Decimal("0.1"))


def _infer_category_and_veg(name: str) -> tuple[str, bool, str]:
    tokens = set(normalize_food_name(name).split())
    is_veg = not bool(tokens & _NON_VEG_KEYWORDS)
    category = "grains_breakfast"
    for cat_key, keywords in _CATEGORY_KEYWORDS:
        if tokens & keywords:
            category = cat_key
            break
    emoji_map = {
        "protein_meat": "\U0001f373",
        "dairy_supps": "\U0001f95b",
        "grains_breakfast": "\U0001f963",
        "dals_soya": "\U0001fad8",
        "fruits_veggies": "\U0001f957",
        "fats_nuts": "\U0001f95c",
    }
    return category, is_veg, emoji_map.get(category, "\U0001f37d\ufe0f")


def _extract_macro(regex: re.Pattern, text: str, max_val: Decimal) -> tuple[Decimal | None, str]:
    match = regex.search(text)
    if not match:
        return None, text
    raw_val = match.group("val1") or match.group("val2")
    val = _to_decimal(raw_val, max_val)
    cleaned = f"{text[:match.start()]} {text[match.end():]}"
    return val, cleaned


def _parse_single_item(segment: str) -> dict | None:
    text = segment.strip()
    if not text:
        return None
    text = _BULLET_PREFIX_RE.sub("", text).strip()
    text = _TIME_PREFIX_RE.sub("", text).strip()
    text = _MEAL_PREFIX_RE.sub("", text).strip()
    if not text:
        return None

    low_norm = normalize_food_name(text)
    if not low_norm or low_norm in _IGNORE_EXACT_LINES:
        return None

    kcal, work = _extract_macro(_CAL_RE, text, Decimal("5000"))
    protein, work = _extract_macro(_PROT_RE, work, Decimal("500"))
    carbs, work = _extract_macro(_CARB_RE, work, Decimal("500"))
    fat, work = _extract_macro(_FAT_RE, work, Decimal("500"))

    unit = "g"
    base_qty: Decimal | None = None
    qty_match = _QTY_UNIT_RE.search(work)
    if qty_match:
        raw_qty = _to_decimal(qty_match.group("qty"), Decimal("5000"))
        raw_unit = qty_match.group("unit").lower()
        if raw_qty is not None and raw_qty > 0:
            unit = _UNIT_MAP.get(raw_unit, "g")
            base_qty = raw_qty * Decimal("1000") if raw_unit == "kg" else raw_qty
            if base_qty > Decimal("1000"):
                base_qty = Decimal("1000")
        work = f"{work[:qty_match.start()]} {work[qty_match.end():]}"
    else:
        lead_match = _LEADING_COUNT_RE.match(work.strip())
        if lead_match:
            raw_qty = _to_decimal(lead_match.group("qty"), Decimal("100"))
            if raw_qty is not None and raw_qty > 0:
                stripped_work = work.strip()
                work = stripped_work[lead_match.end():]
                unit = "piece"
                base_qty = raw_qty

    # Clean leftover separators and stray numbers/symbols around the food name.
    work = re.sub(r"[|,;:()\[\]{}/\\+=]+", " ", work)
    work = re.sub(r"\s*[-–—]\s*", " ", work)
    work = re.sub(r"\bof\b", " ", work, flags=re.IGNORECASE)
    work = re.sub(r"\b\d+(?:\.\d+)?\b", " ", work)
    work = re.sub(r"\s+", " ", work).strip(" .,'\"")

    norm = normalize_food_name(work)
    if len(norm) < 2 or norm in _IGNORE_EXACT_LINES:
        return None
    if not re.search(r"[a-zA-Z]{2,}", work):
        return None
    # Skip stray unit words if nothing meaningful remained.
    if norm in _UNIT_MAP or norm in {"total", "avg", "per", "serving", "approx", "with", "and", "or"}:
        return None

    display_name = " ".join(
        word if (word.isupper() and len(word) <= 4) else word.capitalize()
        for word in work.split()
    )[:80]

    if base_qty is None:
        base_qty = Decimal("1") if unit in _COUNTABLE_SET else Decimal("100")

    category, is_veg, emoji = _infer_category_and_veg(display_name)
    return {
        "name": display_name,
        "category": category,
        "emoji": emoji,
        "unit": unit,
        "base_qty": base_qty,
        "kcal": kcal,
        "protein": protein,
        "carbs": carbs,
        "fat": fat,
        "is_veg": is_veg,
    }


def _has_macro_or_qty(segment: str) -> bool:
    return bool(
        _CAL_RE.search(segment)
        or _PROT_RE.search(segment)
        or _CARB_RE.search(segment)
        or _FAT_RE.search(segment)
        or _QTY_UNIT_RE.search(segment)
    )


def parse_diet_text(raw_text: str) -> list[dict]:
    """Parse extracted OCR/PDF diet text into structured candidate food items."""
    if not raw_text or not raw_text.strip():
        return []

    parsed: list[dict] = []
    seen_in_batch: set[str] = set()

    for raw_line in raw_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        # Remove leading timestamp / meal labels first so comma splitting works on "Breakfast: eggs, sprouts".
        line = _BULLET_PREFIX_RE.sub("", line).strip()
        line = _TIME_PREFIX_RE.sub("", line).strip()
        line = _MEAL_PREFIX_RE.sub("", line).strip()
        if not line:
            continue
        if normalize_food_name(line) in _IGNORE_EXACT_LINES:
            continue

        # Split lines separated by '+' or ';' or '&' cleanly.
        if any(sep in line for sep in ("+", ";", "|")):
            segments = re.split(r"\s*[+;]\s*|\s*\|\s*", line)
            # If pipe was just separating table columns (name | 50g | 2.5p), rejoin row instead!
            if "|" in line and sum(1 for s in segments if _has_macro_or_qty(s)) >= 1 and sum(1 for s in segments if re.search(r"[a-zA-Z]{2,}", s)) <= 1:
                segments = [line]
        elif "," in line:
            parts = [p.strip() for p in line.split(",") if p.strip()]
            # Split commas when each part looks like its own food item (not "egg, 100 kcal, 6g protein").
            food_like_parts = [p for p in parts if re.search(r"[a-zA-Z]{2,}", _CAL_RE.sub("", _PROT_RE.sub("", _CARB_RE.sub("", _FAT_RE.sub("", _QTY_UNIT_RE.sub("", p))))))]
            if len(food_like_parts) >= 2:
                segments = parts
            else:
                segments = [line]
        else:
            segments = [line]

        for seg in segments:
            item = _parse_single_item(seg)
            if not item:
                continue
            key = normalize_food_name(item["name"])
            if key in seen_in_batch:
                continue
            seen_in_batch.add(key)
            parsed.append(item)

    return parsed
