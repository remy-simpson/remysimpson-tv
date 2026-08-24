from __future__ import annotations

import base64
import json
import unittest

from app.drm import ClearKeyParseError, ClearKeyParser
from app.drm.base64url import decode_base64url

KID = bytes.fromhex("00112233445566778899aabbccddeeff")
KEY = bytes.fromhex("ffeeddccbbaa99887766554433221100")


def b64url(value: bytes, padding: bool = False) -> str:
    encoded = base64.urlsafe_b64encode(value).decode()
    return encoded if padding else encoded.rstrip("=")


class ClearKeyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.parser = ClearKeyParser()

    def test_hex_one_and_multiple(self) -> None:
        one = self.parser.parse(json.dumps({KID.hex(): KEY.hex()}))
        self.assertEqual((one.keys[0].kid, one.keys[0].key, one.source_format), (KID, KEY, "HEX"))
        two = self.parser.parse(json.dumps({KID.hex(): KEY.hex(), KEY.hex(): KID.hex()}))
        self.assertEqual(len(two.keys), 2)

    def test_jwk_one_and_multiple(self) -> None:
        item = {"kty": "oct", "kid": b64url(KID), "k": b64url(KEY)}
        one = self.parser.parse(json.dumps({"keys": [item], "type": "temporary"}))
        self.assertEqual((one.keys[0].kid, one.keys[0].key, one.source_format), (KID, KEY, "JWK"))
        two = self.parser.parse(json.dumps({"keys": [item, {"kty": "oct", "kid": b64url(KEY), "k": b64url(KID)}]}))
        self.assertEqual(len(two.keys), 2)

    def test_base64url_with_and_without_padding(self) -> None:
        self.assertEqual(decode_base64url(b64url(KID, True)), KID)
        self.assertEqual(decode_base64url(b64url(KID, False)), KID)

    def test_jwk_standard_base64_plus_slash(self) -> None:
        kid = bytes.fromhex("3acea01244785a6363fc04b25d696392")
        key = bytes.fromhex("f0b8f84dbd93407af6ab0b41fc774249")
        standard_kid = base64.b64encode(kid).decode().rstrip("=")
        standard_key = base64.b64encode(key).decode().rstrip("=")
        self.assertTrue("/" in standard_kid or "+" in standard_kid)
        parsed = self.parser.parse(json.dumps({"keys": [{"kty": "oct", "kid": standard_kid, "k": standard_key}], "type": "temporary"}))
        self.assertEqual(parsed.keys[0].kid, kid)
        self.assertEqual(parsed.keys[0].key, key)

    def test_optional_leading_equals(self) -> None:
        payload = json.dumps({KID.hex(): KEY.hex()})
        self.assertEqual(self.parser.parse("=" + payload).keys[0].kid, KID)

    def test_safe_errors(self) -> None:
        bad = ["{", '{}', '{"nothex":"no"}', '{"keys":[{"kty":"oct","k":"AA"}]}',
               '{"keys":[{"kty":"oct","kid":"AA","k":"AA"}]}',
               '{"keys":[{"kty":"oct","kid":"@@@","k":"AA"}]}']
        for value in bad:
            with self.subTest(value=value), self.assertRaises(ClearKeyParseError):
                self.parser.parse(value)


if __name__ == "__main__":
    unittest.main()
