"""Command line entry point.

    python -m travel_leads discover --type lodging --preset lodging
    python -m travel_leads enrich
    python -m travel_leads emails
    python -m travel_leads export
    python -m travel_leads run          # enrich + emails + export
"""

import argparse
from pathlib import Path

from .config import PRESETS, Paths, ScanConfig, get_api_key
from .discovery import run_discovery
from .email_scraper import run_email_scan
from .enrichment import run_enrichment
from .export import build_table, write_csv
from .places_client import PlacesClient
from .segmentation import build_shortlist
from .storage import load_json


def _scan_config(args):
    cfg = ScanConfig(place_type=args.type)
    preset = PRESETS.get(args.preset or args.type)
    if preset:
        for k, v in preset.items():
            setattr(cfg, k, v)
    for field in ("center_lat", "center_lng", "grid_size", "step", "radius"):
        value = getattr(args, field)
        if value is not None:
            setattr(cfg, field, value)
    return cfg


def _shortlist(paths):
    places = load_json(paths.places, default=[])
    if not places:
        raise SystemExit(f"No places found in {paths.places}. Run `discover` first.")
    return build_shortlist(places)


def cmd_discover(args, paths):
    cfg = _scan_config(args)
    places = run_discovery(PlacesClient(get_api_key()), cfg, paths)
    print("saved:", write_csv(build_table(places), paths.data_dir / "exports", "places_raw"))


def cmd_enrich(args, paths):
    run_enrichment(PlacesClient(get_api_key()), _shortlist(paths), paths)


def cmd_emails(args, paths):
    leads = _shortlist(paths)
    details = load_json(paths.details, default={})
    run_email_scan(leads, details, paths, retry_errors=not args.no_retry)


def cmd_export(args, paths):
    leads = _shortlist(paths)
    df = build_table(
        leads,
        load_json(paths.details, default={}),
        load_json(paths.emails, default={}),
    )
    if args.only_enriched:
        df = df[df["phone"].ne("") | df["website"].ne("")]
    path = write_csv(df, paths.data_dir / "exports", "leads")
    print(f"saved: {path} ({len(df)} rows)")


def cmd_run(args, paths):
    cmd_enrich(args, paths)
    cmd_emails(args, paths)
    cmd_export(args, paths)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="travel_leads")
    parser.add_argument("--data-dir", help="where JSON caches and CSV exports go (default: data/)")
    sub = parser.add_subparsers(dest="command", required=True)

    d = sub.add_parser("discover", help="stage 1: grid scan with Nearby Search")
    d.add_argument("--type", default="travel_agency", help="Places primary type, e.g. lodging, hotel")
    d.add_argument("--preset", choices=sorted(PRESETS), help="grid preset (defaults to --type if one exists)")
    d.add_argument("--center-lat", type=float)
    d.add_argument("--center-lng", type=float)
    d.add_argument("--grid-size", type=int)
    d.add_argument("--step", type=float, help="grid step in degrees")
    d.add_argument("--radius", type=float, help="search radius in metres")
    d.set_defaults(func=cmd_discover)

    sub.add_parser("enrich", help="stage 2: phone, website, Maps link").set_defaults(func=cmd_enrich)

    e = sub.add_parser("emails", help="stage 3: emails from business websites")
    e.add_argument("--no-retry", action="store_true", help="do not retry sites that errored before")
    e.set_defaults(func=cmd_emails)

    for name, func, help_ in (("export", cmd_export, "write the lead CSV"),
                              ("run", cmd_run, "enrich + emails + export")):
        p = sub.add_parser(name, help=help_)
        p.add_argument("--only-enriched", action="store_true", help="drop leads without phone/website")
        p.add_argument("--no-retry", action="store_true", help=argparse.SUPPRESS)
        p.set_defaults(func=func)

    args = parser.parse_args(argv)
    paths = Paths(Path(args.data_dir)) if args.data_dir else Paths()
    args.func(args, paths)


if __name__ == "__main__":
    main()
