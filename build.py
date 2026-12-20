"""Build the published GitHub Pages site from the manifest-approved ZIP packs."""
from pathlib import Path, PurePosixPath
import hashlib, json, shutil, stat, zipfile

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "dist"
def sha256(p):
    h = hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''): h.update(chunk)
    return h.hexdigest()
def fail(msg):
    raise SystemExit("ERROR: " + msg)
manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
if manifest.get("format") != 1 or not manifest.get("packs"):
    fail("Unsupported or empty manifest")
# Validate all the archives before creating any output.
seen, archives = set(), []
for pack in manifest["packs"]:
    name = pack["file"]
    if PurePosixPath(name).name != name or not name.endswith(".zip") or name in seen:
        fail(f"Invalid archive name: {name}")
    seen.add(name)
    p = ROOT / name
    if not p.is_file(): fail(f"Missing package: {name}")
    if p.stat().st_size != pack["size"] or sha256(p) != pack["sha256"]:
        fail(f"Package checksum mismatch: {name}; upload the correct package, then manifest.json")
    archives.append(p)
# Build cleanly, reject unsafe paths and duplicates.
tmp = ROOT / ".build-tmp"
if tmp.exists(): shutil.rmtree(tmp)
tmp.mkdir()
files = set()
total = 0
for p in archives:
    with zipfile.ZipFile(p) as z:
        if z.testzip() is not None:fail(f"Damaged ZIP: {p.name}")
        for member in z.infolist():
            q = PurePosixPath(member.filename)
            if q.is_absolute() or ".." in q.parts or "\\" in member.filename or ":" in member.filename:
                fail(f"Unsafe archive path: {member.filename}")
            if stat.S_ISLNK(member.external_attr >> 16):
                fail(f"Symlink not allowed: {member.filename}")
            if member.is_dir(): continue
            if str(q) in files: fail(f"Duplicate path: {q}")
            files.add(str(q))
            total += member.file_size
            if total > 900 * 1024**2:fail("Site exceeds safe 900 MiB build limit")
            z.extract(member, tmp)
for required in ("index.html", "app.js", "catalog.js", "catalog.json", "version.json"):
    if not (tmp / required).is_file(): fail(f"Missing {required}")
cat=json.loads((tmp/"catalog.json").read_text(encoding="utf-8"))
for key in ("weapons","stickers"):
    entries=cat.get(key,[])
    if len(entries) != manifest["counts"][key]:fail(f"Catalog {key} count mismatch")
    for item in entries:
        src=PurePosixPath(item["src"])
        if src.is_absolute() or ".." in src.parts or not (tmp/src).is_file():
            fail(f"Missing/invalid asset: {src}")
if len(set(w["type"] for w in cat["weapons"])) != manifest["counts"]["weapon_types"]:
    fail("Weapon types count mismatch")
(tmp / ".nojekyll").touch()
if OUT.exists(): shutil.rmtree(OUT)
tmp.rename(OUT)
print(f"OK: {manifest['version']}, {len(cat['weapons'])} skin variants, {len(cat['stickers'])} stickers, {len(files)} files")
