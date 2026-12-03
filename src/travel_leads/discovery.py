"""Stage 1: sweep a grid of circles with Nearby Search and collect places."""

import time

from .places_client import MAX_RESULTS, QuotaExceeded, parse_place
from .storage import load_json, save_json


def grid_points(center_lat, center_lng, size, step):
    """Return size x size points centred on (center_lat, center_lng).

    Works for odd and even sizes; an even grid is offset by half a step so it
    stays symmetric around the centre.
    """
    offsets = [i - (size - 1) / 2 for i in range(size)]
    return [
        (round(center_lat + dy * step, 5), round(center_lng + dx * step, 5))
        for dy in offsets
        for dx in offsets
    ]


def run_discovery(client, cfg, paths, sleep=0.5, log=print):
    places = load_json(paths.places, default=[])
    seen = {p["place_id"] for p in places}

    history_path = paths.scan_history(cfg.place_type)
    # A cell is identified by its centre *and* radius, so changing the radius
    # triggers a rescan instead of silently skipping.
    history = {tuple(h) for h in load_json(history_path, default=[])}

    points = grid_points(cfg.center_lat, cfg.center_lng, cfg.grid_size, cfg.step)
    todo = [(lat, lng) for lat, lng in points if (lat, lng, cfg.radius) not in history]
    log(
        f"[discover] type={cfg.place_type} cells={len(points)} "
        f"already_scanned={len(points) - len(todo)} places_in_store={len(places)}"
    )

    added = closed = 0
    saturated = []
    try:
        for lat, lng in todo:
            results = client.search_nearby(lat, lng, cfg.radius, cfg.place_type)

            new_here = 0
            for raw in results:
                status = raw.get("businessStatus")
                if status and status != "OPERATIONAL":
                    closed += 1
                    continue
                rec = parse_place(raw)
                if rec["place_id"] and rec["place_id"] not in seen:
                    places.append(rec)
                    seen.add(rec["place_id"])
                    new_here += 1
            added += new_here

            if len(results) >= MAX_RESULTS:
                saturated.append((lat, lng))

            history.add((lat, lng, cfg.radius))
            save_json(paths.places, places)
            save_json(history_path, sorted(history))
            log(f"  ({lat}, {lng}): {len(results)} results, {new_here} new")
            time.sleep(sleep)
    except QuotaExceeded:
        log("[discover] quota exhausted, progress saved. Re-run later to continue.")
    except KeyboardInterrupt:
        log("[discover] interrupted, progress saved.")
    finally:
        save_json(paths.places, places)
        save_json(history_path, sorted(history))

    log(f"[discover] added {added} places, skipped {closed} not operational")
    if saturated:
        log(
            f"[discover] {len(saturated)} cell(s) hit the {MAX_RESULTS}-result cap, "
            "so some places were probably missed. Use a smaller radius/step there: "
            f"{saturated}"
        )
    return places
