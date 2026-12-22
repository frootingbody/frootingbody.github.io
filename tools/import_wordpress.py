"""Copies every post, the About page and all photographs from the old WordPress site into content/.
It never overwrites anything you have edited here. Safe to run more than once."""
import html, json, re, sys, time, urllib.request
from io import BytesIO
from pathlib import Path
import yaml
from bs4 import BeautifulSoup
from markdownify import markdownify
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
API = "https://public-api.wordpress.com/rest/v1.1/sites/collectedbeing.wordpress.com/posts/"
BREAK = "QQLINEBREAKQQ"
problems = []


def fetch(url):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (site importer)"}), timeout=60) as reply:
                return reply.read()
        except Exception as error:
            last = error
            time.sleep(2 * attempt + 1)
    raise last


def fetch_posts(kind):
    posts, page = [], 1
    while True:
        batch = json.loads(fetch(f"{API}?number=100&page={page}&type={kind}"))
        posts += batch["posts"]
        if not batch["posts"] or len(posts) >= batch["found"]:
            return posts
        page += 1


def original_url(url):
    """The full-size address behind a resized WordPress picture."""
    url = html.unescape(url).split("?")[0]
    return re.sub(r"^https?://i\d\.wp\.com/", "https://", url)


def save_picture(url, target):
    data = fetch(original_url(url) + "?w=2400")
    with Image.open(BytesIO(data)) as picture:
        picture.verify()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)


def is_starter(path):
    return not path.exists() or bool(re.match(r"---\n(?:.*\n)*?starter: true\n", path.read_text("utf-8")))


def plain(text):
    return re.sub(r"[\W_]+", "", text)


def to_markdown(post, poem):
    soup = BeautifulSoup(post["content"], "html.parser")
    for extra in soup.select("script, style, .sharedaddy, .jp-relatedposts, #jp-post-flair, .wpcnt"):
        extra.decompose()
    words = plain(soup.get_text())
    feature = post.get("featured_image")
    used = [original_url(i.get("data-orig-file") or i.get("src") or "") for i in soup.find_all("img")]
    if feature and original_url(feature) not in used:
        soup.insert(0, soup.new_tag("img", src=feature, alt=""))
    for image in soup.find_all("img"):
        url = original_url(image.get("data-orig-file") or image.get("src") or "")
        name = re.sub(r"[^\w.-]+", "-", url.rsplit("/", 1)[-1])
        try:
            if not (CONTENT / "images" / name).exists():
                save_picture(url, CONTENT / "images" / name)
            image.attrs = {"src": f"content/images/{name}", "alt": image.get("alt") or ""}
        except Exception as error:
            problems.append(f"{post['title']}: picture {url} ({error})")
            image.decompose()
    for block in soup.find_all("pre"):
        block.name = "p"
        for part in list(block.find_all(string=True)):
            part.replace_with(part.replace("\n", BREAK).replace("  ", "\u00a0\u00a0"))
    for caption in soup.find_all("figcaption"):
        caption.name = "em"
        caption.insert_before(BREAK)
    for figure in soup.find_all("figure"):
        figure.name = "p"
    for tag in soup.find_all("br"):
        tag.replace_with(BREAK)
    text = markdownify(str(soup), heading_style="ATX", bullets="-", keep_inline_images_in=["a", "h1", "h2", "h3", "figure", "figcaption", "td"])
    text = re.sub(r"[ \n]*" + BREAK + r"[ \n]*", "\n" if poem else "  \n", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip("\n")
    after = plain(re.sub(r"!\[.*?\]\(.*?\)|\]\(.*?\)", "", text))
    if abs(len(after) - len(words)) > max(3, len(words) * .01):
        problems.append(f"{post['title']}: please compare with the original, {len(words)} letters became {len(after)}")
    return text


def write_page(path, meta, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("---\n" + yaml.safe_dump(meta, allow_unicode=True, sort_keys=False) + "---\n" + text + "\n", "utf-8")


def import_writing():
    count = 0
    for post in fetch_posts("post"):
        poem = any(name.lower() == "poetry" for name in post["categories"])
        path = CONTENT / ("poetry" if poem else "essays") / f"{post['date'][:10]}-{post['slug']}.md"
        if is_starter(path):
            write_page(path, dict(title=html.unescape(post["title"]), date=post["date"][:10]), to_markdown(post, poem))
            count += 1
    for page in fetch_posts("page"):
        if page["slug"] == "about" and is_starter(CONTENT / "about.md"):
            write_page(CONTENT / "about.md", dict(title="About"), to_markdown(page, False))
    print(f"Imported {count} pieces of writing")


def import_photos():
    order, count = json.loads((ROOT / "tools" / "wordpress-photos.json").read_text("utf-8")), 0
    for series, urls in order.items():
        for url in urls:
            target = CONTENT / "photos" / series / url.rsplit("/", 1)[-1]
            if target.exists():
                with Image.open(target) as picture:
                    if max(picture.size) > 800:   # already the good copy
                        continue
            try:
                save_picture(url, target)
                count += 1
            except Exception as error:
                problems.append(f"photo {url} ({error})")
    names = {series: [u.rsplit("/", 1)[-1] for u in urls] for series, urls in order.items()}
    (CONTENT / "photos" / "order.json").write_text(json.dumps(names, indent=1))
    print(f"Imported {count} photographs")


if __name__ == "__main__":
    for step in (import_writing, import_photos):
        try:
            step()
        except Exception as error:
            problems.append(f"{step.__name__}: {error}")
    for problem in problems:
        print(f"::warning::{problem}")
    if not problems:
        (CONTENT / "import-pending").unlink(missing_ok=True)
