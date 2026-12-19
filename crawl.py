"""Build data/games.js: PAL PS2 games with English support, from PlayStation DataCenter.

    python crawl.py            fetch what is missing, then build
    python crawl.py --build    rebuild from the cache only, no network
    python crawl.py --limit 10 fetch at most 10 new game pages

Pages are cached in cache/, so stopping and restarting loses nothing.
Delete a cached file to fetch it again. Standard library only.
"""
import argparse
import datetime as dt
import difflib
import hashlib
import html
import json
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path
from urllib.parse import urljoin

BASE = "https://psxdatacenter.com/psx2/"
SNAPS = "https://api.github.com/repos/libretro-thumbnails/Sony_-_PlayStation_2/git/trees/"
DELAY = 1.0  # seconds between requests; it is a volunteer-run site, keep this polite
ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "cache"
WIKI = "https://en.wikipedia.org/w/api.php"
WIKI_FILE = CACHE / "wikipedia.json"
OUT = ROOT / "data" / "games.js"

LANGS = {
    "E": "English", "F": "French", "G": "German", "I": "Italian", "S": "Spanish", "D": "Danish",
    "DU": "Dutch", "P": "Portuguese", "N": "Norwegian", "NW": "Norwegian", "SW": "Swedish",
    "R": "Russian", "FI": "Finnish", "FL": "Finnish", "PL": "Polish", "PO": "Polish", "J": "Japanese",
    "GR": "Greek", "CZ": "Czech", "H": "Hungarian", "HU": "Hungarian", "T": "Turkish", "CR": "Croatian",
}
# Listed with no language on the site, but the titles look English. Shown as "not confirmed".
PROBABLY_ENGLISH = {
    "SLES-52106", "SLES-53367", "SLES-54882", "SLES-51718", "SLES-52292", "SLES-51271",
    "SLES-55509", "SLES-55346", "SLES-53402", "SLES-52857", "SLES-52533",
}
# Released in PAL regions but missing from the site's list. "source" backs up the facts.
EXTRA = [
    {"serials": ["SLES-53062"], "title": "Yu Yu Hakusho - Dark Tournament", "genre": "Fighting",
     "dev": "Digital Fiction", "pub": "Atari", "date": "2005-07-15",
     "langs": ["English", "French", "German", "Italian", "Spanish"],
     "source": "https://wiki.pcsx2.net/Yu_Yu_Hakusho:_Dark_Tournament"},
    {"serials": ["SCES-55464"], "title": "Hanuman - Boy Warrior", "genre": "Action / Adventure",
     "dev": "Aurona Technologies", "pub": "Sony Computer Entertainment Europe", "date": "2009-03",
     "langs": ["English", "Hindi"],
     "source": "https://www.business-standard.com/article/press-releases/-hanuman-boy-warrior-launched-on-playstation2-109032600095_1.html"},
]
# Mistakes in the site's list, checked against the Redump disc database. "was" keeps old links and saved picks working.
CORRECT = {
    # the site gives it the serial of Cabela's Outdoor Adventures; Redump only knows a US disc
    "Cake Mania - Baker's Challenge": {"serials": ["SLUS-21764"], "was": ["SLES-53749-2"]},
    # the site gives it the serial of the Italian Ice Age 3; no PAL cover is available, so use the US one
    "Guitar Hero - Van Halen": {"serials": ["SLES-55518"], "was": ["SLES-55516"], "cover": "SLUS-21867"},
}
# (serial, title): serials of another game listed under this one
STRAY = {("SLES-54424", "Babe"), ("SLES-51682", "Donkey Xote")}
# One disc listed under two titles: other title -> title to keep
SAME = {
    "Zombie Zone - Other Side": "Zombie Hunters",
    "Legend of Wrestling - Showdown": "Showdown - Legends of Wrestling",
    "RTL Winter Sports 2009 - The Next Challenge": "Winter Sports 2009 - The Next Challenge",
}
SERIAL = re.compile(r"S[CL][A-Z]{2}-\d{5}")
MONTHS = {m: i + 1 for i, m in enumerate(
    "january february march april may june july august september october november december".split())}


def fetch(path):
    """Return a page's bytes from the cache, or download it. Returns (bytes, was_downloaded)."""
    file = CACHE / path.replace("/", "_")
    if file.exists():
        return file.read_bytes(), False
    for attempt in range(4):
        try:
            req = urllib.request.Request(BASE + path, headers={"User-Agent": "Mozilla/5.0 (compatible; pal-ps2-library/1.0)"})
            with urllib.request.urlopen(req, timeout=40) as r:
                body = r.read()
            break
        except urllib.error.HTTPError as e:
            if e.code == 404:
                body = b""
                break
            error = e
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            error = e
        if attempt == 3:
            raise error
        time.sleep(10 * 2 ** attempt)
    CACHE.mkdir(exist_ok=True)
    part = file.with_suffix(".part")
    part.write_bytes(body)
    part.replace(file)
    time.sleep(DELAY)
    return body, True


def snap_list(download=True):
    """File names of the gameplay images in the libretro-thumbnails repo (the images themselves load live)."""
    file = CACHE / "libretro_snaps.json"
    if not file.exists():
        if not download:
            return []

        def tree(ref):
            req = urllib.request.Request(SNAPS + ref, headers={"User-Agent": "pal-ps2-library"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)["tree"]

        folder = next(t["sha"] for t in tree("master") if t["path"] == "Named_Snaps")
        # mode 120000 is a link to another file, which does not load as an image
        names = [t["path"] for t in tree(folder) if t["path"].endswith(".png") and t["mode"] != "120000" and t.get("size", 0) > 2000]
        CACHE.mkdir(exist_ok=True)
        file.write_text(json.dumps(names), encoding="utf-8")
    return json.loads(file.read_text(encoding="utf-8"))


def wiki(**params):
    """One Wikipedia API request, waiting as long as the site asks when it says to slow down."""
    data = urllib.parse.urlencode({"action": "query", "format": "json", "formatversion": 2, **params}).encode()
    for attempt in range(8):
        req = urllib.request.Request(WIKI, data=data, headers={"User-Agent": "pal-ps2-library/1.0 (non-commercial game list)"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                time.sleep(1.5)
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503):
                raise
            wait = e.headers.get("Retry-After") or ""
            time.sleep(min(int(wait) if wait.isdigit() else 10 * (attempt + 1), 120))
    raise SystemExit("Wikipedia keeps asking us to slow down. Run this again later; progress is saved.")


def review_box(page):
    """The review score template in an article's source, or ""."""
    m = re.search(r"\{\{\s*(?:Video ?game (?:multi ?)?reviews|VG ?reviews)\b", page, re.I)
    depth = 0
    for x in re.finditer(r"\{\{|\}\}", page[m.start():]) if m else ():
        depth += 1 if x[0] == "{{" else -1
        if not depth:
            return page[m.start():m.start() + x.end()]
    return ""


def wiki_data():
    data = json.loads(WIKI_FILE.read_text(encoding="utf-8")) if WIKI_FILE.exists() else {}
    return {"only": [], "boxes": {}, "alias": {}, **data}


def wiki_download():
    """Save the review boxes of Wikipedia's PS2 articles. Only fetches articles it does not have yet."""
    data = wiki_data()

    def members(category):
        more = {}
        while more is not None:
            page = wiki(list="categorymembers", cmtitle=category, cmlimit=500, cmtype="page", cmnamespace=0, **more)
            yield from (m["title"] for m in page["query"]["categorymembers"])
            more = page.get("continue")

    data["only"] = list(members("Category:PlayStation 2-only games"))
    todo = [t for t in dict.fromkeys([*members("Category:PlayStation 2 games"), *data["only"]]) if t not in data["boxes"]]
    WIKI_FILE.write_text(json.dumps(data), encoding="utf-8")
    for i in range(0, len(todo), 50):
        for page in wiki(prop="revisions", rvprop="content", rvslots="main", titles="|".join(todo[i:i + 50]))["query"]["pages"]:
            if "revisions" in page:
                data["boxes"][page["title"]] = review_box(page["revisions"][0]["slots"]["main"]["content"])
        WIKI_FILE.write_text(json.dumps(data), encoding="utf-8")
        print(f"  Wikipedia: {min(i + 50, len(todo))}/{len(todo)}", flush=True)


def metascore(box, only_ps2):
    """The PS2 version's Metacritic score. A score that may belong to another platform is ignored."""
    box = re.sub(r"<ref[^>]*/>|<ref.*?</ref>|<!--.*?-->", "", box, flags=re.S | re.I)

    def field(name):
        m = re.search(rf"\|\s*{name}\s*=((?:[^\n|{{}}]|\{{\{{[^{{}}]*\}}\}}|\n(?!\s*[|}}]))*)", box)
        return m[1] if m else ""

    number = r"(\d{1,2}|100)(?:\.\d+)?\s*(?:/\s*100|%)"
    both = field("MC")
    found = (re.findall(number, field("MC_PS2")) or re.findall(rf"PS2\W{{0,12}}{number}", both)
             or re.findall(rf"{number}\s*\(?PS2\b", both))
    if not found and only_ps2:
        found = re.findall(number, both)
    return int(found[0]) if len(found) == 1 else None


def add_scores(games, online):
    """Match games to Wikipedia articles by title, then through Wikipedia's own redirects."""
    data = wiki_data()
    index = {}
    for article in data["boxes"]:
        index.setdefault("".join(Titles.words(article)), []).append(article)
    simple = lambda t: "".join(Titles.words(t))
    left = [g["title"] for g in games if simple(g["title"]) not in index]
    todo = [t for t in left if t not in data["alias"] and not re.search(r"[|#<>\[\]{}]", t)]
    for i in range(0, len(todo) if online else 0, 25):
        ask = {}
        for t in todo[i:i + 25]:
            data["alias"][t] = ""
            for form in (t, t.replace(" - ", ": ")):
                ask[form] = t
        q = wiki(titles="|".join(ask), redirects=1)["query"]
        normal = {n["from"]: n["to"] for n in q.get("normalized", [])}
        # a redirect to a section usually means a spin-off or bundle covered inside another game's article
        moved = {r["from"]: "" if r.get("tofragment") else r["to"] for r in q.get("redirects", [])}
        for form, t in ask.items():
            data["alias"][t] = moved.get(normal.get(form, form), "") or data["alias"][t]
        WIKI_FILE.write_text(json.dumps(data), encoding="utf-8")
    only = set(data["only"])
    for g in games:
        found = index.get(simple(g["title"]), [])
        alias = data["alias"].get(g["title"], "")
        if not found and alias in data["boxes"]:
            ours, theirs = Titles.words(g["title"]), Titles.words(alias)
            if Titles.numbers(ours) == Titles.numbers(theirs) and not set(theirs) < set(ours):
                found = [alias]
        if len(found) == 1:  # two articles with the same name are different games
            score = metascore(data["boxes"][found[0]], found[0] in only)
            if score:
                g["mc"], g["wiki"] = score, found[0]
    shared = Counter(g.get("wiki") for g in games)
    for g in games:  # if one article matched two games, only the exact title keeps it
        if g.get("wiki") and shared[g["wiki"]] > 1 and key(g["title"]) != key(g["wiki"]):
            del g["mc"], g["wiki"]


def decode(raw):
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "replace")
    if raw[:3] == b"\xef\xbb\xbf":
        return raw.decode("utf-8-sig", "replace")
    return raw.decode("cp1252", "replace")


def text(fragment):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def rows(page):
    """Yield (serials, title, language codes, link) from a region list page."""
    for row in re.findall(r"<tr.*?</tr>", page, re.S | re.I):
        cells = re.findall(r"<td.*?</td>", row, re.S | re.I)
        if len(cells) < 4:
            continue
        serials = SERIAL.findall(cells[1])
        if serials:
            link = re.search(r'href="([^"]+)"', cells[0])
            # brackets are often mistyped on the site, e.g. "[E)" or "(E)"
            codes = [c.upper() for c in re.findall(r"[\[(]\s*([A-Za-z]{1,2})\s*(?=[\])])", text(cells[3]))]
            yield serials, text(cells[2]), codes, link and link.group(1)


def key(title):
    t = unicodedata.normalize("NFD", title).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"[\[(].*?[\])]", " ", t).replace("&", " and ").replace("'", "")
    words = [w for w in re.split(r"[^a-z0-9]+", t) if w and w not in ("the", "a", "an")]
    return " ".join(words)


ROMAN = {"ii": "2", "iii": "3", "iv": "4", "v": "5", "vi": "6", "vii": "7", "viii": "8", "ix": "9", "x": "10"}
BRANDS = {"disney", "disneys", "pixar", "pixars", "dreamworks", "nickelodeon", "ea", "sports", "tm", "and", "of", "in"}


class Titles:
    """Looks a title up in another list, tolerating naming differences but never a different sequel number."""

    def __init__(self, titles):
        self.known = {}
        for t in titles:
            words = self.words(t)
            self.known["".join(words)] = (set(words), self.numbers(words), " ".join(words))

    @staticmethod
    def words(title):
        ws = ["vs" if w == "versus" else ROMAN.get(w, w) for w in key(title).split()]
        return [w for w in ws if w not in BRANDS] or ws

    @staticmethod
    def numbers(words):
        return sorted(str(int(n)) for w in words for n in re.findall(r"\d+", w))

    def __contains__(self, title):
        words = self.words(title)
        if "".join(words) in self.known:
            return True
        ws, nums, joined = set(words), self.numbers(words), " ".join(words)
        for other, other_nums, other_joined in self.known.values():
            if nums != other_nums:
                continue
            small, large = sorted((ws, other), key=len)
            if len(small) >= 2 and small <= large:
                return True
            m = difflib.SequenceMatcher(None, joined, other_joined)
            if m.real_quick_ratio() > 0.88 and m.quick_ratio() > 0.88 and m.ratio() > 0.88:
                return True
        return False


def clean(value):
    value = re.sub(r"\s*\.$", "", value).strip()
    return "" if value.upper().replace(" ", "") in ("", "N/A", "NONE", "UNKNOWN", "?") else value


def parse_date(value):
    v = value.lower()
    year = re.search(r"\b(?:19|20)\d\d\b", v)
    if not year:
        return None
    month = next((n for m, n in MONTHS.items() if m[:3] in v), None)
    if not month:
        return year.group()
    day = re.search(r"\b(\d{1,2})\b(?!\d)", v)
    if day and 1 <= int(day.group(1)) <= 31:
        return f"{year.group()}-{month:02}-{int(day.group(1)):02}"
    return f"{year.group()}-{month:02}"


def excerpt(page, limit=240):
    """The opening of the site's description, kept short on purpose: the full text is theirs, so we link to it."""
    m = re.search(r"<!--\s*Game Description Sectional\s*-->(.*?)(?:<!--\s*Game Features Table|</table>)", page, re.S | re.I)
    if not m:
        return ""
    body = re.split(r"manufacturer'?s description", m.group(1), flags=re.I)[0]
    paras = [text(p) for p in re.split(r"<br\s*/?>|</?p\b[^>]*>|</?[uo]l\b[^>]*>|</li>", body, flags=re.I)]
    para = next((p for p in paras if len(p) >= 60 and not p.endswith(":")), "")
    if len(para) <= limit:
        return para
    ends = [e.end() for e in re.finditer(r"(?<!\b[A-Z])(?<!\bvs)(?<!\bDr)(?<!\bMr)[.!?][\"')\]]*(?=\s)", para[:limit + 1])]
    if ends and ends[-1] >= 80:
        return para[:ends[-1]]
    return para[:limit].rsplit(" ", 1)[0].rstrip(" ,;:-") + "…"


def parse_game(page, url):
    cells = [text(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", re.sub(r"<!--.*?-->", "", page, flags=re.S), re.S | re.I)]

    def after(label):
        for i, c in enumerate(cells[:-1]):
            if c.upper().startswith(label) and len(c) < 90:
                return clean(cells[i + 1])
        return ""

    players = after("NUMBER OF PLAYERS")
    counts = [int(n) for n in re.findall(r"\d+", players)]
    yes = lambda label: after(label).lower().startswith("yes")
    video = after("VIDEO MODES")
    feats = [name for name, on in (
        ("60 Hz", re.search(r"60\s*Hz\s*=\s*Yes", video, re.I)),
        ("Progressive scan", re.search(r"Progressive Scan\s*=\s*Yes", video, re.I)),
        ("Widescreen", re.search(r"16:9[^=/]*=\s*Yes", video, re.I)),
        ("Vibration", yes("VIBRATION FUNCTION")),
        ("Multitap", yes("MULTI-TAP")),
        ("Online", yes("NETWORK ADAPTOR")),
    ) if on]
    shots = re.findall(r'src="([^"]*/screens/[^"]+/ss\d+\.\w+)"', page, re.I)
    return {
        "title": after("OFFICIAL TITLE"), "genre": after("GENRE"), "dev": after("DEVELOPER"),
        "pub": after("PUBLISHER"), "date": parse_date(after("DATE RELEASED")),
        "playersText": players, "players": max(counts) if counts and max(counts) < 100 else None,
        "feats": feats, "desc": excerpt(page), "shots": [urljoin(url, s) for s in dict.fromkeys(shots)],
    }


GENRES = [  # first matching patterns become filter tags; the site's own wording is kept in "genre"
    ("Shooter", r"shoot|fps|\bgun\b|light ?gun"), ("Racing", r"rac(e|ing)|driving"), ("Sports", r"sport|football|soccer|golf|tennis|basket|baseball|hockey|rugby|cricket|snooker|pool|bowling|fishing|skate|snowboard|olympic|athlet|darts|boxing|skiing"),
    ("Fighting", r"fight|wrestl|beat.?em"), ("RPG", r"\brpg|role"), ("Platform", r"platform"),
    ("Survival horror", r"horror"), ("Stealth", r"stealth"), ("Strategy", r"strateg|tactic"),
    ("Simulation", r"simulat|\bsim\b|management"), ("Puzzle", r"puzzle"), ("Rhythm and music", r"music|rhythm|danc|karaoke|sing"),
    ("Party and quiz", r"party|quiz|trivia|mini.?game"), ("Board and card", r"board|card|chess|casino|gambling|poker"),
    ("Pinball and arcade", r"pinball|breakout|arcade"), ("Compilation", r"compilation|collection"), ("Adventure", r"adventure"), ("Action", r"action"),
]


def match_snaps(names):
    """Map a simplified title to its best image: official finished versions first, then US ones, which are in English."""
    def rank(name):
        early = bool(re.search(r"\((?:Beta|Demo|Proto|Sample|Promo|Translated|Dublado|Legendado|Hack)", name, re.I))
        regions = ("USA", "UK", "United Kingdom", "Australia", "Europe", "World")
        region = next((i for i, r in enumerate(regions) if re.search(rf"\([^)]*{r}", name)), len(regions))
        return early, region, name

    best = {}
    for name in sorted(names, key=rank):
        title = re.sub(r"\s*\(.*", "", name[:-4])
        title = re.sub(r"^(.*?), (?:The|A|An)\b", r"\1", title)
        best.setdefault("".join(Titles.words(title)), name)
    return best


def stamp():
    """Tag file links in index.html with a content hash, so browsers never mix old and new versions."""
    page = ROOT / "index.html"

    def tag(m):
        digest = hashlib.sha1((ROOT / m[2]).read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:8]
        return f'{m[1]}"{m[2]}?v={digest}"'

    old = page.read_text(encoding="utf-8")
    new = re.sub(r'((?:src|href)=)"(style\.css|app\.js|data/games\.js)(?:\?v=\w+)?"', tag, old)
    if new != old:
        page.write_text(new, encoding="utf-8", newline="\n")


def build(entries, us_titles, snaps, online):
    games, missing, unmatched = {}, 0, Counter()
    for serials, title, codes, link in entries:
        info = {}
        if link:
            file = CACHE / link.replace("/", "_")
            page = decode(file.read_bytes()) if file.exists() else ""
            if page:
                info = parse_game(page, BASE + link)
            else:
                missing += 1
        name = info.get("title") or (title.title() if title.isupper() else title)
        name = re.sub(r"\s*-?\s*\[\s*\d+\s*(?:DISCS?|DVDS?|CDS?)\s*\]", "", name, flags=re.I)
        name = re.sub(r"(?<=[A-Za-z])(['’])S\b", r"\1s", name).strip()
        tags = [n for n, p in GENRES if re.search(p, info.get("genre", ""), re.I)]
        if info.get("genre") and not tags:
            unmatched[info["genre"]] += 1
        game = {
            "id": serials[0], "serials": serials, "title": name, "genre": info.get("genre", ""),
            "genres": tags, "dev": info.get("dev", ""), "pub": info.get("pub", ""), "date": info.get("date"),
            "players": info.get("players"), "playersText": info.get("playersText", ""),
            "langs": list(dict.fromkeys(LANGS[c] for c in codes if c in LANGS)),
            "feats": info.get("feats", []), "desc": info.get("desc", ""), "shots": info.get("shots", []),
            "unsure": serials[0] in PROBABLY_ENGLISH,
            "full": bool(info), "url": BASE + link if info else None,
            "noUS": title not in us_titles and name not in us_titles,
        }
        game.update(CORRECT.get(name, {}))
        game["serials"] = [s for s in game["serials"] if (s, name) not in STRAY]
        if not game["serials"]:
            continue
        game["id"] = game["serials"][0]
        if name in SAME:
            game["title"], game["aka"] = SAME[name], [name]
        k = key(game["title"]) or serials[0]
        old = games.get(k)
        if not old:
            games[k] = game
            continue
        # Same title again (re-release or another edition): one tile, all serials.
        best, other = (game, old) if game["full"] and not old["full"] else (old, game)
        best["id"] = old["id"]  # keep the id stable as more pages are fetched
        best["serials"] = list(dict.fromkeys(best["serials"] + other["serials"]))
        best["langs"] = list(dict.fromkeys(best["langs"] + other["langs"]))
        best["noUS"] = best["noUS"] and other["noUS"]
        if best.get("aka") or other.get("aka"):
            best["aka"] = best.get("aka", []) + other.get("aka", [])
            best["was"] = [best["id"] + "-2"]
        games[k] = best

    listed = {s for g in games.values() for s in g["serials"]}
    for e in EXTRA:
        if not listed & set(e["serials"]):  # skip once the site adds the game itself
            games[key(e["title"])] = {
                "id": e["serials"][0], "players": None, "playersText": "", "feats": [], "desc": "", "shots": [],
                "full": False, "unsure": False, "url": None, "noUS": e["title"] not in us_titles, **e,
                "genres": [n for n, p in GENRES if re.search(p, e["genre"], re.I)],
            }

    images = match_snaps(snaps)
    for g in games.values():
        name = next(filter(None, (images.get("".join(Titles.words(t))) for t in [g["title"], *g.get("aka", [])])), None)
        # the site's own screenshots are often in Spanish, so a US image goes in front of them
        if name and (not g["shots"] or "(USA" in name):
            g["snap"] = name
    add_scores(games.values(), online)

    seen = Counter()
    for g in games.values():  # the site sometimes lists one serial under two titles
        seen[g["id"]] += 1
        if seen[g["id"]] > 1:
            g["id"] += f"-{seen[g['id']]}"

    result = sorted(games.values(), key=lambda g: g["title"].lower())
    OUT.parent.mkdir(exist_ok=True)
    data = {"generated": dt.date.today().isoformat(), "games": result}
    OUT.write_text("window.GAMES = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
    stamp()
    n = len(result)
    print(f"{len(entries)} English PAL releases -> {n} games ({OUT.stat().st_size // 1024} KB)")
    for label, f in (("full details", "full"), ("genre", "genres"), ("date", "date"), ("players", "players"), ("description", "desc"), ("screenshots", "shots"), ("libretro image", "snap"), ("Metacritic score", "mc"), ("no US release found", "noUS")):
        print(f"  {label}: {sum(bool(g.get(f)) for g in result)}")
    if missing:
        print(f"  info pages not fetched or missing on the site: {missing}")
    if unmatched:
        print("  genres without a tag:", dict(unmatched.most_common(15)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build", action="store_true", help="use the cache only")
    ap.add_argument("--limit", type=int, default=10**9, help="fetch at most this many new game pages")
    args = ap.parse_args()

    pal = list(rows(decode(fetch("plist2.html")[0])))
    us = Titles(t for _, t, _, _ in rows(decode(fetch("ulist2.html")[0])))
    english = [r for r in pal if "E" in r[2] or r[0][0] in PROBABLY_ENGLISH]
    blank = sum(not r[2] and r[0][0] not in PROBABLY_ENGLISH for r in pal)
    links = list(dict.fromkeys(r[3] for r in english if r[3]))
    print(f"{len(pal)} PAL releases, {len(english)} with English, {len(links)} info pages; {blank} skipped with no language listed", flush=True)

    if not args.build:
        got = 0
        for i, link in enumerate(links, 1):
            if got >= args.limit:
                break
            try:
                got += fetch(link)[1]
            except Exception as e:  # one bad page should not end the run; rerun to retry it
                print(f"  failed {link}: {e}", flush=True)
            if i % 50 == 0:
                print(f"  {i}/{len(links)}", flush=True)
    if not args.build:
        wiki_download()
    build(english, us, snap_list(not args.build), not args.build)


if __name__ == "__main__":
    main()
