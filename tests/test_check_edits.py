import os, sys, tempfile, threading, unittest, urllib.error, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import check_edits as edits

class CheckEdits(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.v = os.path.join(self.d.name, "a&b.mp4")
        self.data = bytes(range(256)) * 4
        with open(self.v, "wb") as f:
            f.write(self.data)
        self.old = os.path.join(self.d.name, "old.mp4")
        with open(self.old, "wb") as f:
            f.write(b"old version")
        self.s = edits.server(self.v, [(0.2, "", "new opening", None), (48.0, "<b>20</b>", "25", 50.0)], before=self.old)
        threading.Thread(target=self.s.serve_forever, daemon=True).start()
        self.u = f"http://127.0.0.1:{self.s.server_address[1]}"

    def tearDown(self):
        self.s.shutdown(); self.s.server_close(); self.d.cleanup()

    def get(self, path, rng=None):
        r = urllib.request.Request(self.u + path, headers={"Range": rng} if rng else {})
        with urllib.request.urlopen(r, timeout=5) as x:
            return x.status, x.read(), x.headers

    def test_rows(self):
        self.assertEqual([edits.seconds(x) for x in ("48.3", "0:48", "1:02:03", "00:00:48,300")], [48.3, 48, 3723, 48.3])
        self.assertEqual(edits.change("0:12 | was 20 | now 25 | 0:15"), (12, "was 20", "now 25", 15))
        self.assertEqual(edits.change("0:12 was 20 | now 25"), (12, "was 20", "now 25", None))
        self.assertEqual(edits.change("0:30 the end card is longer"), (30, "", "the end card is longer", None))
        for bad in ("soon | a | b", "0:12", "0:12 | a | b | 0:13 | c"):
            with self.assertRaises(ValueError):
                edits.change(bad)

    def test_time_past_the_end(self):
        edits.check_times([(10, "", "x", 20)], 12, 25)
        with self.assertRaisesRegex(ValueError, "NEW version"):
            edits.check_times([(13, "", "x", None)], 12)
        with self.assertRaisesRegex(ValueError, "--before"):
            edits.check_times([(10, "", "x", 30)], 12, 25)

    def test_page_escapes_and_never_starts_below_zero(self):
        p = self.get("/")[1].decode()
        self.assertIn("检查视频修改", p)
        self.assertIn("a&amp;b.mp4", p)
        self.assertIn("<s>&lt;b&gt;20&lt;/b&gt;</s> → 25", p)
        self.assertIn('data-src="/video" data-t="47.50"', p)
        self.assertIn('data-src="/before" data-t="49.50"', p)
        self.assertIn('data-t="0.00"><b>0:00</b><span>new opening', p)
        self.assertEqual(self.get("/before")[1], b"old version")

    def test_ranges(self):
        self.assertEqual(self.get("/video")[:2], (200, self.data))
        st, body, h = self.get("/video", "bytes=10-19")
        self.assertEqual((st, body, h["Content-Range"]), (206, self.data[10:20], "bytes 10-19/1024"))
        self.assertEqual(self.get("/video", "bytes=1000-")[1], self.data[1000:])
        self.assertEqual(self.get("/video", "bytes=-5")[1], self.data[-5:])
        for path, rng, code in (("/video", "bytes=5000-", 416), ("/../etc/passwd", None, 404)):
            with self.assertRaises(urllib.error.HTTPError) as e:
                self.get(path, rng)
            self.assertEqual(e.exception.code, code)
            e.exception.close()

if __name__ == "__main__":
    unittest.main()
