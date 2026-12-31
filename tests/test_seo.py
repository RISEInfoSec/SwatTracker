import json, os, re, sys, unittest, datetime
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import build_seo as b

D = {"incidents": [{"date": "2002-05-01", "country": "United States"}, {"date": "2025-01-02", "country": "Canada"}, {"date": "2024-01-02"}]}
T = datetime.date(2026, 12, 31)


class S(unittest.TestCase):
    def test_block_valid(self):
        blk, title, desc = b.block(D, "https://x.example", T)
        self.assertLessEqual(len(desc), 160); self.assertLessEqual(len(title), 75)
        j = re.search(r'<script type="application/ld\+json">(.*?)</script>', blk, re.S)[1]
        self.assertEqual([x["@type"] for x in json.loads(j)], ["Dataset", "Organization", "WebSite"])
        self.assertIn("3 swatting incidents in 2 countries", desc)
    def test_idempotent_and_first_run(self):
        html = "<head><title>Old</title></head>"
        blk, _, _ = b.block(D, "https://x.example", T)
        once = b.apply(html, blk); twice = b.apply(once, blk)
        self.assertEqual(once, twice); self.assertEqual(once.count("<title>"), 1); self.assertNotIn("Old", once)
    def test_sitemap_robots(self):
        self.assertIn("<loc>https://x.example/</loc>", b.sitemap("https://x.example", T))
        self.assertIn("Sitemap: https://x.example/sitemap.xml", b.robots("https://x.example"))

if __name__ == "__main__":
    unittest.main()
