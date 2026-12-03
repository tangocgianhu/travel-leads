import os
from dataclasses import dataclass
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # python-dotenv is optional
    pass


@dataclass
class ScanConfig:
    place_type: str = "travel_agency"
    center_lat: float = 16.0615  # Dragon Bridge, Da Nang
    center_lng: float = 108.2276
    grid_size: int = 3
    step: float = 0.03  # degrees, ~3.3 km
    radius: float = 3000.0  # metres, API max is 50,000


# Suggested presets. Sparse categories need few, wide circles; dense ones
# need many small circles because Nearby Search returns at most 20 places.
PRESETS = {
    "travel_agency": dict(grid_size=3, step=0.03, radius=3000),
    "lodging": dict(grid_size=5, step=0.006, radius=700),
}


@dataclass
class Paths:
    data_dir: Path = Path(os.getenv("DATA_DIR", "data"))

    @property
    def places(self):
        return self.data_dir / "places.json"

    @property
    def details(self):
        return self.data_dir / "details.json"

    @property
    def emails(self):
        return self.data_dir / "emails.json"

    def scan_history(self, place_type):
        return self.data_dir / f"scan_history_{place_type}.json"


def get_api_key():
    key = os.getenv("GOOGLE_PLACES_API_KEY", "").strip()
    if not key:
        raise SystemExit(
            "GOOGLE_PLACES_API_KEY is not set. Copy .env.example to .env and add your key."
        )
    return key
