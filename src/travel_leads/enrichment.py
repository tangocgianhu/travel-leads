"""Stage 2: fetch phone / website / Maps link for shortlisted places.

Details are cached by place_id in their own file, separate from the labels.
Labels are recomputed from the latest scan every run, so re-segmenting never
costs an API call.
"""

import datetime as dt
import time

from .places_client import PlacesAPIError, QuotaExceeded
from .storage import load_json, save_json


def run_enrichment(client, shortlist, paths, sleep=0.2, save_every=10, log=print):
    cache = load_json(paths.details, default={})
    todo = [p for p in shortlist if p["place_id"] not in cache]
    log(f"[enrich] shortlist={len(shortlist)} cached={len(shortlist) - len(todo)} to_fetch={len(todo)}")

    fetched = failed = 0
    try:
        for i, p in enumerate(todo, 1):
            try:
                res = client.get_details(p["place_id"])
            except QuotaExceeded:
                log("[enrich] quota exhausted, progress saved.")
                break
            except PlacesAPIError as exc:
                # NOT_FOUND etc. affect one place only; key/permission errors
                # would fail on the first call anyway, so stop on those.
                if "PERMISSION_DENIED" in str(exc) or "UNAUTHENTICATED" in str(exc):
                    raise
                log(f"  {p['name'][:40]}: {exc}")
                failed += 1
                continue

            cache[p["place_id"]] = {
                "phone": res.get("nationalPhoneNumber", ""),
                "website": res.get("websiteUri", ""),
                "maps_url": res.get("googleMapsUri", ""),
                "fetched_at": dt.date.today().isoformat(),
            }
            fetched += 1
            if i % save_every == 0:
                save_json(paths.details, cache)
            time.sleep(sleep)
    except KeyboardInterrupt:
        log("[enrich] interrupted, progress saved.")
    finally:
        save_json(paths.details, cache)

    log(f"[enrich] fetched={fetched} failed={failed}")
    return cache
