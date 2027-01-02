"""Generate RSS and sitemap from canonical public HTML pages. Python 3, no dependencies."""
from pathlib import Path
from html.parser import HTMLParser
from datetime import datetime, timezone, timedelta
from email.utils import format_datetime
from html import escape, unescape
import re
import json
import xml.etree.ElementTree as ET
import argparse

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://oksanabakhvalova.ru"
ATOM = "http://www.w3.org/2005/Atom"
SM = "http://www.sitemaps.org/schemas/sitemap/0.9"


# RSS uses the same canonical editorial HTML as the site. No second feed or
# independent copy of the article. The source HTML is never rewritten here.
CONTENT_NS = "http://purl.org/rss/1.0/modules/content/"
RSS_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input",
            "link", "meta", "param", "source", "track", "wbr"}
RSS_INLINE = {"a", "b", "strong", "em", "i", "s", "del", "u", "span",
              "code", "small", "sup", "sub", "br", "img"}
RSS_SKIP = {"script", "style", "nav", "noscript", "form", "button", "iframe"}
RSS_IMAGES = {".png": "image/png", ".jpg": "image/jpeg",
              ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}

class RssNode:
    def __init__(self, tag, attrs=()):
        self.tag, self.attrs, self.children = tag, dict(attrs), []

class RssFragment(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.root = RssNode("root")
        self.stack = [self.root]
        self.feed(source)
        self.close()
        if len(self.stack) != 1:
            raise ValueError("Unclosed editorial HTML in RSS")

    def handle_starttag(self, tag, attrs):
        node = RssNode(tag, attrs)
        self.stack[-1].children.append(node)
        if tag not in RSS_VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in RSS_VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag in RSS_VOID:
            return
        if len(self.stack) == 1 or self.stack[-1].tag != tag:
            raise ValueError(f"Unbalanced editorial tag in RSS: {tag}")
        self.stack.pop()

    def handle_data(self, data):
        self.stack[-1].children.append(data)

def rss_descendants(node, tag):
    for child in node.children:
        if isinstance(child, RssNode):
            if child.tag == tag:
                yield child
            yield from rss_descendants(child, tag)

def rss_plain(node):
    if isinstance(node, str):
        return node
    return "".join(rss_plain(c) for c in node.children)

def rss_target(raw, url, campaign, track=False):
    from urllib.parse import urljoin, urlsplit, unquote_plus, urlencode, urlunsplit
    if not raw:
        return None
    target = urljoin(url, raw.strip())
    p = urlsplit(target)
    if p.scheme not in ("http", "https") or not p.netloc or p.username or p.password:
        return None
    if track and p.hostname == urlsplit(BASE).hostname and p.port in (None, 80, 443):
        fields = [x for x in p.query.split("&") if x and
                  not unquote_plus(x.split("=", 1)[0]).lower().startswith("utm_")]
        fields.append(urlencode({"utm_source": "dzen", "utm_medium": "referral",
                                "utm_campaign": campaign, "utm_content": "article"}))
        target = urlunsplit(("https", urlsplit(BASE).netloc, p.path, "&".join(fields), p.fragment))
    return target

def rss_body(source, url):
    slug = url.rstrip("/").rsplit("/", 1)[-1]
    campaign = "weekly-news-" + slug[len("marketing-ai-news-"):] if slug.startswith("marketing-ai-news-") else slug
    matches = re.findall(r'<article\b[^>]*\bid="article"[^>]*>([\s\S]*?)</article>', source)
    if len(matches) != 1:
        raise ValueError(f"{url}: expected one editorial article for RSS")
    # JSON-LD belongs to the website, not to the exported article.
    fragment = re.sub(r'<script\b[^>]*>[\s\S]*?</script\s*>', "", matches[0], flags=re.I)
    root = RssFragment(fragment).root

    def skip(n):
        return n.tag in RSS_SKIP or n.attrs.get("aria-hidden") == "true" or (
            n.tag == "aside" and "journal-author" in (n.attrs.get("class") or "").split())

    def inline(nodes):
        parts = []
        prev = None
        for n in nodes:
            if isinstance(n, RssNode) and skip(n):
                continue
            if isinstance(n, RssNode) and n.tag == "span" and prev in ("strong", "b"):
                parts.append(" ")
            parts.append(render(n))
            prev = n.tag if isinstance(n, RssNode) else None
        return "".join(parts)

    def flow(nodes):
        result, pending = [], []
        def flush():
            if pending:
                value = inline(pending).strip()
                if value:
                    result.append("<p>" + value + "</p>")
                pending.clear()
        for n in nodes:
            if isinstance(n, str) or n.tag in RSS_INLINE:
                pending.append(n)
            elif not skip(n):
                flush()
                result.append(render(n))
        flush()
        return "".join(result)

    def table(n):
        rows = list(rss_descendants(n, "tr"))
        headers, values = [], []
        for row in rows:
            cells = [c for c in row.children if isinstance(c, RssNode) and c.tag in ("th", "td")]
            if not cells:
                continue
            if any(c.attrs.get("rowspan", "1") != "1" or c.attrs.get("colspan", "1") != "1" for c in cells):
                raise ValueError(f"{url}: RSS table with merged cells requires explicit editorial treatment")
            if all(c.tag == "th" for c in cells):
                headers = [rss_plain(c).strip() for c in cells]
                continue
            labels = []
            for i, c in enumerate(cells):
                label = c.attrs.get("data-label") or (headers[i] if i < len(headers) else "")
                value = inline(c.children).strip()
                labels.append(("<strong>" + escape(label, quote=False) + ":</strong> " if label else "") + value)
            values.append("<li>" + "; ".join(labels) + "</li>")
        caption = next(rss_descendants(n, "caption"), None)
        head = "<p><strong>" + inline(caption.children) + "</strong></p>" if caption else ""
        if not values:
            raise ValueError(f"{url}: empty RSS table")
        return head + "<ul>" + "".join(values) + "</ul>"

    def render(n):
        if isinstance(n, str):
            return escape(n, quote=False)
        if skip(n):
            return ""
        tag = n.tag
        if tag == "a":
            href = rss_target(n.attrs.get("href"), url, campaign, track=True)
            value = inline(n.children)
            return '<a href="' + escape(href, quote=True) + '">' + value + "</a>" if href else value
        if tag == "img":
            raw = n.attrs.get("src") or ""
            if raw.lower().startswith("data:"):
                raise ValueError(f"{url}: move embedded image into a canonical public image file")
            src = rss_target(raw, url, campaign)
            if not src or not src.startswith("https://"):
                raise ValueError(f"{url}: RSS image needs a public HTTPS address")
            return '<img src="' + escape(src, quote=True) + '" alt="' + escape(n.attrs.get("alt") or "", quote=True) + '"/>'
        if tag == "table":
            return table(n)
        if tag in ("figure",):
            if list(rss_descendants(n, "img")):
                images = "".join(render(i) for i in rss_descendants(n, "img"))
                captions = "".join("<figcaption>" + inline(c.children) + "</figcaption>" for c in rss_descendants(n, "figcaption"))
                return "<figure>" + images + captions + "</figure>"
            return flow(n.children)
        if tag in ("figcaption", "summary", "caption"):
            return "<p><strong>" + inline(n.children) + "</strong></p>"
        if tag == "pre":
            return "<p>" + escape(rss_plain(n), quote=False).replace("\r\n", "\n").replace("\n", "<br/>") + "</p>"
        if tag in ("br", "hr"):
            return "<br/>"
        if tag in ("p", "h2", "h3", "blockquote", "ul", "ol", "li", "strong", "em", "b", "i", "s", "u"):
            return "<" + tag + ">" + inline(n.children) + "</" + tag + ">"
        if tag == "del":
            return "<s>" + inline(n.children) + "</s>"
        if tag in ("span", "code", "small", "sup", "sub"):
            return inline(n.children)
        if tag in ("h1", "h4", "h5", "h6"):
            return "<h3>" + inline(n.children) + "</h3>"
        if tag in ("root", "article", "section", "div", "aside", "details"):
            return flow(n.children)
        raise ValueError(f"{url}: unsupported editorial tag for RSS: {tag}")

    lead = re.findall(r'<p class="lead">([\s\S]*?)</p>', source)
    intro = flow(RssFragment(lead[0]).root.children) if lead else ""
    body = intro + flow(root.children)
    if len(unescape(re.sub(r"<[^>]+>", "", body)).strip()) < 500:
        raise ValueError(f"{url}: full RSS text is missing")
    return body

def rss_cover(page, url):
    from urllib.parse import urlsplit, unquote
    cover = rss_target(page.og_image, url, "")
    if not cover or not cover.startswith(BASE + "/"):
        raise ValueError(f"{url}: missing public site cover")
    path = (ROOT / unquote(urlsplit(cover).path.lstrip("/"))).resolve()
    if ROOT not in path.parents or not path.is_file() or path.suffix.lower() not in RSS_IMAGES:
        raise ValueError(f"{url}: cover not found or unsupported: {cover}")
    return {"url": cover, "type": RSS_IMAGES[path.suffix.lower()], "length": str(path.stat().st_size)}

TAG_SLUGS = {"Маркетинг": "marketing", "Искусственный интеллект": "ai", "Веб-разработка": "web", "SMM": "smm", "SEO": "seo", "UX": "ux", "Образование": "education"}

def tag_links(keywords):
    links = []
    for keyword in keywords:
        normalized = keyword.replace("\u00a0", " ").replace("\u2011", "-").strip()
        if normalized == "ИИ":
            normalized = "Искусственный интеллект"
        if normalized not in TAG_SLUGS:
            raise ValueError(f"Unknown blog tag: {normalized!r}")
        label = escape(normalized.replace("-", "\u2011").replace(" ", "\u00a0"))
        slug = TAG_SLUGS[normalized]
        links.append(f'<a href="/blog/?tag={slug}" data-blog-tag="{slug}">{label}</a>')
    return ' <span aria-hidden="true">·</span> '.join(links)

class Page(HTMLParser):
    def __init__(self, path):
        super().__init__(convert_charrefs=True)
        self.canonical = None
        self.og_image = None
        self.noindex = False
        self.home_ctas = 0
        self.redirect_target = None
        self.data = []
        self.reading = False
        self.buffer = []
        source = path.read_text(encoding="utf-8")
        self.feed(source)
        if not self.noindex and re.search(r"\{\{[A-Z_]+\}\}", source):
            raise ValueError(f"{path}: unresolved template field")
        self.close()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "a" and a.get("data-article-home") == "true" and a.get("href") == "/":
            self.home_ctas += 1
        if tag == "link" and "canonical" in a.get("rel", "").split():
            self.canonical = a.get("href")
        if tag == "meta" and a.get("property", "").lower() == "og:image":
            self.og_image = a.get("content")
        if tag == "meta" and a.get("http-equiv", "").lower() == "refresh":
            redirect = re.fullmatch(r"\s*0\s*;\s*url\s*=\s*(.+?)\s*", a.get("content", ""), re.I)
            if redirect:
                self.redirect_target = redirect.group(1)
        if tag == "meta" and a.get("name", "").lower() == "robots":
            self.noindex = "noindex" in a.get("content", "").lower()
        if tag == "script" and a.get("type") == "application/ld+json":
            self.reading = True
            self.buffer = []

    def handle_data(self, data):
        if self.reading:
            self.buffer.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self.reading:
            obj = json.loads("".join(self.buffer))
            self.data.extend(obj.get("@graph", [obj]) if isinstance(obj, dict) else obj)
            self.reading = False

def add(parent, tag, value):
    ET.SubElement(parent, tag).text = str(value)

def generate():
    pages, articles, redirects, article_outputs = {}, {}, {}, {}
    rss_payloads = {}
    for path in sorted(ROOT.rglob("index.html")):
        relative = path.relative_to(ROOT)
        if any(p.startswith(".") or p in {"tools", "templates", "node_modules", "_site", "drafts"} for p in relative.parts):
            continue
        page = Page(path)
        if page.noindex:
            continue
        if not page.canonical:
            raise ValueError(f"{relative}: missing canonical")
        expected = BASE + "/" + (relative.parent.as_posix() + "/" if relative.parent != Path(".") else "")
        if page.canonical != expected and page.redirect_target == page.canonical and page.canonical.startswith(BASE + "/"):
            redirects[expected] = page.canonical
            continue
        if page.canonical != expected:
            raise ValueError(f"{relative}: canonical {page.canonical!r}, expected {expected!r}")
        if expected in pages:
            raise ValueError(f"Duplicate URL: {expected}")
        pages[expected] = None
        if relative.parts[0] == "blog" and len(relative.parts) > 2:
            if page.home_ctas != 1:
                raise ValueError(f"{relative}: expected exactly one article home CTA (data-article-home=true, href=/)")
            article = next((x for x in page.data if x.get("@type") in ("Article", "BlogPosting")), None)
            if article is None:
                raise ValueError(f"{relative}: missing Article metadata")
            # Synchronize explicit publisher text with the visible editorial sections.
            source = path.read_text(encoding="utf-8")
            sections = re.findall(r'<section\b[^>]*class="journal-step"[^>]*>[\s\S]*?</section>', source)
            content = " ".join(unescape(re.sub(r"<[^>]+>", " ", re.sub(r'<div class="journal-prompt-controls"[^>]*>[\s\S]*?</div>', "", section)))
                               for section in sections if 'id="updates"' not in section)
            content = re.sub(r"\s+", " ", content).strip()
            if len(content) <= 500:
                raise ValueError(f"{relative}: publisher text must exceed 500 characters")
            article["text"] = content
            if article.get("@id") != expected + "#article" or article.get("url") != expected + "#article":
                raise ValueError(f"{relative}: publisher article ID/URL mismatch")
            def update_publisher(match):
                data = json.loads(match.group(1))
                if data.get("@type") not in ("Article", "BlogPosting"):
                    return match.group(0)
                data["text"] = content
                return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c") + "</script>"
            scripts = re.findall(r'<script type="application/ld\+json">([\s\S]*?)</script>', source)
            if sum(json.loads(x).get("@type") in ("Article", "BlogPosting") for x in scripts) != 1:
                raise ValueError(f"{relative}: expected one standalone Article/BlogPosting JSON-LD")
            source = re.sub(r'<script type="application/ld\+json">([\s\S]*?)</script>', update_publisher, source)
            keywords = article.get("keywords", [])
            if isinstance(keywords, str):
                keywords = [x.strip() for x in keywords.split(",")]
            source, kicker_count = re.subn(r'(<p class="journal-kicker">)[\s\S]*?(</p>)',
                lambda m: m.group(1) + tag_links(keywords) + m.group(2), source, count=1)
            if kicker_count != 1:
                raise ValueError(f"{relative}: missing article tag kicker")
            article_outputs[relative.as_posix()] = source.encode("utf-8")
            for key in ("headline", "description", "datePublished", "dateModified"):
                if not article.get(key):
                    raise ValueError(f"{relative}: missing {key}")
            published = datetime.fromisoformat(article["datePublished"])
            modified = datetime.fromisoformat(article["dateModified"])
            if modified.date() < published.date():
                raise ValueError(f"{relative}: dateModified precedes datePublished")
            if published.tzinfo is None:
                published = published.replace(tzinfo=timezone(timedelta(hours=3)))
            pages[expected] = modified.date().isoformat()
            articles[expected] = (article, published)
            rss_payloads[expected] = (rss_body(source, expected), rss_cover(page, expected))
    for source, target in redirects.items():
        if target not in pages:
            raise ValueError(f"Redirect {source} has no canonical target: {target}")
    if not pages or not articles:
        raise ValueError("No pages or articles found; refusing to replace indexes")

    ET.register_namespace("atom", ATOM)
    ET.register_namespace("content", CONTENT_NS)
    rss = ET.Element("rss", version="2.0")
    ch = ET.SubElement(rss, "channel")
    add(ch, "title", "Экспертные статьи Оксаны Бахваловой")
    add(ch, "link", BASE + "/blog/")
    add(ch, "description", "Практика маркетинга, искусственного интеллекта, публичных выступлений и цифровых проектов.")
    add(ch, "language", "ru")
    ET.SubElement(ch, f"{{{ATOM}}}link", href=BASE + "/feed.xml", rel="self", type="application/rss+xml")
    for url, (article, published) in sorted(articles.items(), key=lambda x: (x[1][1], x[0]), reverse=True):
        item = ET.SubElement(ch, "item")
        add(item, "title", article["headline"])
        add(item, "link", url)
        ET.SubElement(item, "guid", isPermaLink="true").text = url
        add(item, "description", article["description"])
        body, cover = rss_payloads[url]
        add(item, f"{{{CONTENT_NS}}}encoded", body)
        ET.SubElement(item, "enclosure", **cover)
        add(item, "pubDate", format_datetime(published))
        keywords = article.get("keywords", [])
        if isinstance(keywords, str):
            keywords = [x.strip() for x in keywords.split(",")]
        for keyword in keywords:
            if keyword:
                add(item, "category", keyword)
        add(item, "category", "format-article")

    sitemap = ET.Element("urlset", xmlns=SM)
    for url, modified in sorted(pages.items()):
        node = ET.SubElement(sitemap, "url")
        add(node, "loc", url)
        if modified:
            add(node, "lastmod", modified)

    def serialize(root):
        ET.indent(root, space="  ")
        return ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"

    blog = (ROOT / "blog/index.html").read_text(encoding="utf-8")
    ordered = sorted(articles.items(), key=lambda x: (x[1][1], x[0]), reverse=True)
    cards = []
    items = []
    months = "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split()
    def typography(value):
        return escape(re.sub(r"(?<![\w-])([ВвКкСсУуОоИиАа]|[Нн]а|[Пп]о|[Дд]о|[Ии]з|[Зз]а|[Оо]т|[Нн]е|[Нн]о|[Дд]ля|[Бб]ез|[Пп]ри|[Пп]од) (?=\S)", lambda m: m.group(1) + "\u00a0", value), quote=True)
    for position, (url, (article, published)) in enumerate(ordered, 1):
        path = escape(url[len(BASE):], quote=True)
        title = typography(article["headline"])
        if article["headline"].replace("\u00a0", " ") in ("Новости недели 7–13 декабря 2026 года", "Новости недели 14–20 декабря 2026 года", "Новости недели 21–27 декабря 2026 года"):
            # Preserve the headline text while moving the complete date to the next line.
            range_text = article["headline"].split()[2]
            title = "Новости\u00a0недели" + '<span class="news-date-line">' + range_text + "\u00a0декабря\u00a02026\u00a0года" + "</span>"
        description = typography(article["description"])
        keywords = article.get("keywords", [])
        if isinstance(keywords, str):
            keywords = [x.strip() for x in keywords.split(",")]
        # Display categories as indivisible labels; leave RSS and schema keywords unchanged.
        label = tag_links(keywords)
        date = f"{published.day} {months[published.month-1]} {published.year}"
        tags = " ".join(TAG_SLUGS[k.replace("\u00a0", " ").replace("\u2011", "-").strip()] for k in keywords)
        content_types = ("news" if "/marketing-ai-news-" in url else "article case" if any(slug in url for slug in ("/website-with-chatgpt/", "/chatgpt-projects-and-automation/")) else "article")
        type_label = "Новости" if content_types == "news" else "Статья · Кейс" if content_types == "article case" else "Статья"
        cards.append(f'<article class="journal-card" data-blog-tags="{tags}" data-content-types="{content_types}"><p class="journal-content-type">{type_label}</p><p class="journal-kicker">{label}</p><h3><a href="{path}">{title}</a></h3><p>{description}</p><p class="journal-byline"><time datetime="{published.date().isoformat()}">{date}</time></p><div class="actions"><a class="button" href="{path}">Читать статью</a></div></article>')
        items.append({"@type": "ListItem", "position": position, "url": url, "name": article["headline"]})
    start, end = "<!-- ARTICLES:START -->", "<!-- ARTICLES:END -->"
    if blog.count(start) != 1 or blog.count(end) != 1:
        raise ValueError("Missing or repeated catalog markers")
    before, remainder = blog.split(start)
    _, after = remainder.split(end)
    blog = before + start + "\n" + "\n".join(cards) + "\n" + end + after
    def update_collection(match):
        data = json.loads(match.group(1))
        if data.get("@type") != "CollectionPage":
            return match.group(0)
        data["mainEntity"] = {"@type": "ItemList", "itemListElement": items}
        return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c") + "</script>"
    blog, count = re.subn(r'<script type="application/ld\+json">([\s\S]*?)</script>', update_collection, blog)
    if count != 1:
        raise ValueError("Expected one catalog JSON-LD script")
    return {**article_outputs, "feed.xml": serialize(rss), "sitemap.xml": serialize(sitemap), "blog/index.html": blog.encode("utf-8")}, len(pages), len(articles)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check generated files without writing")
    args = parser.parse_args()
    outputs, pages, articles = generate()
    stale = []
    for name, data in outputs.items():
        target = ROOT / name
        if args.check:
            if not target.exists() or target.read_bytes() != data:
                stale.append(name)
        elif not target.exists() or target.read_bytes() != data:
            target.write_bytes(data)
    if stale:
        raise SystemExit("Outdated: " + ", ".join(stale))
    print(f"{pages} pages, {articles} articles")
