from __future__ import annotations

import unittest

from app.player.http_proxy import LocalStreamProxy


class ProxyTests(unittest.TestCase):
    def test_dash_default_namespace_is_preserved_for_shaka(self) -> None:
        proxy = LocalStreamProxy(b"ok")
        try:
            source = b'<MPD xmlns="urn:mpeg:dash:schema:mpd:2011"><Period><BaseURL>video/</BaseURL></Period></MPD>'
            output = proxy._rewrite_mpd(source, "https://example.test/live/Manifest")
            self.assertIn(b'<MPD xmlns="urn:mpeg:dash:schema:mpd:2011"', output)
            self.assertNotIn(b"<ns0:MPD", output)
        finally:
            proxy.close()

    def test_dash_segment_template_placeholders_remain_visible(self) -> None:
        proxy = LocalStreamProxy(b"ok")
        try:
            source = b'<MPD xmlns="urn:mpeg:dash:schema:mpd:2011"><Period><AdaptationSet><SegmentTemplate initialization="init-$RepresentationID$.mp4" media="chunk-$RepresentationID$-$Number%09d$.m4s"/></AdaptationSet></Period></MPD>'
            output = proxy._rewrite_mpd(source, "https://example.test/live/Manifest")
            self.assertIn(b"$RepresentationID$", output)
            self.assertIn(b"$Number%09d$", output)
            self.assertIn(b"/template/", output)
        finally:
            proxy.close()


if __name__ == "__main__":
    unittest.main()
