"""Build the machine-translation pages of the hyman-toldot site from data/entries.jsonl + data/en/.
  py -3.13 build_site.py [SITE_DIR]   (default ..\\hyman-toldot)  -> SITE_DIR/mt/index.html, SITE_DIR/mt/<pageid>.html
Entries shorter than MIN_CHARS (mostly "see entry X" cross-references) get no page; the index lists them in gray.
"""
import html
import json
import re
import sys
from pathlib import Path
from urllib.parse import quote

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from translate import MIN_CHARS, MODEL, english  # noqa: E402
from numcheck import is_raw_ocr  # noqa: E402

SITE = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "hyman-toldot"
MT = SITE / "mt"
WS = "https://he.wikisource.org/wiki/"
LETTER_NAMES = dict(zip("אבגדהוזחטיכלמנסעפצקרשת", ["Alef", "Bet", "Gimel", "Dalet", "He", "Vav", "Zayin", "Ḥet", "Tet",
                    "Yod", "Kaf", "Lamed", "Mem", "Nun", "Samekh", "Ayin", "Pe", "Tsadi", "Qof", "Resh", "Shin", "Tav"]))
REVIEWED = {"ר' אבא (סתם)": "../r-abba-stam.html", "ר' יוחנן": "../r-yohanan.html"}
MODEL_NAME = "Gemini 4 Argon" if "argon" in MODEL else MODEL

CSS = """:root{--bg:#faf8f4;--text:#222;--muted:#666;--accent:#7a4b1e;--rule:#ddd5c8;--note-bg:#f6efe2;--note-border:#b8894f;--gray:#8a8378}
@media (prefers-color-scheme:dark){:root{--bg:#1c1b19;--text:#e6e2da;--muted:#a39d92;--accent:#e0b07a;--rule:#3a3631;--note-bg:#2a2723;--note-border:#a07a48;--gray:#8f897f}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:18px/1.6 Georgia,"Times New Roman",serif}
main{max-width:1100px;margin:0 auto;padding:32px 16px 80px}
a{color:var(--accent)}
h1{font-size:1.9rem;margin:0 0 2px;color:var(--accent)}
.he-title{direction:rtl;font-family:"Frank Ruehl CLM","FrankRuehl","David","SBL Hebrew","Times New Roman",serif;font-size:1.35rem;color:var(--muted);margin:0 0 14px}
.nav{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;font-size:.88rem;color:var(--muted);margin:0 0 18px}
.note{background:var(--note-bg);border-left:4px solid var(--note-border);padding:10px 16px;border-radius:4px;font-family:system-ui,-apple-system,"Segoe UI",sans-serif;font-size:.88rem;line-height:1.5;margin:0 0 26px}
.row{display:grid;grid-template-columns:1fr 1fr;gap:28px;padding:12px 0;border-bottom:1px solid var(--rule)}
.he{direction:rtl;text-align:right;font-family:"Frank Ruehl CLM","FrankRuehl","David","SBL Hebrew","Times New Roman",serif;font-size:1.2rem;line-height:1.7}
.en p,.he p{margin:0}
.row.head .en{font-weight:bold;color:var(--accent)} .row.head .he{font-weight:bold}
.tr{color:var(--gray)}
.ocrnote{display:block;font-family:system-ui,-apple-system,\"Segoe UI\",sans-serif;font-size:.8rem;color:#a33;margin-bottom:4px}
.missing{color:var(--muted);font-style:italic}
@media (max-width:760px){.row{grid-template-columns:1fr;gap:6px}.row .he{order:-1}}
footer{margin-top:3em;padding-top:1em;border-top:1px solid var(--rule);font-size:.85rem;color:var(--muted);font-family:system-ui,-apple-system,"Segoe UI",sans-serif}
.letter{margin:2em 0 .4em;color:var(--accent);font-size:1.25rem}
ul.idx{list-style:none;padding:0;margin:0;columns:2;column-gap:32px}
ul.idx li{break-inside:avoid;padding:3px 0;font-size:1rem}
ul.idx .hn{direction:rtl;unicode-bidi:isolate;color:var(--muted);font-family:"Frank Ruehl CLM","David","SBL Hebrew",serif;font-size:1.05rem}
ul.idx li.xref{color:var(--muted);font-size:.9rem}
@media (max-width:760px){ul.idx{columns:1}}
.wc{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;font-size:.78rem;color:var(--muted);white-space:nowrap}
#q{width:100%;max-width:420px;font-size:1rem;padding:8px 10px;border:1px solid var(--rule);border-radius:4px;background:var(--bg);color:var(--text);margin:8px 0 4px}
"""


def esc(s: str) -> str:
    return html.escape(s, quote=False)


def en_html(s: str) -> str:
    s = esc(s)
    s = re.sub(r"(?<![\w*])\*([^\s*](?:[^*\n]*[^\s*])?)\*(?![\w*])", r"<i>\1</i>", s)   # the model's *term* = italics
    return re.sub(r"\[([^\[\]]*)\]", r'<span class="tr">[\1]</span>', s)


def ws_url(title: str) -> str:
    return WS + quote(title.replace(" ", "_"), safe="/'()")


def page(title: str, body: str, desc: str) -> str:
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{html.escape(desc)}">
<link rel="stylesheet" href="style.css">
<link rel="stylesheet" href="/assets/os.css">
<script src="/assets/os.js" defer></script>
</head>
<body>
<main>
{body}
</main>
</body>
</html>
"""


def words(r: dict) -> int:
    """Hebrew word count of the entry text (heading excluded)."""
    return sum(len(p.split()) for p in r["paras"] if not p.startswith("## "))


def en_title(r: dict, en: list) -> str:
    if r["paras"] and r["paras"][0].startswith("## ") and en and en[0]:
        return re.sub(r"^#+\s*", "", en[0]).strip()
    return r["name"]


def main():
    rows = [json.loads(l) for l in (ROOT / "data" / "entries.jsonl").open(encoding="utf-8")]
    MT.mkdir(parents=True, exist_ok=True)
    (MT / "style.css").write_text(CSS, encoding="utf-8")
    full = [r for r in rows if r["chars"] >= MIN_CHARS]
    ens = {r["pageid"]: english(r["pageid"], len(r["paras"])) for r in full}
    built = [r for r in full if any(ens[r["pageid"]])]
    titles = {r["pageid"]: en_title(r, ens[r["pageid"]]) for r in built}
    for i, r in enumerate(built):
        en = ens[r["pageid"]]
        prev_, next_ = (built[i - 1] if i else None), (built[i + 1] if i + 1 < len(built) else None)
        nav = [f'<a href="index.html">All entries</a>', f'<a href="{ws_url(r["title"])}">Hebrew on Wikisource</a>']
        if r.get("from"):
            pages = f'{r["from"]}' + (f'–{r["to"]}' if r["to"] != r["from"] else "")
            scan = r["scans"][0] if r["scans"] else ""
            nav.append(f'<a href="{ws_url(scan)}">scan p. {pages}</a>' if scan else f"scan p. {pages}")
        if r["name"] in REVIEWED:
            nav.append(f'<a href="{REVIEWED[r["name"]]}"><strong>reviewed translation</strong></a>')
        pn = []
        if prev_:
            pn.append(f'<a href="{prev_["pageid"]}.html">← {esc(titles[prev_["pageid"]])}</a>')
        if next_:
            pn.append(f'<a href="{next_["pageid"]}.html">{esc(titles[next_["pageid"]])} →</a>')
        body = [f'<h1>{esc(titles[r["pageid"]])}</h1>',
                f'<p class="he-title">{esc(r["name"])}</p>',
                f'<p class="nav">Letter {LETTER_NAMES.get(r["letter"], r["letter"])} · ' + " · ".join(nav) + "</p>",
                f'<div class="note">Machine translation ({MODEL_NAME}). Hyman\'s own (parentheses) are '
                f'kept; [gray brackets] are the translator\'s additions.</div>']
        for j, he in enumerate(r["paras"]):
            head = he.startswith("## ")
            if head and j == 0:
                continue  # the entry heading is already the page title
            he_t = he[3:] if head else he
            e = en[j]
            e_html = en_html(re.sub(r"^#+\s*", "", e)) if e else '<span class="missing">(not translated)</span>'
            if is_raw_ocr(he):
                e_html = ('<span class="ocrnote">The Hebrew of this paragraph on Wikisource is uncorrected OCR (columns '
                          'mixed, letters confused). The translation is not reliable; read the scan.</span> ' + e_html)
            body.append(f'<div class="row{" head" if head else ""}" id="p{j}"><div class="en"><p>{e_html}</p></div>'
                        f'<div class="he" lang="he"><p>{esc(he_t)}</p></div></div>')
        body.append(f'<p class="nav" style="margin-top:20px">{" · ".join(pn)}</p>')
        (MT / f'{r["pageid"]}.html').write_text(page(f'{titles[r["pageid"]]} · {r["name"]} — Hyman, Toldot Tannaim ve-Amoraim',
                                                     "\n".join(body), f'Hyman on {titles[r["pageid"]]}: English machine translation and Hebrew.'),
                                               encoding="utf-8")
    # index
    built_ids = {r["pageid"] for r in built}
    out = ['<h1>Aaron Hyman, <em>Toldot Tannaim ve-Amoraim</em>: machine translation</h1>',
           '<p class="he-title">אהרן הימן, תולדות תנאים ואמוראים</p>',
           '<p class="nav"><a href="../index.html">About this translation</a> · '
           f'<a href="{ws_url("תולדות תנאים ואמוראים")}">Hebrew on Wikisource</a></p>',
           f'<div class="note">{len(built)} entries in English, machine-translated by {MODEL_NAME} from the Hebrew Wikisource '
           'text, paragraph by paragraph next to the Hebrew. Open a letter to see its entries, or type a name to filter. '
           'Short cross-references ("see entry …") and entries not yet transcribed on Wikisource have no page '
           'and are counted under each letter.</div>',
           '<input id="q" type="search" placeholder="Filter by English or Hebrew name…" aria-label="Filter entries">']
    # the list, in the shared contents layout (openseforim-site/tools/toc.py): one closed group per letter.
    # Short cross-references ("see entry …") and entries not on Wikisource have no page and are counted, not listed.
    sys.path.insert(0, str(SITE.parent / "openseforim-site" / "tools"))
    import toc
    groups, home_items = [], []
    for letter, lname in LETTER_NAMES.items():
        rs = [r for r in rows if r["letter"] == letter]
        if not rs:
            continue
        items = [{"href": f'{r["pageid"]}.html', "n": "", "title": esc(titles[r["pageid"]]), "he": r["name"]}
                 for r in rs if r["pageid"] in built_ids]
        other = len(rs) - len(items)
        desc = f'{len(items):,} entries' + (f' · {other} short cross-references or untranscribed entries not listed' if other else "")
        groups.append({"title": f"{lname} ({letter})", "desc": desc, "open": False, "sections": [{"label": "", "items": items}]})
        home_items.append({"href": f"mt/index.html#letter-{lname.lower()}", "n": "",
                           "title": f"{esc(lname)} · {len(items):,} entries", "he": letter})
    html_toc = toc.render(groups, label="Entries by letter")
    for g in groups:
        lname = g["title"].split(" (")[0]
        html_toc = html_toc.replace(f'<details class="grp"><summary><span class="vt">{esc(g["title"])}</span>',
                                    f'<details class="grp" id="letter-{lname.lower()}"><summary><span class="vt">{esc(g["title"])}</span>', 1)
    out.append(html_toc)
    out.append("""<script>
// filter: show matching entries and open their letters; an address like #letter-alef opens that letter
const q=document.getElementById('q');
function openHash(){const d=location.hash&&document.getElementById(location.hash.slice(1));if(d&&d.tagName==='DETAILS'){d.open=true;d.scrollIntoView()}}
window.addEventListener('hashchange',openHash);openHash();
q.addEventListener('input',()=>{const v=q.value.trim().toLowerCase();
document.querySelectorAll('.os-toc ol.ch li').forEach(li=>{li.style.display=!v||li.textContent.toLowerCase().includes(v)?'':'none'});
document.querySelectorAll('.os-toc details.grp').forEach(d=>{const any=[...d.querySelectorAll('li')].some(li=>li.style.display!=='none');
d.style.display=any?'':'none';if(v)d.open=any;});});
</script>""")
    (MT / "index.html").write_text(page("Hyman, Toldot Tannaim ve-Amoraim: machine translation", "\n".join(out),
                                        "All entries of Hyman's Toldot Tannaim ve-Amoraim in English machine translation."),
                                   encoding="utf-8")
    home = SITE / "index.html"
    if home.exists():
        reviewed = [{"href": "r-abba-stam.html", "n": "", "title": "R' Abba (stam)", "he": "ר' אבא (סתם)"},
                    {"href": "r-yohanan.html", "n": "", "title": "R' Yoḥanan", "he": "ר' יוחנן"}]
        block = toc.render([
            {"title": "Reviewed entries", "open": True, "sections": [{"label": "", "items": reviewed}],
             "desc": "A summary at the top, and each quoted source set out with the Hebrew first"},
            {"title": "All entries, by letter", "open": True, "sections": [{"label": "", "items": home_items}],
             "desc": f"{len(built):,} entries in English machine translation, next to the Hebrew"}],
            note="Wikisource has no entries yet for the letters Mem, Ayin and Pe, and only a few for Yod.")
        ht = home.read_text(encoding="utf-8")
        ht = re.sub(r"(<!--toc:start-->\n).*?(<!--toc:end-->)", lambda m: m.group(1) + block + "\n" + m.group(2), ht, flags=re.S)
        home.write_text(ht, encoding="utf-8")
    print(f"{len(built)} entry pages + index in {MT}")
    write_status(rows, built_ids)


def write_status(rows: list[dict], built_ids: set) -> None:
    """Refresh the status table between the markers in SITE/README.md."""
    import datetime
    readme = SITE / "README.md"
    if not readme.exists():
        return
    listed = ROOT / "data" / "wikisource" / "list.json"
    n_pages = len(json.loads(listed.read_text(encoding="utf-8"))) if listed.exists() else 0
    n_saved = len(list((ROOT / "data" / "wikisource" / "pages").glob("*.json")))
    cost = sum(json.loads(f.read_text(encoding="utf-8")).get("cost", 0) for f in (ROOT / "data" / "en").glob("*.json"))
    lines = [f"As of {datetime.datetime.now().strftime('%d-%b-%Y %H:%M')} (Israel time).", "",
             f"- Wikisource pages fetched: {n_saved:,} of {n_pages:,} (entry pages plus 22 letter index pages).",
             f"- Entries with an English page: **{len(built_ids):,}**. Translation cost (including the number-check re-translation): ${cost:.2f}.", "",
             "| Letter | Entries fetched | With text | Translated | Hebrew characters |", "|---|---|---|---|---|"]
    for letter, name in LETTER_NAMES.items():
        rs = [r for r in rows if r["letter"] == letter]
        if rs:
            lines.append(f"| {name} ({letter}) | {len(rs)} | {sum(1 for r in rs if r['chars'] >= MIN_CHARS)} | "
                         f"{sum(1 for r in rs if r['pageid'] in built_ids)} | {sum(r['chars'] for r in rs):,} |")
    t = readme.read_text(encoding="utf-8")
    t = re.sub(r"(<!-- status:start -->\n).*?(\n<!-- status:end -->)", lambda m: m.group(1) + "\n".join(lines) + m.group(2),
               t, flags=re.S)
    readme.write_text(t, encoding="utf-8")


if __name__ == "__main__":
    main()


# --- Open Seforim post-build: canonical and social tags, descriptions, lang, CSS/JS version stamps.
# The tool lives in the org site clone (openseforim-site/tools/postbuild.py); the build stops if it is missing or fails.
def _os_postbuild():
    import subprocess
    from pathlib import Path as _P
    # the folder that holds openseforim-site: works from hyman-toldot/pipeline/ and from the hyman-mt-test data folder
    claude = next(p for p in _P(__file__).resolve().parents if (p / "openseforim-site").exists())
    tool = claude / "openseforim-site" / "tools" / "postbuild.py"
    if not tool.exists():
        sys.exit(f"Open Seforim postbuild not found: {tool} (clone openseforim-site beside this repo)")
    subprocess.run([sys.executable, str(tool), "hyman", str(claude / "hyman-toldot")], check=True)


if __name__ == "__main__":
    import sys
    _os_postbuild()
