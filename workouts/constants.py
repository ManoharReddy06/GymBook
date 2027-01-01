"""Shared constants for weekly splits and valid exercise variations per category."""

DAYS_OF_WEEK = [
    {"index": 0, "name": "Monday", "short": "MON", "icon": "barbell"},
    {"index": 1, "name": "Tuesday", "short": "TUE", "icon": "dumbbell"},
    {"index": 2, "name": "Wednesday", "short": "WED", "icon": "kettlebell"},
    {"index": 3, "name": "Thursday", "short": "THU", "icon": "flame"},
    {"index": 4, "name": "Friday", "short": "FRI", "icon": "bolt"},
    {"index": 5, "name": "Saturday", "short": "SAT", "icon": "plate"},
    {"index": 6, "name": "Sunday", "short": "SUN", "icon": "recovery"},
]

DAY_NAME_BY_INDEX = {day["index"]: day["name"] for day in DAYS_OF_WEEK}

SPLIT_OPTIONS = [
    {"key": "chest", "label": "Chest", "emoji": "\U0001f3cb\ufe0f"},
    {"key": "back", "label": "Back", "emoji": "\U0001f98d"},
    {"key": "legs", "label": "Legs", "emoji": "\U0001f9b5"},
    {"key": "shoulders", "label": "Shoulders", "emoji": "\U0001f3af"},
    {"key": "biceps", "label": "Biceps", "emoji": "\U0001f4aa"},
    {"key": "triceps", "label": "Triceps", "emoji": "\U0001f9be"},
    {"key": "core", "label": "Abs / Core", "emoji": "\U0001f525"},
    {"key": "cardio", "label": "Cardio", "emoji": "\U0001f3c3"},
    {"key": "rest", "label": "Rest Day", "emoji": "\U0001f634"},
]

SPLIT_OPTION_BY_KEY = {option["key"]: option for option in SPLIT_OPTIONS}

SKIPPED_KEY = "skipped"
SKIPPED_OPTION = {"key": SKIPPED_KEY, "label": "Skipped", "emoji": "\u23ed\ufe0f"}

WORKOUT_VARIATIONS = [
    {
        "category_key": "chest",
        "category_label": "Chest",
        "category_emoji": "\U0001f3cb\ufe0f",
        "variations": [
            {
                "name": "Flat Barbell Bench Press",
                "emoji": "\U0001f3cb\ufe0f",
                "tag": "Barbell • Compound",
                "image": "images/exercises/flat-barbell-bench-press.jpg",
            },
            {
                "name": "Incline Barbell Bench Press",
                "emoji": "\U0001f4d0",
                "tag": "Barbell • Upper Chest",
                "image": "images/exercises/incline-barbell-bench-press.jpg",
            },
            {
                "name": "Flat Dumbbell Press",
                "emoji": "\U0001f4aa",
                "tag": "Dumbbells • Mid Chest",
                "image": "images/exercises/flat-dumbbell-press.jpg",
            },
            {
                "name": "Incline Dumbbell Press",
                "emoji": "\u2b06\ufe0f",
                "tag": "Dumbbells • Upper Chest",
                "image": "images/exercises/incline-dumbbell-press.jpg",
            },
            {
                "name": "Decline Dumbbell Press",
                "emoji": "\u2b07\ufe0f",
                "tag": "Dumbbells • Lower Chest",
                "image": "images/exercises/decline-dumbbell-press.jpg",
            },
            {
                "name": "Cable Crossovers / Flys",
                "emoji": "\U0001f517",
                "tag": "Cable • Mid Chest",
                "image": "images/exercises/cable-crossovers-flys.jpg",
            },
            {
                "name": "Incline Cable Flys",
                "emoji": "\U0001f4c8",
                "tag": "Cable • Upper Chest",
                "image": "images/exercises/incline-cable-flys.jpg",
            },
            {
                "name": "Decline Cable Flys",
                "emoji": "\U0001f4c9",
                "tag": "Cable • Lower Chest",
                "image": "images/exercises/decline-cable-flys.jpg",
            },
            {
                "name": "Pec Deck Machine Fly",
                "emoji": "\U0001f98b",
                "tag": "Machine • Isolation",
                "image": "images/exercises/pec-deck-machine-fly.jpg",
            },
            {
                "name": "Weighted Chest Dips",
                "emoji": "\u26a1",
                "tag": "Bodyweight • Lower Chest",
                "image": "images/exercises/weighted-chest-dips.jpg",
                "optional_weight": True,
            },
            {
                "name": "Push-Ups",
                "emoji": "\U0001f4aa",
                "tag": "Bodyweight • Full Chest",
                "image": "images/exercises/push-ups.jpg",
                "tracking_mode": "bodyweight",
                "optional_weight": True,
            },
        ],
    },
    {
        "category_key": "back",
        "category_label": "Back",
        "category_emoji": "\U0001f98d",
        "variations": [
            {
                "name": "Pull-Ups",
                "emoji": "\U0001f9d7",
                "tag": "Bodyweight • Lats",
                "image": "images/exercises/pull-ups.jpg",
                "optional_weight": True,
            },
            {
                "name": "Wide-Grip Lat Pulldown",
                "emoji": "\u2b07\ufe0f",
                "tag": "Cable • Back Width",
                "image": "images/exercises/wide-grip-lat-pulldown.jpg",
            },
            {
                "name": "Barbell Bent-Over Row",
                "emoji": "\U0001f3cb\ufe0f",
                "tag": "Barbell • Thickness",
                "image": "images/exercises/barbell-bent-over-row.jpg",
            },
            {
                "name": "One-Arm Dumbbell Row",
                "emoji": "\U0001f4aa",
                "tag": "Dumbbells • Unilateral",
                "image": "images/exercises/one-arm-dumbbell-row.jpg",
            },
            {
                "name": "Seated Cable Row",
                "emoji": "\U0001f6a3",
                "tag": "Cable • Mid Back",
                "image": "images/exercises/seated-cable-row.jpg",
            },
            {
                "name": "T-Bar Row",
                "emoji": "\U0001f529",
                "tag": "Barbell • Mid Back",
                "image": "images/exercises/t-bar-row.jpg",
            },
            {
                "name": "Conventional Deadlift",
                "emoji": "\U0001f525",
                "tag": "Barbell • Posterior Chain",
                "image": "images/exercises/conventional-deadlift.jpg",
            },
            {
                "name": "Straight-Arm Pulldown",
                "emoji": "\U0001f517",
                "tag": "Cable • Lat Isolation",
                "image": "images/exercises/straight-arm-pulldown.jpg",
            },
        ],
    },
    {
        "category_key": "legs",
        "category_label": "Legs",
        "category_emoji": "\U0001f9b5",
        "variations": [
            {
                "name": "Barbell Back Squat",
                "emoji": "\U0001f3cb\ufe0f",
                "tag": "Barbell • Quads & Glutes",
                "image": "images/exercises/barbell-back-squat.jpg",
            },
            {
                "name": "Barbell Front Squat",
                "emoji": "\U0001f3af",
                "tag": "Barbell • Quads Focus",
                "image": "images/exercises/barbell-front-squat.jpg",
            },
            {
                "name": "Leg Press",
                "emoji": "\U0001f9be",
                "tag": "Machine • Heavy Compound",
                "image": "images/exercises/leg-press.jpg",
            },
            {
                "name": "Romanian Deadlift (RDL)",
                "emoji": "\U0001f525",
                "tag": "Barbell / DB • Hamstrings",
                "image": "images/exercises/romanian-deadlift-rdl.jpg",
            },
            {
                "name": "Bulgarian Split Squat",
                "emoji": "\u2696\ufe0f",
                "tag": "Dumbbells • Unilateral",
                "image": "images/exercises/bulgarian-split-squat.jpg",
            },
            {
                "name": "Walking Lunges",
                "emoji": "\U0001f6b6",
                "tag": "Dumbbells • Quads & Glutes",
                "image": "images/exercises/walking-lunges.jpg",
            },
            {
                "name": "Leg Extension",
                "emoji": "\u26a1",
                "tag": "Machine • Quads Isolation",
                "image": "images/exercises/leg-extension.jpg",
            },
            {
                "name": "Seated / Lying Leg Curl",
                "emoji": "\U0001f504",
                "tag": "Machine • Hamstrings",
                "image": "images/exercises/seated-lying-leg-curl.jpg",
            },
            {
                "name": "Standing Calf Raises",
                "emoji": "\U0001f9b6",
                "tag": "Machine • Calves",
                "image": "images/exercises/standing-calf-raises.jpg",
            },
        ],
    },
    {
        "category_key": "shoulders",
        "category_label": "Shoulders",
        "category_emoji": "\U0001f3af",
        "variations": [
            {
                "name": "Overhead Barbell Press",
                "emoji": "\U0001f3cb\ufe0f",
                "tag": "Barbell • Overall Delts",
                "image": "images/exercises/overhead-barbell-press.jpg",
            },
            {
                "name": "Seated Dumbbell Press",
                "emoji": "\U0001f4aa",
                "tag": "Dumbbells • Front & Side",
                "image": "images/exercises/seated-dumbbell-press.jpg",
            },
            {
                "name": "Arnold Dumbbell Press",
                "emoji": "\U0001f300",
                "tag": "Dumbbells • Full Delts",
                "image": "images/exercises/arnold-dumbbell-press.jpg",
            },
            {
                "name": "Dumbbell Lateral Raises",
                "emoji": "\U0001fabd",
                "tag": "Dumbbells • Side Delts",
                "image": "images/exercises/dumbbell-lateral-raises.jpg",
            },
            {
                "name": "Cable Lateral Raises",
                "emoji": "\U0001f517",
                "tag": "Cable • Constant Tension",
                "image": "images/exercises/cable-lateral-raises.jpg",
            },
            {
                "name": "Dumbbell Front Raises",
                "emoji": "\u2b06\ufe0f",
                "tag": "Dumbbells • Anterior Delts",
                "image": "images/exercises/dumbbell-front-raises.jpg",
            },
            {
                "name": "Cable Face Pulls",
                "emoji": "\U0001f3af",
                "tag": "Cable • Rear Delts",
                "image": "images/exercises/cable-face-pulls.jpg",
            },
            {"name": "Reverse Pec Deck Fly", "emoji": "\U0001f98b", "tag": "Machine • Rear Delts", "image": "images/exercises/reverse-pec-deck-fly.jpg"},
            {"name": "Barbell / Dumbbell Shrugs", "emoji": "\u26f0\ufe0f", "tag": "Upper Traps", "image": "images/exercises/barbell-dumbbell-shrugs.jpg"},
        ],
    },
    {
        "category_key": "biceps",
        "category_label": "Biceps",
        "category_emoji": "\U0001f4aa",
        "variations": [
            {"name": "Barbell Bicep Curl", "emoji": "\U0001f3cb\ufe0f", "tag": "Barbell • Overall Mass", "image": "images/exercises/barbell-bicep-curl.jpg"},
            {"name": "EZ-Bar Curl", "emoji": "\u3030\ufe0f", "tag": "EZ-Bar • Joint Friendly", "image": "images/exercises/ez-bar-curl.jpg"},
            {"name": "Alternating Dumbbell Curl", "emoji": "\U0001f4aa", "tag": "Dumbbells • Supination", "image": "images/exercises/alternating-dumbbell-curl.jpg"},
            {"name": "Dumbbell Hammer Curl", "emoji": "\U0001f528", "tag": "Dumbbells • Brachialis", "image": "images/exercises/dumbbell-hammer-curl.jpg"},
            {"name": "Incline Dumbbell Curl", "emoji": "\U0001f4d0", "tag": "Dumbbells • Long Head", "image": "images/exercises/incline-dumbbell-curl.jpg"},
            {"name": "Preacher Curl", "emoji": "\U0001f3af", "tag": "Bench / EZ • Short Head", "image": "images/exercises/preacher-curl.jpg"},
            {"name": "Concentration Curl", "emoji": "\U0001f50d", "tag": "Dumbbells • Peak Isolation", "image": "images/exercises/concentration-curl.jpg"},
            {"name": "Cable Rope / Bar Curl", "emoji": "\U0001f517", "tag": "Cable • Constant Tension", "image": "images/exercises/cable-rope-bar-curl.jpg"},
        ],
    },
    {
        "category_key": "triceps",
        "category_label": "Triceps",
        "category_emoji": "\U0001f9be",
        "variations": [
            {"name": "Cable Rope Pushdown", "emoji": "\U0001f517", "tag": "Cable • Lateral Head", "image": "images/exercises/cable-rope-pushdown.jpg"},
            {"name": "Straight-Bar Pushdown", "emoji": "\u2b07\ufe0f", "tag": "Cable • Overall Triceps", "image": "images/exercises/straight-bar-pushdown.jpg"},
            {"name": "Overhead Dumbbell Extension", "emoji": "\u2b06\ufe0f", "tag": "Dumbbells • Long Head", "image": "images/exercises/overhead-dumbbell-extension.jpg"},
            {"name": "Overhead Cable Rope Extension", "emoji": "\U0001f4c8", "tag": "Cable • Long Head Stretch", "image": "images/exercises/overhead-cable-rope-extension.jpg"},
            {"name": "EZ-Bar Skull Crushers", "emoji": "\U0001f480", "tag": "EZ-Bar • Medial & Long", "image": "images/exercises/ez-bar-skull-crushers.jpg"},
            {"name": "Close-Grip Bench Press", "emoji": "\U0001f3cb\ufe0f", "tag": "Barbell • Heavy Compound", "image": "images/exercises/close-grip-bench-press.jpg"},
            {"name": "Tricep Dips", "emoji": "\u26a1", "tag": "Bodyweight • Overall", "image": "images/exercises/tricep-dips.jpg", "optional_weight": True},
            {"name": "Dumbbell Tricep Kickbacks", "emoji": "\U0001f525", "tag": "Dumbbells • Isolation", "image": "images/exercises/dumbbell-tricep-kickbacks.jpg"},
        ],
    },
    {
        "category_key": "core",
        "category_label": "Abs / Core",
        "category_emoji": "\U0001f525",
        "variations": [
            {"name": "Hanging Leg Raises", "emoji": "\U0001f9d7", "tag": "Bodyweight • Lower Abs", "image": "images/exercises/hanging-leg-raises.jpg", "tracking_mode": "bodyweight"},
            {"name": "Cable Rope Crunches", "emoji": "\U0001f517", "tag": "Cable • Weighted Abs", "image": "images/exercises/cable-rope-crunches.jpg"},
            {"name": "Decline Weighted Sit-Ups", "emoji": "\U0001f4d0", "tag": "Bench • Upper Abs", "image": "images/exercises/decline-weighted-sit-ups.jpg", "optional_weight": True},
            {"name": "Weighted Plank", "emoji": "\U0001f9f1", "tag": "Isometric • Deep Core", "image": "images/exercises/weighted-plank.jpg", "optional_weight": True},
            {"name": "Russian Twists", "emoji": "\U0001f300", "tag": "Plate / DB • Obliques", "image": "images/exercises/russian-twists.jpg", "tracking_mode": "bodyweight", "optional_weight": True},
            {"name": "Ab Wheel Rollouts", "emoji": "\u2699\ufe0f", "tag": "Wheel • Full Core", "image": "images/exercises/ab-wheel-rollouts.jpg", "tracking_mode": "bodyweight"},
        ],
    },
    {
        "category_key": "cardio",
        "category_label": "Cardio",
        "category_emoji": "\U0001f3c3",
        "variations": [
            {"name": "Incline Treadmill Walk", "emoji": "\U0001f6b6", "tag": "Treadmill • Low Impact", "image": "images/exercises/incline-treadmill-walk.jpg", "tracking_mode": "cardio"},
            {"name": "Treadmill HIIT Sprints", "emoji": "\U0001f3c3", "tag": "Treadmill • Conditioning", "image": "images/exercises/treadmill-hiit-sprints.jpg", "tracking_mode": "cardio"},
            {"name": "Stationary Spin Bike", "emoji": "\U0001f6b4", "tag": "Cycling • Endurance", "image": "images/exercises/stationary-spin-bike.jpg", "tracking_mode": "cardio"},
            {"name": "StairMaster Step Mill", "emoji": "\U0001fa9c", "tag": "Stairs • Legs & Cardio", "image": "images/exercises/stairmaster-step-mill.jpg", "tracking_mode": "cardio"},
            {"name": "Rowing Machine", "emoji": "\U0001f6a3", "tag": "Ergometer • Full Body", "image": "images/exercises/rowing-machine.jpg", "tracking_mode": "cardio"},
            {"name": "Jump Rope", "emoji": "\u26a1", "tag": "Conditioning • Agility", "image": "images/exercises/jump-rope.jpg", "tracking_mode": "cardio"},
        ],
    },
]

VARIATION_LOOKUP = {
    (category["category_key"], item["name"]): {
        "category_label": category["category_label"],
        "category_emoji": category["category_emoji"],
        "emoji": item["emoji"],
        "tag": item["tag"],
        "image": item.get("image", ""),
        "tracking_mode": item.get("tracking_mode", "weighted"),
        "optional_weight": bool(item.get("optional_weight", False)),
    }
    for category in WORKOUT_VARIATIONS
    for item in category["variations"]
}
