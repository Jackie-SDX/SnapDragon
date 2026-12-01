import os, csv, json, hashlib, mimetypes, datetime, sys

ROOT = "research/hf-objects/phase-1"
BASE = datetime.datetime(2026, 12, 1, tzinfo=datetime.timezone.utc)

SOURCE_URLS = {
    "sources/hf-pc/HFv0.7+.zip": "https://www.mediafire.com/file/6ik4w1t1qsd4ci1/HFv0.7%252B.zip/file",
    "sources/hf-pc/work-copy/HFv0.7+.exe": "derived: member of sources/hf-pc/HFv0.7+.zip",
    "sources/hfx/HeroFighterX_FullVer-armv8.apk": "https://www.mediafire.com/file/e37eggnu74r93g7/HeroFighterX_FullVer-armv8.apk/file",
    "tools/hf-workshop/HFWorkshop_x64.bin": "https://hf-empire.com/downloads/hf-workshop/HFWorkshop_x64.bin",
    "tools/hf-workshop/HFWorkshop_x86.bin": "https://hf-empire.com/downloads/hf-workshop/HFWorkshop_x86.bin",
    "tools/hf-workshop/HFWorkshop_x64.exe": "https://hf-empire.com/downloads/hf-workshop/HFWorkshop_x64.exe",
    "tools/hf-workshop/HFWorkshop_build_f9d84931_linux_x64": "built from https://github.com/MangaD/hf-workshop @ f9d849319139128277a8dbbd73b7a2ec3537fd54",
    "extracted/hfx/apk-assets/HeroFighterX_FullVer.swf": "extracted from sources/hfx/HeroFighterX_FullVer-armv8.apk (assets/HeroFighterX_FullVer.swf)",
}

DOC_URLS = {
    "documentation/hf-mechanics-070-tid180.html": "https://hf-empire.com/forum/showthread.php?tid=180",
    "documentation/d5-hf-mechanics-guide-tid34.html": "https://hf-empire.com/forum/showthread.php?tid=34",
    "documentation/bebd-damage-guard-table-tid298.html": "https://hf-empire.com/forum/showthread.php?tid=298",
    "documentation/hf-update-log-tid280.html": "https://hf-empire.com/forum/showthread.php?tid=280",
    "documentation/hf-v07plus-download-thread-tid316.html": "https://hf-empire.com/forum/showthread.php?tid=316",
    "documentation/hfx-android-thread-tid380.html": "https://hf-empire.com/forum/showthread.php?tid=380",
    "documentation/hf-download-archive-tid97.html": "https://hf-empire.com/forum/showthread.php?tid=97",
    "documentation/hf-workshop-thread-tid317.html": "https://hf-empire.com/forum/showthread.php?tid=317",
    "documentation/hfx-hfw-compat-tid441.html": "https://hf-empire.com/forum/showthread.php?tid=441",
    "documentation/itemspt-tutorial-tid447.html": "https://hf-empire.com/forum/showthread.php?tid=447",
    "documentation/shawn-arrow-freeze-tid387.html": "https://hf-empire.com/forum/showthread.php?tid=387",
    "documentation/story-editing-guide-tid485.html": "https://hf-empire.com/forum/showthread.php?tid=485",
    "documentation/official-beginners-guide-list_en.html": "http://www.herofighter.com/list_en.html",
    "documentation/official-basic-moves-list2_en.html": "http://www.herofighter.com/list2_en.html",
    "documentation/official-update-log-log_en.html": "http://www.herofighter.com/log_en.html",
    "documentation/official-update-log-log_b5.html": "http://www.herofighter.com/log_b5.html",
    "documentation/hfe-gameplay.html": "https://hf-empire.com/hf-empire/gameplay",
    "documentation/hfe-characters.html": "https://hf-empire.com/hf-empire/gameplay/characters",
    "documentation/hfe-mounts.html": "https://hf-empire.com/hf-empire/gameplay/mounts",
    "documentation/hfe-troops.html": "https://hf-empire.com/hf-empire/gameplay/troops",
    "documentation/hfe-downloads.html": "https://hf-empire.com/hf-empire/downloads",
    "documentation/hfx-download-page.html": "https://hf-empire.com/hfx-empire/download",
    "documentation/hf-workshop-README.md": "https://raw.githubusercontent.com/MangaD/hf-workshop/master/README.md",
    "documentation/hf-workshop-METHODOLOGY.md": "https://raw.githubusercontent.com/MangaD/hf-workshop/master/documentation/METHODOLOGY.md",
    "documentation/hf-workshop-BUILD.md": "https://raw.githubusercontent.com/MangaD/hf-workshop/master/documentation/BUILD.md",
}
SOURCE_URLS.update(DOC_URLS)

def derived_source(rel):
    if rel.startswith("extracted/hf-pc/"):
        return "HFW release binary HFWorkshop_x64.bin applied to sources/hf-pc/work-copy/HFv0.7+.exe"
    if rel.startswith("extracted/hfx/"):
        return "HFW build f9d84931 applied to sources/hfx/HeroFighterX_FullVer-armv8.apk (apk-assets/ = raw unzip)"
    return ""

def classify(rel):
    if rel.startswith("sources/hf-pc"):
        return "hf-pc-source"
    if rel.startswith("sources/hfx"):
        return "hfx-source"
    if rel.startswith("tools/"):
        return "tool"
    if rel.startswith("documentation/"):
        return "documentation"
    if rel.startswith("extracted/hf-pc"):
        return "hf-pc-extraction"
    if rel.startswith("extracted/hfx"):
        return "hfx-extraction"
    return "other"

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

rows = []
for dirpath, dirnames, filenames in os.walk(ROOT):
    dirnames[:] = [d for d in dirnames if d not in (".git",)]
    for fn in sorted(filenames):
        full = os.path.join(dirpath, fn)
        rel = os.path.relpath(full, ROOT)
        if rel.startswith("manifests/"):
            continue
        size = os.path.getsize(full)
        digest = sha256(full)
        ext = os.path.splitext(fn)[1].lower().lstrip(".")
        rows.append({
            "relative_path": rel.replace(os.sep, "/"),
            "category": classify(rel),
            "source": SOURCE_URLS.get(rel.replace(os.sep, "/"), "") or derived_source(rel.replace(os.sep, "/")),
            "file_type": ext or "(none)",
            "size_bytes": size,
            "sha256": digest,
            "retrieved_utc": "2026-12-01" if rel.replace(os.sep,'/').startswith(("sources/","tools/","documentation/")) else "2026-12-01",
        })

rows.sort(key=lambda r: r["relative_path"])

with open(f"{ROOT}/manifests/file-manifest.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["relative_path", "category", "source", "file_type", "size_bytes", "sha256", "retrieved_utc"])
    w.writeheader()
    w.writerows(rows)

meta = {
    "phase": "hf-objects-phase-1",
    "generated_utc": "2026-12-01",
    "root": "research/hf-objects/phase-1",
    "file_count": len(rows),
    "total_bytes": sum(r["size_bytes"] for r in rows),
    "files": rows,
}
with open(f"{ROOT}/manifests/file-manifest.json", "w") as f:
    json.dump(meta, f, indent=2)
    f.write("\n")

print("files:", len(rows), "bytes:", meta["total_bytes"])
