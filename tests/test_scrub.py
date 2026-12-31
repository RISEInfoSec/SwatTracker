import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from scrub_private_streets import scrub_text, DETECT


class T(unittest.TestCase):
    def test_removes_street_keeps_rest(self):
        t = "Police were called to a home on Patricia Drive just before 3 p.m. after a 13-year-old brother was named."
        r = scrub_text(1, t)
        self.assertNotRegex(r, "Patricia")
        self.assertIn("13-year-old", r)
        self.assertIn("just before 3 p.m.", r)
    def test_block_of(self):
        r = scrub_text(1, "a report in the 5900 block of Greenwood Drive at about 2 p.m.")
        self.assertFalse(DETECT.search(r))
    def test_untouched_when_no_street(self):
        t = "A hoax call  to a home in Town (two spaces kept)."
        self.assertEqual(scrub_text(1, t), t)
    def test_idempotent(self):
        t = "shots fired at a residence on Furnace Street in Kirkland."
        once = scrub_text(1, t)
        self.assertEqual(scrub_text(1, once), once)

if __name__ == "__main__":
    unittest.main()
