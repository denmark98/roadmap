"""Fetch the Microsoft 365 roadmap RSS and write data.json for the site.
Keeps Dynamics 365, Power Platform, Dataverse, Copilot (M365), Copilot Studio,
Work IQ and Agent 365 items. Remembers when each item was first seen."""
import json, re, sys, html, datetime, urllib.request, xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

URL = "https://www.microsoft.com/releasecommunications/api/v2/m365/rss"
OUT = "data.json"
STATUS = {"In development", "Rolling out", "Launched", "Cancelled"}
PHASE = {"General Availability", "Preview", "Targeted Release", "Public Preview"}
CLOUD = {"GCC", "GCC High", "DoD", "Worldwide (Standard Multi-Tenant)"}
PLAT = {"Web", "Desktop", "Mobile", "Mac", "iOS", "Android", "Windows", "Developer",
        "Teams and Surface Devices", "Linux"}
ATOM = "{http://www.w3.org/2005/Atom}"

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
    t = re.sub(r"<[^>]+>", " ", html.unescape(desc or ""))
    return re.sub(r"\s+", " ", t).strip()

def iso(s):
    try: return parsedate_to_datetime(s).date().isoformat()
    except Exception: return (s or "")[:10]

req = urllib.request.Request(URL, headers={"User-Agent": "roadmap-site-updater"})
raw = urllib.request.urlopen(req, timeout=120).read()
items = ET.fromstring(raw).findall("./channel/item")
if len(items) < 500:
    sys.exit(f"Feed looks wrong ({len(items)} items); keeping old data.json")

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
    full = text(it.findtext("description"))
    id_ = it.findtext("guid")
    title = it.findtext("title") or ""
    rows.append({
        "id": id_,
        "title": title.split(": ", 1)[1] if ": " in title else title,
        "family": family(prods[0]),
        "products": prods,
        "status": (pick(STATUS) or [""])[0],
        "phase": pick(PHASE),
        "clouds": pick(CLOUD),
        "platforms": pick(PLAT),
        "updated": iso(it.findtext(ATOM + "updated") or it.findtext("pubDate")),
        "firstSeen": old.get(id_, {}).get("firstSeen") or ("" if first_run else today),
        "summary": full[:320] + ("…" if len(full) > 320 else ""),
    })
rows.sort(key=lambda r: r["updated"], reverse=True)
json.dump({"generated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
           "count": len(rows), "items": rows},
          open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print(f"{len(rows)} items written")
