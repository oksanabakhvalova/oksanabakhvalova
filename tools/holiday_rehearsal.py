"""Holiday rehearsal: only disposable checkout, not production."""
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
SLUGS = ["year-review-with-ai","ai-subscription-audit","business-website-errors","ai-photo-preserve-likeness"]
for slug in SLUGS:
    p = ROOT / "blog" / slug / "index.html"
    s = p.read_text(encoding="utf-8")
    marker = '<meta name="robots" content="noindex,nofollow"/>'
    assert s.count(marker) == 1, f"Missing draft guard: {slug}"
    p.write_text(s.replace(marker, '<meta name="robots" content="index,follow"/>'), encoding="utf-8")
