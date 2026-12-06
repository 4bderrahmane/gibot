"""Verify and package the local ENSAB snapshot without bundling runtime data."""

import hashlib
import json
from html import escape
from pathlib import Path
from urllib.parse import quote, urlsplit
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "data/ensab"
HEADER = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ENSAB document catalogue</title>
<style>
body{max-width:920px;margin:3rem auto;padding:0 1rem;font:17px/1.5 system-ui;color:#162d40;background:#fafbf9}
h1{line-height:1.15;margin:.4em 0}small,a{color:#006664}a{display:inline-block;margin-right:1rem}
input,select{padding:.7rem;font:inherit;border:1px solid #819999;border-radius:5px;max-width:100%}
input{width:min(30rem,80%)}article{border-top:1px solid #cfdad7;padding:1rem 0;overflow-wrap:anywhere}
strong{display:block;margin:.25rem 0}small{letter-spacing:.04em}
</style><main><small>BERRECHID &nbsp; / &nbsp; 5 DECEMBER 2026</small>
<h1>School document catalogue</h1>
<p>This local snapshot includes older notices. Check dates and scanned tables against the original.
English notes are unofficial. Fictional exercises have a separate collection.</p>
<label>Search <input id="query" type="search" placeholder="Title, filename, URL or status"></label>
<select id="scope" aria-label="Collection">
<option value="included">School index</option><option value="pdf">School PDFs</option>
<option value="english notes">English notes</option><option value="archive">Brief notices</option>
<option value="other">Other links and gaps</option><option value="practice">Fictional practice</option>
<option value="">Everything</option></select><p id="count" aria-live="polite"></p>
"""
FOOTER = """</main><script>
const q=document.querySelector('#query'), scope=document.querySelector('#scope');
const fold=s=>s.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();
const entries=Array.from(document.querySelectorAll('article'),e=>[e,fold(e.textContent+' '+Array.from(e.querySelectorAll('a'),a=>decodeURI(a.getAttribute('href').replace(/%(?![0-9a-f]{2})/gi,'%25'))).join(' '))]);
function filter(){
 const words=fold(q.value).trim().split(/\\s+/);
 let n=0;
 for(const [e,t] of entries){
  e.hidden=!!((scope.value && !e.classList.contains(scope.value.replace(' ','-'))) || !words.every(w=>t.includes(w)));
  if(!e.hidden)n++;
 }
 document.querySelector('#count').textContent=n+' entries';
}
q.oninput=scope.onchange=filter;filter();
</script></html>"""


def main() -> None:
    catalog = BASE / "catalog.json"
    index = BASE / "index.html"
    files = {catalog, index, BASE / "README.md"}
    cards = []
    rows = json.loads(catalog.read_text())
    for path in sorted((BASE / "practice").glob("fictional-*.pdf")):
        rows.append(dict(kind="practice", status="fictional", title=path.stem, practice=path.name))
    for row in rows:
        status, kind = row["status"], row["kind"]
        group = "other"
        links = []
        if status == "included":
            group = "included " + kind.replace(" ", "-")
            path = BASE / "school" / row["file"]
            sidecar = path.parent / ".sources" / (path.name + ".json")
            meta = json.loads(sidecar.read_text())
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            if digest != row["sha256"] or any(
                meta[k] != row[k] for k in ("sha256", "url", "title")
            ):
                raise ValueError(f"Snapshot mismatch for {path}")
            if kind == "pdf" and (
                len(meta["pages"]) != row["pages"] or len(meta.get("ocr", [])) != row["ocr_pages"]
            ):
                raise ValueError(f"Page count mismatch for {path}")
            files.add(sidecar)
        elif "archive" in row:
            group = "archive"
        elif kind == "practice":
            group = "practice"
        for key, folder, label in [
            ("file", "school", "Local copy"),
            ("original", "school", "Underlying source"),
            ("attachment", "attachments", "Original attachment"),
            ("archive", "archive", "Notice"),
            ("practice", "practice", "Fictional PDF"),
        ]:
            if key in row:
                path = BASE / folder / row[key]
                if path.parent != BASE / folder or not path.is_file() or path.is_symlink():
                    raise ValueError(f"Invalid snapshot path {path}")
                files.add(path)
                links.append(f'<a href="{quote(str(path.relative_to(BASE)))}">{label}</a>')
        url = row.get("url", "")
        if urlsplit(url).scheme in {"https", "http"}:
            links.append(f'<a href="{escape(url)}" rel="noreferrer">Website</a>')
        title = row.get("title") or url
        detail = f"{kind} / {status}"
        if row.get("ocr_pages") or kind == "image":
            detail += " / OCR"
        cards.append(
            f'<article class="{escape(group)}"><small>{escape(detail)}</small>'
            f'<strong dir="auto">{escape(title)}</strong>{" ".join(links)}</article>'
        )
    index.write_text(HEADER + "\n".join(cards) + FOOTER, encoding="utf-8")
    bundle = BASE / "ensab-corpus.zip"
    with ZipFile(bundle, "w", ZIP_DEFLATED, compresslevel=4) as archive:
        for path in sorted(files):
            archive.write(path, path.relative_to(ROOT))
    with ZipFile(bundle) as archive:
        bad = archive.testzip()
        if bad:
            raise ValueError(f"Corrupt archive entry {bad}")
    print(f"Verified {len(files)} files in {bundle}")


if __name__ == "__main__":
    main()
