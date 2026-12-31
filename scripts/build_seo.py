#!/usr/bin/env python3
"""Regenerate the search-engine metadata and sitemap from data.json. No network, no API credits.

  * Rewrites the block between <!--seo:start--> and <!--seo:end--> in index.html:
    title, description, canonical, Open Graph / Twitter tags, and JSON-LD (Dataset, Organization, WebSite).
  * Writes sitemap.xml and robots.txt.
Safe to run any number of times. The daily update workflow runs it before committing.

  python scripts/build_seo.py [--site https://swattracker.riseinfosec.org]
"""
import datetime, html, json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SITE = "https://swattracker.riseinfosec.org"
ORG = "RISE Information Security Foundation"
ORG_URL = "https://riseinfosec.org/"
START, END = "<!--seo:start-->", "<!--seo:end-->"


def stats(data):
    inc = data["incidents"]
    years = sorted(str(o["date"])[:4] for o in inc if o.get("date"))
    countries = {(o.get("country") or "United States") for o in inc}
    return {"n": len(inc), "first": years[0], "last": years[-1], "countries": len(countries)}


def block(data, site, today):
    s = stats(data)
    year = max(s["last"], str(today.year))
    title = f"Swatting Incidents Worldwide: Live Tracker, Map & Database ({s['first']}\u2013{year})"
    desc = (f"Interactive map and database of {s['n']:,} swatting incidents in {s['countries']} countries since {s['first']}. "
            "Updated daily: schools, officials, streamers, arrests, trends.")
    img = f"{site}/assets/og-image.png"
    e = html.escape
    ld = [
        {"@context": "https://schema.org", "@type": "Dataset",
         "name": "Worldwide Swat Incidents", "description": desc, "url": site + "/",
         "keywords": ["swatting", "swatting incidents", "swatting statistics", "swatting database", "hoax emergency calls",
                      "school swatting", "false reports"],
         "creator": {"@type": "Organization", "name": ORG, "url": ORG_URL},
         "publisher": {"@type": "Organization", "name": ORG, "url": ORG_URL},
         "isAccessibleForFree": True,
         "temporalCoverage": f"{s['first']}-01-01/{today.isoformat()}",
         "spatialCoverage": {"@type": "Place", "name": "Worldwide"},
         "dateModified": today.isoformat(),
         "variableMeasured": ["Date", "Target", "Category", "Method (phone, email, online message)",
                              "Threat claimed", "Location", "Arrest status", "Source links"],
         "distribution": [{"@type": "DataDownload", "encodingFormat": "application/json", "contentUrl": site + "/data.json"}]},
        {"@context": "https://schema.org", "@type": "Organization", "name": ORG, "url": ORG_URL,
         "logo": site + "/assets/rise-logo.png"},
        {"@context": "https://schema.org", "@type": "WebSite", "name": "Swatting Tracker", "url": site + "/",
         "publisher": {"@type": "Organization", "name": ORG, "url": ORG_URL}},
    ]
    ld_json = json.dumps(ld, ensure_ascii=False, indent=1).replace("</", "<\\/")
    lines = [
        START,
        f"<title>{e(title)}</title>",
        f'<meta name="description" content="{e(desc)}">',
        f'<link rel="canonical" href="{site}/">',
        '<meta name="robots" content="index,follow,max-image-preview:large">',
        '<meta property="og:type" content="website">',
        '<meta property="og:site_name" content="Swatting Tracker | RISE Information Security Foundation">',
        f'<meta property="og:title" content="{e(title)}">',
        f'<meta property="og:description" content="{e(desc)}">',
        f'<meta property="og:url" content="{site}/">',
        f'<meta property="og:image" content="{img}">',
        '<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">',
        '<meta property="og:image:alt" content="Map of swatting incidents worldwide">',
        '<meta name="twitter:card" content="summary_large_image">',
        f'<meta name="twitter:title" content="{e(title)}">',
        f'<meta name="twitter:description" content="{e(desc)}">',
        f'<meta name="twitter:image" content="{img}">',
        '<script type="application/ld+json">', ld_json, "</script>",
        END,
    ]
    return "\n".join(lines), title, desc


def apply(index_html, new_block):
    if START in index_html and END in index_html:
        return re.sub(re.escape(START) + r".*?" + re.escape(END), lambda m: new_block, index_html, count=1, flags=re.S)
    # first run: replace the old <title> with the block
    out, n = re.subn(r"<title>.*?</title>", lambda m: new_block, index_html, count=1, flags=re.S)
    if n == 0:
        raise SystemExit("index.html has no <title> and no seo markers; nothing changed.")
    return out


def sitemap(site, today):
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            f"  <url><loc>{site}/</loc><lastmod>{today.isoformat()}</lastmod><changefreq>daily</changefreq><priority>1.0</priority></url>\n"
            "</urlset>\n")


def robots(site):
    return f"User-agent: *\nAllow: /\n\nSitemap: {site}/sitemap.xml\n"


def main():
    site = SITE
    if "--site" in sys.argv:
        site = sys.argv[sys.argv.index("--site") + 1].rstrip("/")
    today = datetime.date.today()
    data = json.loads((ROOT / "data.json").read_text(encoding="utf-8"))
    blk, title, desc = block(data, site, today)
    p = ROOT / "index.html"
    p.write_text(apply(p.read_text(encoding="utf-8"), blk), encoding="utf-8")
    (ROOT / "sitemap.xml").write_text(sitemap(site, today), encoding="utf-8")
    (ROOT / "robots.txt").write_text(robots(site), encoding="utf-8")
    print(f"title ({len(title)} chars): {title}\ndescription ({len(desc)} chars): {desc}")


if __name__ == "__main__":
    main()
