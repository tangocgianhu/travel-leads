"""Rule-based lead segmentation from rating, review count and price level."""

import re
import unicodedata
from collections import Counter

# Generic words removed before comparing names, so "Hotel ABC" and
# "ABC Hotel" are treated as the same brand.
GENERIC_WORDS = [
    "hotel", "khach san", "nha nghi", "resort", "homestay", "hostel", "motel",
    "villa", "apartment", "apartments", "boutique", "travel", "tour", "tours",
    "du lich", "lu hanh", "cong ty", "company", "co ltd", "tnhh", "jsc",
    "branch", "chi nhanh", "da nang",
]
_GENERIC_RE = re.compile(r"\b(" + "|".join(map(re.escape, GENERIC_WORDS)) + r")\b")

HIGH_RATING = 4.0
MID_RATING = 3.6
FEW_REVIEWS = 100
MANY_REVIEWS = 300
MIN_REVIEWS_FOR_MID = 30


def strip_accents(text):
    text = text.replace("đ", "d").replace("Đ", "D")
    text = unicodedata.normalize("NFD", text)
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def normalize_name(name):
    if not name:
        return ""
    name = strip_accents(name.lower()).replace("-", " ")
    name = re.sub(r"[^\w\s]", " ", name)
    name = _GENERIC_RE.sub(" ", name)
    return " ".join(name.split())


def chain_counts(places):
    names = (normalize_name(p.get("name")) for p in places)
    return Counter(n for n in names if n)


def label_place(place, chains):
    """Return a list of segment labels for one place (empty = not a lead)."""
    labels = []
    rating = place.get("rating")
    reviews = place.get("reviews") or 0
    price = place.get("price_level")

    n = chains.get(normalize_name(place.get("name")), 0)
    if n >= 2:
        labels.append(f"chain ({n} locations)")

    if price is not None and price >= 3:
        labels.append("upscale")
    elif price == 2:
        labels.append("mid-range")

    if reviews == 0:
        labels.append("no reviews yet")
    elif rating is not None:
        if rating >= HIGH_RATING and reviews < FEW_REVIEWS:
            labels.append("well rated, low visibility")
        elif rating >= HIGH_RATING and reviews <= MANY_REVIEWS:
            labels.append("well rated, room to scale reach")
        elif MID_RATING <= rating < HIGH_RATING and reviews > MIN_REVIEWS_FOR_MID:
            labels.append("average rating, reputation work")

    return labels


def build_shortlist(places):
    chains = chain_counts(places)
    shortlist = []
    for p in places:
        labels = label_place(p, chains)
        if labels:
            shortlist.append({**p, "segments": "; ".join(labels)})
    return shortlist
