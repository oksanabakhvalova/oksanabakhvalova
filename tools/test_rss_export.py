"""Regression tests for the one canonical RSS generator (no network)."""
import unittest
from generate_blog_indexes import BASE, rss_body, rss_target

class RssExportTests(unittest.TestCase):
    def test_links_and_media(self):
        url = BASE + "/blog/marketing-ai-news-2027-01-04/"
        html = '''<p class="lead">Intro</p><article id="article"><script type="application/ld+json">{}</script>
        <nav><a href="#x">Navigation</a></nav><section><h2>Title</h2><p>''' + "A" * 550 + '''
        <a href="/ai-training/?q=1&amp;utm_source=old#price">Service</a>
        <a href="https://example.org/a?x=1&amp;y=2">Source</a></p>
        <figure><img src="/images/a.png" alt="Example"/><figcaption>Caption</figcaption></figure>
        <table><thead><tr><th>Topic</th><th>Value</th></tr></thead><tbody><tr><td>A</td><td>B</td></tr></tbody></table>
        </section><aside class="journal-author">Author UI</aside></article>'''
        out = rss_body(html, url)
        self.assertIn("utm_campaign=weekly-news-2027-01-04", out)
        self.assertIn("q=1&amp;utm_source=dzen", out)
        self.assertIn("utm_content=article#price", out)
        self.assertIn("https://example.org/a?x=1&amp;y=2", out)
        self.assertIn('<img src="' + BASE + '/images/a.png"', out)
        self.assertIn("<strong>Topic:</strong> A; <strong>Value:</strong> B", out)
        self.assertNotIn("Navigation", out)
        self.assertNotIn("Author UI", out)
        self.assertNotIn("<table", out)
        self.assertNotIn("utm_source=old", out)
        self.assertEqual(out, rss_body(html, url))

    def test_inline_image_rejected(self):
        with self.assertRaises(ValueError):
            rss_body('<article id="article"><p>' + "A" * 550 + '<img src="data:image/png;base64,AAAA"/></p></article>', BASE + "/blog/a/")

    def test_external_host_not_rewritten(self):
        self.assertEqual(rss_target("https://oksanabakhvalova.ru.example.org/a", BASE, "a", True), "https://oksanabakhvalova.ru.example.org/a")

if __name__ == "__main__":
    unittest.main()
