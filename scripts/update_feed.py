"""Fetch the Microsoft 365 roadmap RSS and write data.json for the site.
Keeps Dynamics 365, Power Platform, Dataverse, Copilot (M365), Copilot Studio,
Work IQ and Agent 365 items. Remembers when each item was first seen and links
each item to its Microsoft Learn release-plan page when the titles match."""
import json, re, sys, html, datetime, difflib, urllib.request, xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

URL = "https://www.microsoft.com/releasecommunications/api/v2/m365/rss"
OUT = "data.json"
STATUS = {"In development", "Rolling out", "Launched", "Cancelled"}
PHASE = {"General Availability", "Preview", "Targeted Release", "Public Preview"}
CLOUD = {"GCC", "GCC High", "DoD", "Worldwide (Standard Multi-Tenant)"}
PLAT = {"Web", "Desktop", "Mobile", "Mac", "iOS", "Android", "Windows", "Developer",
        "Teams and Surface Devices", "Linux"}
ATOM = "{http://www.w3.org/2005/Atom}"

BASES = ["https://learn.microsoft.com/en-us/dynamics365/release-plan/",
         "https://learn.microsoft.com/en-us/power-platform/release-plan/"]
WAVES = [f"{y}wave{w}" for y in (2027, 2026, 2025) for w in (2, 1)]  # newest first
GENERIC = {"overview", "get started", "change history", "planned features", "associated features"}
LINK = re.compile(r'href="(https://(?:learn\.microsoft\.com|aka\.ms)/[^"]+)"')


def family(c):
    l = c.lower()
    if c == "Microsoft Copilot (Microsoft 365)": return "Copilot (M365)"
    if c == "Microsoft Copilot Studio": return "Copilot Studio"
    if c == "Work IQ": return "Work IQ"
    if c == "Microsoft Dataverse": return "Dataverse"
    if c == "Microsoft Agent 365": return "Agent 365"
    if c.startswith("Dynamics 365"): return "Dynamics 365"
    if c in ("Power Apps", "Power Automate", "Power Pages") or "power platform" in l or l.startswith("power bi"):
        return "Power Platform"
    return None


def text(desc):
    t = html.unescape(desc or "")
    t = re.sub(r"(?i)<\s*br\s*/?>|</p>|</li>|</h\d>", "\n", t)
    t = re.sub(r"(?i)<li[^>]*>", "- ", t)
    t = re.sub(r"<[^>]+>", " ", t)
    t = "\n".join(re.sub(r"[ \t\xa0]+", " ", l).strip() for l in t.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", t).strip()


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def iso(s):
    try: return parsedate_to_datetime(s).date().isoformat()
    except Exception: return (s or "")[:10]


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "roadmap-site-updater"})
    return urllib.request.urlopen(req, timeout=120).read()


def toc_entries(base, wave):
    try: toc = json.loads(fetch(f"{base}{wave}/toc.json"))
    except Exception: return []
    out = []
    def walk(nodes):
        for n in nodes:
            if n.get("href") and n.get("toc_title") and "/" in n["href"]:
                out.append((n["toc_title"], f"{base}{wave}/{n['href']}", wave))
            walk(n.get("children", []))
    walk(toc.get("items", []))
    return out


def build_doc_index():
    idx = {}
    for wave in WAVES:
        for base in BASES:
            for title, url, w in toc_entries(base, wave):
                k = norm(title)
                if k and k not in GENERIC and k not in idx:
                    idx[k] = (title, url, w)
    return idx


def find_doc(title, idx, keys):
    k = norm(title)
    hit = idx.get(k)
    if not hit:
        best = difflib.get_close_matches(k, keys, n=1, cutoff=0.9)
        hit = idx[best[0]] if best else None
    if hit:
        return {"url": hit[1], "title": hit[0], "kind": "Release plan " + hit[2]}
    return None


items = ET.fromstring(fetch(URL)).findall("./channel/item")
if len(items) < 500:
    sys.exit(f"Feed looks wrong ({len(items)} items); keeping old data.json")

DOCS = build_doc_index()
DKEYS = list(DOCS)
print(f"{len(DOCS)} release-plan titles indexed")

try: old = {i["id"]: i for i in json.load(open(OUT, encoding="utf-8"))["items"]}
except Exception: old = {}
today = datetime.date.today().isoformat()
first_run = not old
rows = []
for it in items:
    cats = [c.text for c in it.findall("category")]
    prods = [c for c in cats if family(c)]
    if not prods: continue
    pick = lambda s: [c for c in cats if c in s]
    rawdesc = html.unescape(it.findtext("description") or "")
    id_ = it.findtext("guid")
    title = it.findtext("title") or ""
    short = title.split(": ", 1)[1] if ": " in title else title
    doc = find_doc(short, DOCS, DKEYS)
    if not doc:
        m = LINK.search(rawdesc)
        if m: doc = {"url": m.group(1), "title": "Linked in the roadmap item", "kind": "Linked"}
    rows.append({
        "id": id_,
        "title": short,
        "family": family(prods[0]),
        "products": prods,
        "status": (pick(STATUS) or [""])[0],
        "phase": pick(PHASE),
        "clouds": pick(CLOUD),
        "platforms": pick(PLAT),
        "updated": iso(it.findtext(ATOM + "updated") or it.findtext("pubDate")),
        "firstSeen": old.get(id_, {}).get("firstSeen") or ("" if first_run else today),
        "summary": text(rawdesc),
        "doc": doc,
    })
rows.sort(key=lambda r: r["updated"], reverse=True)
json.dump({"generated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
           "count": len(rows), "items": rows},
          open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print(f"{len(rows)} items written, {sum(1 for r in rows if r['doc'])} with a documentation link")
