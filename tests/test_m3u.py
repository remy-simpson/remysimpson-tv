from __future__ import annotations

import unittest

from app.models import ManifestType
from app.playlist import M3UParser


class M3UParserTests(unittest.TestCase):
    def test_full_entry_and_scope(self) -> None:
        text = '''#EXTM3U
#EXTINF:-1 tvg-id="one" tvg-name="Un" tvg-logo="https://img/1.png" group-title="TV" tvg-chno="7",Chaîne Un
#KODIPROP:inputstream=inputstream.adaptive
#KODIPROP:inputstream.adaptive.manifest_type=mpd
#KODIPROP:inputstream.adaptive.license_type=org.w3.clearkey
#KODIPROP:inputstream.adaptive.license_key={"00112233445566778899aabbccddeeff":"ffeeddccbbaa99887766554433221100"}
#EXTVLCOPT:http-user-agent=Agent Test/1.0
https://example.test/live.mpd?token=unchanged
#EXTINF:-1 group-title="Radio",Deux
https://example.test/two.m3u8
'''
        result = M3UParser().parse(text)
        self.assertEqual(len(result.channels), 2)
        first, second = result.channels
        self.assertEqual((first.name, first.tvg_id, first.tvg_name, first.logo, first.group_title, first.channel_number),
                         ("Chaîne Un", "one", "Un", "https://img/1.png", "TV", "7"))
        self.assertEqual(first.stream.manifest_type, ManifestType.DASH)
        self.assertEqual(first.stream.headers["User-Agent"], "Agent Test/1.0")
        self.assertEqual(len(first.stream.clear_key.keys), 1)
        self.assertEqual(second.stream.manifest_type, ManifestType.HLS)
        self.assertNotIn("User-Agent", second.stream.headers)
        self.assertIsNone(second.stream.clear_key)

    def test_tolerates_bad_entries(self) -> None:
        result = M3UParser().parse("#EXTM3U\n#EXTINF:-1,Perdue\n#EXTINF:-1,Valide\nhttps://ok/test")
        self.assertEqual([c.name for c in result.channels], ["Valide"])
        self.assertTrue(result.warnings)

    def test_invalid_clearkey_does_not_crash(self) -> None:
        channel = M3UParser().parse_entry("#EXTINF:-1,Bad\n#KODIPROP:inputstream.adaptive.license_key={oops\nhttps://x/a.mpd")
        self.assertIsNotNone(channel)
        self.assertIsNone(channel.stream.clear_key)
        self.assertIn("JSON ClearKey incorrect", channel.warnings[0])

    def test_pipe_drm_license_is_not_part_of_http_url(self) -> None:
        entry = '''#EXTINF:-1,Pipe DRM
https://example.test/Manifest?device=dash|drmLicense=00112233445566778899aabbccddeeff:ffeeddccbbaa99887766554433221100&User-Agent=Agent
'''
        channel = M3UParser().parse_entry(entry)
        self.assertEqual(channel.stream.url, "https://example.test/Manifest?device=dash")
        self.assertEqual(channel.stream.headers["User-Agent"], "Agent")
        self.assertEqual(channel.stream.headers["drmlicense"], "00112233445566778899aabbccddeeff:ffeeddccbbaa99887766554433221100")
        self.assertEqual(len(channel.stream.clear_key.keys), 1)


if __name__ == "__main__":
    unittest.main()
