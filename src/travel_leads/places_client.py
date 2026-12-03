"""Thin wrapper around the Places API (New) endpoints used by this project."""

import time

import requests

BASE_URL = "https://places.googleapis.com/v1"

# Note on billing: rating, userRatingCount, priceLevel, nationalPhoneNumber and
# websiteUri all fall under the *Enterprise* SKU for both Nearby Search and
# Place Details, so every call below is billed at that tier.
NEARBY_FIELDS = [
    "places.id",
    "places.displayName",
    "places.formattedAddress",
    "places.location",
    "places.primaryType",
    "places.businessStatus",
    "places.rating",
    "places.userRatingCount",
    "places.priceLevel",
]
DETAIL_FIELDS = ["nationalPhoneNumber", "websiteUri", "googleMapsUri"]

MAX_RESULTS = 20  # hard limit of searchNearby

PRICE_LEVELS = {
    "PRICE_LEVEL_FREE": 0,
    "PRICE_LEVEL_INEXPENSIVE": 1,
    "PRICE_LEVEL_MODERATE": 2,
    "PRICE_LEVEL_EXPENSIVE": 3,
    "PRICE_LEVEL_VERY_EXPENSIVE": 4,
}


class PlacesAPIError(Exception):
    """Non-recoverable API error (bad key, API disabled, bad request...)."""


class QuotaExceeded(PlacesAPIError):
    pass


class PlacesClient:
    def __init__(self, api_key, session=None, timeout=12, retries=3):
        self.api_key = api_key
        self.session = session or requests.Session()
        self.timeout = timeout
        self.retries = retries

    def _request(self, method, url, fields, **kwargs):
        headers = {
            "X-Goog-Api-Key": self.api_key,
            "X-Goog-FieldMask": ",".join(fields),
        }
        last_exc = None
        for attempt in range(self.retries):
            try:
                resp = self.session.request(
                    method, url, headers=headers, timeout=self.timeout, **kwargs
                )
            except requests.RequestException as exc:
                last_exc = exc
                time.sleep(2**attempt)
                continue

            if resp.status_code >= 500:
                last_exc = PlacesAPIError(f"HTTP {resp.status_code}")
                time.sleep(2**attempt)
                continue

            try:
                body = resp.json()
            except ValueError:
                raise PlacesAPIError(f"Non-JSON response (HTTP {resp.status_code})")

            if "error" in body:
                status = body["error"].get("status", "")
                message = body["error"].get("message", "")
                if status == "RESOURCE_EXHAUSTED":
                    raise QuotaExceeded(message)
                raise PlacesAPIError(f"{status}: {message}")
            return body

        raise PlacesAPIError(f"Request failed after {self.retries} attempts: {last_exc}")

    def search_nearby(self, lat, lng, radius, place_type):
        payload = {
            "includedTypes": [place_type],
            "maxResultCount": MAX_RESULTS,
            "locationRestriction": {
                "circle": {
                    "center": {"latitude": lat, "longitude": lng},
                    "radius": float(radius),
                }
            },
        }
        body = self._request(
            "POST", f"{BASE_URL}/places:searchNearby", NEARBY_FIELDS, json=payload
        )
        return body.get("places", [])

    def get_details(self, place_id):
        return self._request("GET", f"{BASE_URL}/places/{place_id}", DETAIL_FIELDS)


def parse_place(raw):
    """Flatten a searchNearby result into the record we store."""
    loc = raw.get("location", {})
    return {
        "place_id": raw.get("id"),
        "name": raw.get("displayName", {}).get("text", ""),
        "primary_type": raw.get("primaryType", ""),
        "address": raw.get("formattedAddress", ""),
        "lat": loc.get("latitude"),
        "lng": loc.get("longitude"),
        "rating": raw.get("rating"),  # None when the place has no rating yet
        "reviews": raw.get("userRatingCount", 0),
        "price_level": PRICE_LEVELS.get(raw.get("priceLevel")),
        "business_status": raw.get("businessStatus", ""),
    }
