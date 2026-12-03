# travel-leads

A small pipeline that builds a B2B lead list of travel agencies and lodging businesses in a city, using the Google Places API (New). It scans an area, segments businesses by rating, review volume and price level, pulls their phone number and website, and looks for a public contact email on the business's own site.

I built it for prospecting in Da Nang's tourism market. The defaults point at Da Nang, but any city works.

## How it works

```
discover  ──►  segment  ──►  enrich  ──►  emails  ──►  export (CSV)
Nearby Search   rules, no      Place         own website
grid scan       API calls      Details       + contact page
```

1. **discover**: Nearby Search returns at most 20 results per call, so the area is covered with a grid of overlapping circles. Places that aren't `OPERATIONAL` are dropped. Cells that return the full 20 are reported, since that usually means some places were cut off and the grid should be denser there.
2. **segment**: each place gets zero or more labels (see below). Places with no label are left out of later stages, which keeps the paid calls for the leads that matter.
3. **enrich**: Place Details for phone, website and Google Maps link.
4. **emails**: fetches the business's own homepage and, if needed, one or two contact or "liên hệ" pages. Links to OTAs (Booking, Agoda, Traveloka...) and social media are not scraped. Instead they are recorded as `online_presence = platform only`, which is a useful sales signal in itself.
5. **export**: one CSV with segments, contact details and online presence.

Every stage caches by `place_id` in `data/` and saves as it goes. If a run stops (quota, network, Ctrl+C), the next run picks up where it left off. Segments are recomputed from the cached scan each time, so tuning the rules costs no API calls.

### Segments

| Label | Rule |
|---|---|
| `chain (n locations)` | same brand name appears ≥ 2 times after normalising (accents, "hotel", "khách sạn", "travel"... removed) |
| `upscale` / `mid-range` | price level ≥ 3 / = 2 |
| `well rated, low visibility` | rating ≥ 4.0, 1–99 reviews |
| `well rated, room to scale reach` | rating ≥ 4.0, 100–300 reviews |
| `average rating, reputation work` | rating 3.6–3.9, > 30 reviews |
| `no reviews yet` | 0 reviews |

Thresholds are constants at the top of `src/travel_leads/segmentation.py`.

## Setup

```bash
git clone https://github.com/<your-username>/travel-leads.git
cd travel-leads
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env   # then add your API key
```

The key needs **Places API (New)** enabled. Restrict it to that API and set a daily quota cap in Google Cloud Console before running anything.

## Usage

```bash
# 1. scan (presets exist for travel_agency and lodging)
travel-leads discover --type travel_agency
travel-leads discover --type lodging --grid-size 7

# 2-4. enrich, find emails, write data/exports/leads_<timestamp>.csv
travel-leads run

# or one stage at a time
travel-leads enrich
travel-leads emails
travel-leads export --only-enriched
```

Other centre points: `--center-lat 10.7769 --center-lng 106.7009` (Ho Chi Minh City), etc. `python -m travel_leads ...` works without installing the script.

`notebooks/walkthrough.ipynb` runs the same steps interactively so the intermediate tables can be inspected.

## Cost

Billing depends on which fields are requested. `rating`, `userRatingCount`, `priceLevel`, `nationalPhoneNumber` and `websiteUri` all belong to the **Enterprise** SKU, for both Nearby Search and Place Details, and Enterprise has a smaller monthly free allowance than Essentials or Pro. Check the current numbers on the [pricing page](https://developers.google.com/maps/billing-and-pricing/pricing) before a large scan.

Rough budget: a discover run costs `grid_size²` calls, and enrich costs one call per shortlisted place. Each is made only once thanks to the cache.

## Tests

```bash
pytest
```

The tests cover grid geometry, name normalisation, segmentation rules, OTA/social domain matching, email extraction, API error handling and resume behaviour. They use fake HTTP responses and need no API key.

## Project layout

```
src/travel_leads/
  places_client.py   API wrapper, field masks, error and retry handling
  discovery.py       grid scan (stage 1)
  segmentation.py    name normalisation, chain detection, labels
  enrichment.py      Place Details (stage 2)
  email_scraper.py   website email lookup (stage 3)
  export.py          CSV output
  cli.py             command line interface
notebooks/walkthrough.ipynb
tests/
```

## Notes on responsible use

- Google Maps Platform terms limit how long Places content may be stored. Only `place_id` can be kept indefinitely. Treat `data/` as a working cache, refresh it, and don't redistribute it. It is git-ignored for this reason.
- The email step reads only addresses that businesses list publicly on their own sites, and makes about one request per second. It does not check `robots.txt` itself. Honour opt-outs, and follow local rules on marketing email and personal data (in Vietnam, Decree 13/2023/ND-CP).

## License

MIT
