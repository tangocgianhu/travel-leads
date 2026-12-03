"""Stage 3: look for public contact emails on each business's own website."""

import datetime as dt
import html
import re
import time
from urllib.parse import urljoin, urlparse

import requests

from .storage import load_json, save_json

# Third-party platforms: a link here is not the business's own site.
PLATFORM_DOMAINS = {
    "facebook.com", "fb.com", "m.me", "instagram.com", "tiktok.com", "youtube.com",
    "twitter.com", "x.com", "linkedin.com", "zalo.me", "linktr.ee",
    "agoda.com", "booking.com", "traveloka.com", "expedia.com", "tripadvisor.com",
    "tripadvisor.com.vn", "airbnb.com", "hotels.com", "trip.com", "klook.com",
    "vntrip.vn", "mytour.vn", "ivivu.com", "chotot.com", "shopee.vn",
    "google.com", "business.site", "sites.google.com",
}

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
CONTACT_LINK_RE = re.compile(
    r'href=["\']([^"\']*(?:contact|lien-he|lienhe|lien_he|about)[^"\']*)["\']', re.I
)
ASSET_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".js", ".css", ".woff", ".woff2", ".ttf")
JUNK_PARTS = ("sentry", "wixpress", "example.", "domain.com", "yoursite", "yourdomain", "email.com", "@2x")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
}


def hostname(url):
    if not url:
        return ""
    if "://" not in url:
        url = "https://" + url
    return (urlparse(url).hostname or "").lower().removeprefix("www.")


def is_platform_url(url):
    host = hostname(url)
    return any(host == d or host.endswith("." + d) for d in PLATFORM_DOMAINS)


def extract_emails(text):
    text = html.unescape(text)
    found = set()
    for e in EMAIL_RE.findall(text):
        e = e.lower().strip(".")
        if e.endswith(ASSET_SUFFIXES) or any(j in e for j in JUNK_PARTS):
            continue
        found.add(e)
    return found


def find_contact_pages(page_html, base_url, limit=2):
    base_host = hostname(base_url)
    pages = []
    for href in CONTACT_LINK_RE.findall(page_html):
        url = urljoin(base_url, href)
        if hostname(url) == base_host and url not in pages:
            pages.append(url)
        if len(pages) >= limit:
            break
    return pages


def scrape_site(url, session=None, timeout=8):
    """Return (emails, status). Status is one of:
    NO_URL, PLATFORM, FOUND, NOT_FOUND, ERROR."""
    if not url or not url.strip():
        return [], "NO_URL"
    if is_platform_url(url):
        return [], "PLATFORM"
    if "://" not in url:
        url = "https://" + url

    session = session or requests.Session()
    try:
        resp = session.get(url, headers=HEADERS, timeout=timeout)
        resp.raise_for_status()
    except requests.RequestException:
        return [], "ERROR"

    emails = extract_emails(resp.text)
    if not emails:
        for page in find_contact_pages(resp.text, resp.url):
            try:
                r = session.get(page, headers=HEADERS, timeout=timeout)
                if r.ok:
                    emails |= extract_emails(r.text)
            except requests.RequestException:
                pass
            if emails:
                break

    return sorted(emails), ("FOUND" if emails else "NOT_FOUND")


def run_email_scan(leads, details, paths, retry_errors=True, sleep=1.0, save_every=10, log=print):
    cache = load_json(paths.emails, default={})

    def needs_scan(pid):
        entry = cache.get(pid)
        if entry is None:
            return True
        # The website may have changed since the last scan, or the site was down.
        if entry.get("website") != details.get(pid, {}).get("website", ""):
            return True
        return retry_errors and entry.get("status") == "ERROR"

    todo = [p for p in leads if p["place_id"] in details and needs_scan(p["place_id"])]
    log(f"[emails] leads_with_details={sum(p['place_id'] in details for p in leads)} to_scan={len(todo)}")

    session = requests.Session()
    counts = {}
    try:
        for i, p in enumerate(todo, 1):
            website = details[p["place_id"]].get("website", "")
            emails, status = scrape_site(website, session=session)
            cache[p["place_id"]] = {
                "website": website,
                "emails": emails,
                "status": status,
                "checked_at": dt.date.today().isoformat(),
            }
            counts[status] = counts.get(status, 0) + 1
            if i % save_every == 0:
                save_json(paths.emails, cache)
            if status in ("FOUND", "NOT_FOUND", "ERROR"):
                time.sleep(sleep)
    except KeyboardInterrupt:
        log("[emails] interrupted, progress saved.")
    finally:
        save_json(paths.emails, cache)

    log(f"[emails] results: {counts or 'nothing new'}")
    return cache
