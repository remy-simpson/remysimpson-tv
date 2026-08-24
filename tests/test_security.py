from __future__ import annotations

import unittest

from app.security import redact_text, redact_url


class RedactionTests(unittest.TestCase):
    def test_url_query_redaction(self) -> None:
        redacted = redact_url("https://server/get.php?username=USER&password=PASSWORD&view=1")
        self.assertIn("username=%2A%2A%2A", redacted)
        self.assertIn("password=%2A%2A%2A", redacted)
        self.assertIn("view=1", redacted)

    def test_log_redaction(self) -> None:
        value = redact_text("GET https://x/a?token=secret authorization=BearerSecret")
        self.assertNotIn("secret", value.lower())
        self.assertNotIn("BearerSecret", value)

    def test_pipe_drm_license_redaction(self) -> None:
        value = redact_url("https://x/Manifest?device=dash|drmLicense=kid:key&User-Agent=Agent")
        self.assertNotIn("kid", value)
        self.assertNotIn("key", value)
        self.assertIn("User-Agent=Agent", value)


if __name__ == "__main__":
    unittest.main()
