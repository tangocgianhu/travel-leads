from types import SimpleNamespace

import pytest

from travel_leads.config import Paths, ScanConfig
from travel_leads.discovery import grid_points, run_discovery
from travel_leads.email_scraper import extract_emails, find_contact_pages, is_platform_url
from travel_leads.export import build_table
from travel_leads.places_client import PlacesAPIError, PlacesClient, QuotaExceeded, parse_place
from travel_leads.segmentation import build_shortlist, label_place, normalize_name


# --- grid -------------------------------------------------------------------

@pytest.mark.parametrize("size", [1, 2, 3, 4, 5])
def test_grid_is_symmetric(size):
    pts = grid_points(10.0, 100.0, size, 0.01)
    assert len(pts) == size * size
    lats = sorted({p[0] for p in pts})
    assert lats[0] - 10.0 == pytest.approx(-(lats[-1] - 10.0))


# --- segmentation -------------------------------------------------------------

def test_normalize_name_handles_vietnamese_and_generic_words():
    assert normalize_name("Khách sạn Đà Lạt Xanh") == "da lat xanh"
    assert normalize_name("Đà Lạt Xanh Hotel") == "da lat xanh"
    assert normalize_name("Vietravel - Chi nhánh Đà Nẵng") == "vietravel"


def test_labels():
    no_chain = {}
    assert label_place({"name": "a", "rating": 4.5, "reviews": 50}, no_chain) == ["well rated, low visibility"]
    assert label_place({"name": "a", "rating": 4.2, "reviews": 200}, no_chain) == ["well rated, room to scale reach"]
    assert label_place({"name": "a", "rating": 3.8, "reviews": 40}, no_chain) == ["average rating, reputation work"]
    assert label_place({"name": "a", "rating": None, "reviews": 0}, no_chain) == ["no reviews yet"]
    assert label_place({"name": "a", "rating": 4.5, "reviews": 900}, no_chain) == []
    assert "upscale" in label_place({"name": "a", "rating": 4.5, "reviews": 900, "price_level": 4}, no_chain)


def test_chain_detection():
    places = [
        {"place_id": "1", "name": "Hotel Sunrise", "rating": 4.9, "reviews": 999},
        {"place_id": "2", "name": "Sunrise Hotel", "rating": 4.9, "reviews": 999},
        {"place_id": "3", "name": "Moonlight", "rating": 4.9, "reviews": 999},
    ]
    ids = {p["place_id"]: p["segments"] for p in build_shortlist(places)}
    assert ids == {"1": "chain (2 locations)", "2": "chain (2 locations)"}


# --- email helpers -------------------------------------------------------------

def test_platform_detection_uses_domain_not_substring():
    assert is_platform_url("https://www.facebook.com/somehotel")
    assert is_platform_url("https://x.com/abc")
    assert is_platform_url("m.facebook.com/abc")
    assert not is_platform_url("https://phoenixhotel.com")  # contains "x.com"
    assert not is_platform_url("https://myfb.com.vn")


def test_extract_emails_filters_junk():
    html = """
    <a href="mailto:Sales@Hotel.vn">Sales@Hotel.vn</a>
    <img src="logo@2x.png"> abc@sentry.io info&#64;hotel.vn
    contact@example.com
    """
    assert extract_emails(html) == {"sales@hotel.vn", "info@hotel.vn"}


def test_contact_pages_stay_on_same_site():
    html = '<a href="/lien-he">x</a><a href="https://other.com/contact">y</a>'
    assert find_contact_pages(html, "https://hotel.vn/") == ["https://hotel.vn/lien-he"]


# --- API client ----------------------------------------------------------------

class FakeResponse:
    def __init__(self, body, status=200):
        self.body, self.status_code = body, status

    def json(self):
        return self.body


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)

    def request(self, *a, **kw):
        return self.responses.pop(0)


def test_client_maps_errors():
    quota = FakeResponse({"error": {"status": "RESOURCE_EXHAUSTED", "message": "x"}}, 429)
    with pytest.raises(QuotaExceeded):
        PlacesClient("k", FakeSession([quota])).get_details("p")

    denied = FakeResponse({"error": {"status": "PERMISSION_DENIED", "message": "bad key"}}, 403)
    with pytest.raises(PlacesAPIError):
        PlacesClient("k", FakeSession([denied])).get_details("p")


def test_parse_place():
    rec = parse_place({
        "id": "abc", "displayName": {"text": "X"}, "priceLevel": "PRICE_LEVEL_EXPENSIVE",
        "location": {"latitude": 1.0, "longitude": 2.0}, "userRatingCount": 5,
    })
    assert rec["price_level"] == 3 and rec["rating"] is None and rec["reviews"] == 5


# --- discovery with resume -------------------------------------------------------

class FakeClient:
    def __init__(self, fail_after=None):
        self.calls = 0
        self.fail_after = fail_after

    def search_nearby(self, lat, lng, radius, place_type):
        if self.fail_after is not None and self.calls >= self.fail_after:
            raise QuotaExceeded("out")
        self.calls += 1
        return [
            {"id": f"{lat},{lng}", "displayName": {"text": "A"}, "businessStatus": "OPERATIONAL"},
            {"id": "shared", "displayName": {"text": "B"}},
            {"id": f"closed{lat}{lng}", "businessStatus": "CLOSED_PERMANENTLY"},
        ]


def test_discovery_resumes_after_quota(tmp_path):
    paths = Paths(tmp_path)
    cfg = ScanConfig(grid_size=3)
    log = lambda *_: None

    first = FakeClient(fail_after=4)
    places = run_discovery(first, cfg, paths, sleep=0, log=log)
    assert first.calls == 4
    assert len(places) == 5  # 4 cell-specific + 1 shared

    second = FakeClient()
    places = run_discovery(second, cfg, paths, sleep=0, log=log)
    assert second.calls == 5  # only the remaining cells
    assert len(places) == 10
    assert not any(p["place_id"].startswith("closed") for p in places)

    # changing the radius means the cells are rescanned
    third = FakeClient()
    run_discovery(third, ScanConfig(grid_size=3, radius=500), paths, sleep=0, log=log)
    assert third.calls == 9


def test_export_table():
    leads = [{"place_id": "1", "name": "A", "rating": 4.5, "reviews": 10, "segments": "x"}]
    details = {"1": {"phone": "0236", "website": "https://www.booking.com/a"}}
    emails = {"1": {"emails": ["a@b.vn"]}}
    row = build_table(leads, details, emails).iloc[0]
    assert row["online_presence"] == "platform only (OTA / social)"
    assert row["emails"] == "a@b.vn"
