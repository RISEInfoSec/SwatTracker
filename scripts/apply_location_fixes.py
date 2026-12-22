#!/usr/bin/env python3
"""Apply hand-entered locations from location_fixes.csv to data.json.

  python scripts/apply_location_fixes.py            apply the rows you filled in
  python scripts/apply_location_fixes.py --refresh  add rows for incidents that still have no location
  add --dry-run to either one to see what would change without writing anything.

CSV columns: id, date, target, what_happened, link, city, state_or_province, country
You only fill in the last three. Leave a row blank to skip it.
  city              town or city (optional if you give a state or country)
  state_or_province 2-letter code or full name (US states, DC, Canadian provinces)
  country           optional for the US and Canada (worked out from the state);
                    required for anywhere else.
Rows are matched on date + target (the id is only a tiebreaker), so the file keeps working
even if ids shift. No API credits are used. Safe to run again.
"""
import argparse, csv, json, os, pathlib, re, sys, time

import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data.json"
CSV = ROOT / "location_fixes.csv"
UA = os.environ.get("GEOCODER_UA", "swatting-tracker-updater (GitHub Action)")
COLS = ["id", "date", "target", "what_happened", "link", "city", "state_or_province", "country"]

US = {"AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
      "CT": "Connecticut", "DE": "Delaware", "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho",
      "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
      "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
      "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
      "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York", "NC": "North Carolina",
      "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania",
      "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas",
      "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington", "WV": "West Virginia",
      "WI": "Wisconsin", "WY": "Wyoming", "DC": "Washington, D.C."}
CA = {"AB": "Alberta", "BC": "British Columbia", "MB": "Manitoba", "NB": "New Brunswick",
      "NL": "Newfoundland and Labrador", "NS": "Nova Scotia", "NT": "Northwest Territories", "NU": "Nunavut",
      "ON": "Ontario", "PE": "Prince Edward Island", "QC": "Quebec", "SK": "Saskatchewan", "YT": "Yukon"}
COUNTRY_ALIASES = {"usa": "United States", "us": "United States", "u.s.": "United States",
                   "united states of america": "United States", "uk": "United Kingdom",
                   "great britain": "United Kingdom", "england": "United Kingdom", "scotland": "United Kingdom",
                   "wales": "United Kingdom", "czechia": "Czech Republic"}

_last = [0.0]


def nominatim(query, country_code=None):
    wait = 1.1 - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    _last[0] = time.time()
    params = {"q": query, "format": "jsonv2", "limit": 1, "addressdetails": 1}
    if country_code:
        params["countrycodes"] = country_code
    try:
        res = requests.get("https://nominatim.openstreetmap.org/search", params=params,
                           headers={"User-Agent": UA}, timeout=20).json()
        return res[0] if res else None
    except Exception:
        return None


def resolve_region(state, country):
    """-> (code, full name, country) or raises ValueError."""
    s = state.strip()
    if not s:
        return "", "", country
    up = s.upper().replace(".", "")
    for table, c in ((US, "United States"), (CA, "Canada")):
        if country and country != c:
            continue
        if up in table:
            return up, table[up], c
        for code, name in table.items():
            if name.lower() == s.lower() or (code == "DC" and s.lower() in ("washington dc", "washington d.c.", "district of columbia")):
                return code, name, c
    raise ValueError(f"'{state}' is not a US state or Canadian province" + (f" (country given: {country})" if country else ""))


def locate(city, state, country):
    """Return a dict of location fields, plus a note. Raises ValueError for bad input."""
    country = COUNTRY_ALIASES.get(country.strip().lower(), country.strip())
    city, state = city.strip(), state.strip()
    code, region, country = (resolve_region(state, country) if state or country in ("United States", "Canada", "")
                             else ("", "", country))
    if state and not code and not country:
        raise ValueError("need a US state / Canadian province, or a country")
    if not country:
        raise ValueError("need a state or a country")
    cc = {"United States": "us", "Canada": "ca"}.get(country)
    note = ""
    lat = lon = None
    prec = "none"
    if city:
        q = f"{city}, {region}, {country}" if region else f"{city}, {country}"
        hit = nominatim(q, cc)
        if hit:
            a = hit.get("address", {})
            ok = (not region) or a.get("state", a.get("province", "")).lower() == region.lower() or code == "DC"
            if ok:
                rank = int(hit.get("place_rank", 0))
                prec = "city" if rank >= 15 else "county" if rank >= 10 else ("state" if region else "country")
                lat, lon = round(float(hit["lat"]), 4), round(float(hit["lon"]), 4)
        if lat is None:
            note = f"could not find '{city}' there; used the {'state/province' if region else 'country'} instead"
    if lat is None:
        hit = nominatim(f"{region}, {country}" if region else country, cc)
        if not hit:
            raise ValueError(f"could not find '{region or country}' on the map")
        lat, lon = round(float(hit["lat"]), 4), round(float(hit["lon"]), 4)
        prec = "state" if region else "country"
        city_used = ""
    else:
        city_used = city
    place = (f"{city_used}, {region}" if city_used and region else region or
             (f"{city_used}, {country}" if city_used else country))
    return dict(place=place, state=code, region=region, country=country, lat=lat, lon=lon, geo_precision=prec), note


def norm_date(t):
    """Excel turns 04-27-2013 into 4/27/2013 (or 2013-04-27). Put it back as MM-DD-YYYY."""
    t = (t or "").strip()
    m = re.fullmatch(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})", t)
    if m:
        return f"{int(m[1]):02d}-{int(m[2]):02d}-{m[3]}"
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})(?: .*)?", t)
    if m:
        return f"{int(m[2]):02d}-{int(m[3]):02d}-{m[1]}"
    return t


def read_csv():
    if not CSV.exists():
        return []
    with CSV.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def write_csv(rows):
    with CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def refresh(data, dry):
    rows = read_csv()
    live = {(o["date_text"], o["target"]): o["id"] for o in data["incidents"]}
    for r in rows:  # keep ids in step with the live data
        k = (norm_date(r["date"]), (r["target"] or "").strip())
        if k in live:
            r["id"] = live[k]
    have = {(norm_date(r["date"]), (r["target"] or "").strip()) for r in rows}
    have_id = {(str(r["id"]).strip(), (r["target"] or "").strip()) for r in rows}
    new = []
    for o in data["incidents"]:
        if o.get("lat") is None and (o["date_text"], o["target"]) not in have and (str(o["id"]), o["target"]) not in have_id:
            new.append(dict(id=o["id"], date=o["date_text"], target=o["target"], what_happened=o["description"],
                            link=(o["links"][0]["url"] if o["links"] else ""), city="", state_or_province="", country=""))
    print(f"{len(rows)} row(s) already in location_fixes.csv; {len(new)} incident(s) without a location added.")
    if not dry and (new or rows):
        write_csv(rows + new)
        print("location_fixes.csv updated.")
    elif dry:
        print("Dry run: nothing written.")


def apply(data, dry):
    rows = read_csv()
    by_key = {}
    for o in data["incidents"]:
        by_key.setdefault((o["date_text"], o["target"]), []).append(o)
    done = skipped = bad = 0
    for r in rows:
        city, st, ctry = (r.get("city") or "").strip(), (r.get("state_or_province") or "").strip(), (r.get("country") or "").strip()
        if not (city or st or ctry):
            skipped += 1
            continue
        tag = f"{r.get('date')} {r.get('target')}"
        tgt = (r.get("target") or "").strip()
        cands = by_key.get((norm_date(r.get("date")), tgt), [])
        if len(cands) > 1:
            cands = [o for o in cands if str(o["id"]) == str(r.get("id", "")).strip()]
        if not cands:  # date got mangled by a spreadsheet: fall back to id + target
            cands = [o for o in data["incidents"] if str(o["id"]) == str(r.get("id", "")).strip() and o["target"] == tgt]
        if len(cands) != 1:
            print(f"  SKIPPED {tag}: could not find exactly one matching incident (did the date or target text change?)")
            bad += 1
            continue
        o = cands[0]
        try:
            loc, note = locate(city, st, ctry)
        except ValueError as e:
            print(f"  SKIPPED {tag}: {e}")
            bad += 1
            continue
        if o.get("lat") is not None and o["place"] == loc["place"] and o["country"] == loc["country"]:
            skipped += 1
            continue
        print(f"  {tag} -> {loc['place']} ({loc['geo_precision']}){' NOTE: ' + note if note else ''}")
        if not dry:
            o.update(loc)
        done += 1
    print(f"{done} location(s) {'would be ' if dry else ''}updated, {skipped} row(s) left alone, {bad} problem row(s).")
    if dry:
        print("Dry run: nothing written.")
    elif done:
        DATA.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print("data.json updated.")
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    data = json.loads(DATA.read_text(encoding="utf-8"))
    if a.refresh:
        refresh(data, a.dry_run)
    else:
        apply(data, a.dry_run)


if __name__ == "__main__":
    main()
