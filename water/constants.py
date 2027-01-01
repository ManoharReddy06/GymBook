"""Container presets for the Water Tracker page."""

WATER_CONTAINERS = [
    {
        "key": "50ml",
        "amount_ml": 50,
        "label": "50 ml Container",
        "short_label": "50 ml",
        "subtitle": "Small sip / shot cup",
        "image": "images/water/water-50ml.svg",
    },
    {
        "key": "100ml",
        "amount_ml": 100,
        "label": "100 ml Glass",
        "short_label": "100 ml",
        "subtitle": "Small drinking glass",
        "image": "images/water/water-100ml.svg",
    },
    {
        "key": "200ml",
        "amount_ml": 200,
        "label": "200 ml Glass",
        "short_label": "200 ml",
        "subtitle": "Standard water glass",
        "image": "images/water/water-200ml.svg",
    },
    {
        "key": "250ml",
        "amount_ml": 250,
        "label": "250 ml Mug",
        "short_label": "250 ml",
        "subtitle": "Tall glass or mug",
        "image": "images/water/water-250ml.svg",
    },
    {
        "key": "500ml",
        "amount_ml": 500,
        "label": "500 ml Bottle",
        "short_label": "500 ml",
        "subtitle": "Half-liter bottle",
        "image": "images/water/water-500ml.svg",
    },
    {
        "key": "750ml",
        "amount_ml": 750,
        "label": "750 ml Sipper",
        "short_label": "750 ml",
        "subtitle": "Gym shaker / sipper",
        "image": "images/water/water-750ml.svg",
    },
    {
        "key": "1000ml",
        "amount_ml": 1000,
        "label": "1 L Bottle",
        "short_label": "1 L",
        "subtitle": "1 liter water bottle",
        "image": "images/water/water-1000ml.svg",
    },
    {
        "key": "1500ml",
        "amount_ml": 1500,
        "label": "1.5 L Bottle",
        "short_label": "1.5 L",
        "subtitle": "Large water bottle",
        "image": "images/water/water-1500ml.svg",
    },
    {
        "key": "2000ml",
        "amount_ml": 2000,
        "label": "2 L Jug",
        "short_label": "2 L",
        "subtitle": "Large gym gallon jug",
        "image": "images/water/water-2000ml.svg",
    },
]

WATER_CONTAINER_BY_KEY = {item["key"]: item for item in WATER_CONTAINERS}
