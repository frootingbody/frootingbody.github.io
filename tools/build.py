"""Turns everything in content/ into the finished site in _site/.  Run:  python tools/build.py"""
import html, json, re, shutil, subprocess, sys
from pathlib import Path
import markdown, yaml
from PIL import Image, ImageOps, ImageStat
try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass

ROOT = Path(__file__).resolve().parent.parent
CONTENT, OUT = ROOT / "content", ROOT / "_site"
PICTURES = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".tif", ".tiff"}
MOVING = {".mp4", ".mov", ".m4v", ".webm", ".gif"}
SERIES = {"shape-form-tangibility": "Shape / Form / Tangibility", "flor-et-faune": "Flor et Faune"}


def warn(message):
    print(f"::warning::{message}")


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "untitled"


def read_page(path):
    """Split a file into its settings (between the --- lines) and its text."""
    match = re.match(r"---\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|$)(.*)", path.read_text("utf-8"), re.S)
    return (yaml.safe_load(match[1]) or {}, match[2].strip("\r\n")) if match else ({}, path.read_text("utf-8"))


def poem_html(text):
    """Keep every line break and indent exactly as typed."""
    def line(raw):
        body = raw.replace("\t", "    ")
        indent = len(body) - len(body.lstrip(" "))
        body = re.sub(r"\\([\\`*_{}\[\]()#+\-.!>~|])", lambda m: f"&#{ord(m[1])};", html.escape(body.strip(" "), quote=False))
        body = re.sub(r"!\[(.*?)\]\((.*?)\)", r'<img src="\2" alt="\1">', body)
        body = re.sub(r"\[(.*?)\]\((.*?)\)", r'<a href="\2">\1</a>', body)
        body = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", body)
        body = re.sub(r"\*(.+?)\*", r"<em>\1</em>", body)
        return "&nbsp;" * indent + re.sub(r"  +", lambda m: "&nbsp;" * len(m[0]), body)
    stanzas = re.split(r"\n[ \t]*\n", text.replace("\r\n", "\n"))
    return "".join("<p>" + "<br>".join(map(line, s.split("\n"))) + "</p>" for s in stanzas if s.strip())


def web_image(source, target, longest, quality=84):
    """Save a smaller copy, turned the right way up and without camera or location details."""
    with Image.open(source) as original:
        picture = ImageOps.exif_transpose(original)
        clear = picture.mode in ("RGBA", "LA", "P") and "transparency" in picture.info or picture.mode in ("RGBA", "LA")
        picture = picture.convert("RGBA" if clear else "RGB")
        picture.thumbnail((longest, longest), Image.LANCZOS)
        target = target.with_suffix(".webp" if clear else ".jpg")
        target.parent.mkdir(parents=True, exist_ok=True)
        picture.save(target, quality=quality)
        return target, picture.size


def ffmpeg(source, target, *options):
    target.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(source), *options, str(target)], check=True)
    return target


def link(path):
    return path.relative_to(OUT).as_posix()


def text_images(page):
    """Shrink pictures used inside writing and point the page at the copies."""
    def swap(match):
        source = ROOT / match[1].lstrip("/")
        if not source.is_file():
            return match[0]
        try:
            return f'src="{link(web_image(source, OUT / "img" / "writing" / slugify(source.stem), 1600)[0])}"'
        except Exception as problem:
            warn(f"Skipped picture {source.name}: {problem}")
            return match[0]
    return re.sub(r'src="(/?content/images/[^"]+)"', swap, page)


def load_writing():
    pieces = []
    for kind in ("poetry", "essays"):
        for path in sorted((CONTENT / kind).glob("*.md")):
            try:
                meta, body = read_page(path)
                date = str(meta.get("date") or path.name[:10])[:10]
                page = poem_html(body) if kind == "poetry" else markdown.markdown(body, extensions=["extra", "sane_lists"])
                slug = re.sub(r"^\d{4}-\d\d-\d\d-", "", path.stem)
                pieces.append(dict(id="read-" + slugify(slug), kind=kind, title=str(meta.get("title") or slug),
                                   date=date, link=meta.get("link") or "", html=text_images(page)))
            except Exception as problem:
                warn(f"Skipped {path.name}: {problem}")
    return sorted(pieces, key=lambda p: p["date"], reverse=True)


def load_photos():
    folder = CONTENT / "photos"
    read = lambda name: json.loads((folder / name).read_text("utf-8")) if (folder / name).exists() else {}
    words, order, photos = read("descriptions.json"), read("order.json"), []
    for series in sorted(p for p in folder.iterdir() if p.is_dir()):
        label = SERIES.get(series.name, series.name.replace("-", " ").replace("_", " ").capitalize())
        known = {name: i for i, name in enumerate(order.get(series.name, []))}
        files = [p for p in series.iterdir() if p.suffix.lower() in PICTURES]
        # new photos first (by name), then the original order
        for place, path in enumerate(sorted(files, key=lambda p: (p.name in known, known.get(p.name, 0), p.name))):
            try:
                base = OUT / "img" / series.name / slugify(path.stem + path.suffix)
                small, size = web_image(path, base.with_name(base.name + "-small"), 900, 80)
                large, _ = web_image(path, base.with_name(base.name + "-large"), 2000)
                with Image.open(small) as copy:
                    light = round(ImageStat.Stat(copy.convert("L")).mean[0])
                named = "" if re.fullmatch(r"(img|dsc|dscn|pxl)?[\d_\- ]*(edit(ed)?)?", path.stem, re.I) else re.sub(r"[-_]+", " ", path.stem)
                photos.append(dict(small=link(small), large=link(large), w=size[0], h=size[1], series=label, place=place, light=light,
                                   alt=words.get(path.name) or named or f"Photograph from {label}"))
            except Exception as problem:
                warn(f"Skipped photo {path.name}: {problem}")
    return sorted(photos, key=lambda p: (p["place"], p["series"]))  # mixes the series on the main wall


def split_date(name):
    """Read a date at the start of a file name (2026-10-31, 2026-10 or 10-31-2026) and return it with the rest."""
    match = re.match(r"(\d{4})-(\d\d?)(?:-(\d\d?))?(?=[-_ ]|$)[-_ ]*(.*)", name)
    if match:
        year, month, day, rest = match.groups()
    else:
        match = re.match(r"(\d\d?)-(\d\d?)-(\d{4})(?=[-_ ]|$)[-_ ]*(.*)", name)
        if not match:
            return (0, 0, 0), name
        month, day, year, rest = match.groups()
    return (int(year), int(month), int(day or 0)), rest


def load_animations():
    files = [p for p in (CONTENT / "animations").iterdir() if p.suffix.lower() in PICTURES | MOVING]
    art = []
    for path in sorted(files, key=lambda p: (split_date(p.stem)[0], p.name), reverse=True):
        base = OUT / "art" / slugify(path.stem + path.suffix)
        title = re.sub(r"[-_]+", " ", split_date(path.stem)[1]).strip()
        try:
            if path.suffix.lower() in MOVING:
                fit = "scale='min(1280,iw)':'min(1280,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2"
                video = ffmpeg(path, base.with_suffix(".mp4"), "-vf", fit + ",format=yuv420p", "-c:v", "libx264", "-crf", "23",
                               "-c:a", "aac", "-movflags", "+faststart")
                poster = ffmpeg(video, base.with_suffix(".jpg"), "-frames:v", "1", "-update", "1")
                art.append(dict(video=link(video), image=link(poster), title=title))
            else:
                art.append(dict(image=link(web_image(path, base, 2000)[0]), title=title))
        except Exception as problem:
            warn(f"Skipped {path.name}: {problem}")
    return art


def load_brain(name):
    """A small looping copy of the chosen animation or drawing, plus a still for people who turn motion off."""
    source = CONTENT / "animations" / Path(name or "").name
    if not name or not source.is_file():
        if name:
            warn(f"The brain is set to {name}, but that file is not in content/animations")
        return {}
    base = OUT / "art" / "brain"
    try:
        if source.suffix.lower() in MOVING:
            crop = "scale=1030:500:force_original_aspect_ratio=increase,crop=1030:500"
            loop = ffmpeg(source, base.with_suffix(".webp"), "-t", "8", "-vf", "fps=15," + crop, "-an", "-loop", "0", "-quality", "70")
            still = ffmpeg(source, base.with_suffix(".jpg"), "-vf", crop, "-frames:v", "1", "-update", "1")
            return dict(moving=link(loop), still=link(still))
        still = link(web_image(source, base, 900)[0])
        return dict(moving=still, still=still)
    except Exception as problem:
        warn(f"Could not use {source.name} in the brain: {problem}")
        return {}


def build():
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir()
    for name in ("poetry", "essays", "photos", "animations", "images"):
        (CONTENT / name).mkdir(parents=True, exist_ok=True)
    settings = yaml.safe_load((CONTENT / "settings.yml").read_text("utf-8")) or {}
    about, about_text = read_page(CONTENT / "about.md")
    data = dict(writing=load_writing(), photos=load_photos(), art=load_animations(), brain=load_brain(settings.get("brain")),
                mouth=[str(m) for m in settings.get("mouth") or [] if m], tagline=settings.get("tagline") or "",
                about=dict(title=about.get("title") or "About", html=text_images(markdown.markdown(about_text, extensions=["extra"]))))
    page = (ROOT / "template" / "index.html").read_text("utf-8")
    page = page.replace("__NAME__", html.escape(settings.get("name") or "My site"))
    page = page.replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
    (OUT / "index.html").write_text(page, "utf-8")
    shutil.copytree(ROOT / "template" / "face", OUT / "face")
    (OUT / ".nojekyll").touch()
    size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file()) / 1e6
    print(f"{len(data['writing'])} pieces, {len(data['photos'])} photos, {len(data['art'])} illustrations or animations. Site size {size:.0f} MB of 1,000.")
    if size > 800:
        warn(f"The site is {size:.0f} MB. GitHub Pages allows 1,000 MB.")


if __name__ == "__main__":
    build()
