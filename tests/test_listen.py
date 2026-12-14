import os, sys, tempfile, threading, unittest, urllib.error, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import listen

class Listen(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.v = os.path.join(self.d.name, "a&b.mp4")
        self.data = bytes(range(256)) * 4
        with open(self.v, "wb") as f:
            f.write(self.data)
        self.s = listen.server(self.v, [(48.0, "<b>price</b>"), (0.2, "start")])
        threading.Thread(target=self.s.serve_forever, daemon=True).start()
        self.u = f"http://127.0.0.1:{self.s.server_address[1]}"

    def tearDown(self):
        self.s.shutdown(); self.s.server_close(); self.d.cleanup()

    def get(self, path, rng=None):
        r = urllib.request.Request(self.u + path, headers={"Range": rng} if rng else {})
        with urllib.request.urlopen(r, timeout=5) as x:
            return x.status, x.read(), x.headers

    def test_times(self):
        self.assertEqual([listen.seconds(t) for t in ("48.3", "0:48", "1:02:03", "00:00:48,300")], [48.3, 48, 3723, 48.3])
        with self.assertRaises(ValueError):
            listen.seconds("soon")

    def test_page_escapes_and_never_starts_below_zero(self):
        p = self.get("/")[1].decode()
        self.assertIn("a&amp;b.mp4", p)
        self.assertIn("&lt;b&gt;price", p)
        self.assertIn('data-t="47.50"', p)
        self.assertIn('data-t="0.00"><b>0:00</b><span>start', p)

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

    def test_srt(self):
        p = os.path.join(self.d.name, "a.srt")
        with open(p, "w", encoding="utf-8") as f:
            f.write("1\n00:00:01,500 --> 00:00:03,000\nFirst\nline\n\n2\n00:01:00,000 --> 00:01:02,000\n<i>中文</i>\n")
        self.assertEqual(listen.srt_points(p), [(1.5, "First line"), (60.0, "中文")])

if __name__ == "__main__":
    unittest.main()
