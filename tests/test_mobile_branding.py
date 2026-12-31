import base64
import io
import unittest

from fastapi import HTTPException
from PIL import Image

from app.services.mobile_branding import check_branding, review_settings


class MobileBrandingTests(unittest.TestCase):
    @staticmethod
    def png(width):
        buffer = io.BytesIO()
        Image.new("RGB", (width, 32), "navy").save(buffer, format="PNG")
        return base64.b64encode(buffer.getvalue()).decode()

    def test_logo_validated_and_not_in_audit(self):
        png = self.png(256)
        self.assertTrue(check_branding("organization", "brand_logo", png))
        self.assertNotIn(png, str(review_settings({"brand_logo": png})))
        for value in [self.png(257), png[:56], "https://example.test", "A" * 32769]:
            with self.assertRaises(HTTPException):
                check_branding("organization", "brand_logo", value)

    def test_contrast_and_scope(self):
        self.assertTrue(check_branding("organization", "brand_color", "#767676"))
        for key, value in [
            ("brand_color", "#777777"),
            ("hr_phone", "+123*"),
            ("operations_phone", "123"),
        ]:
            with self.assertRaises(HTTPException):
                check_branding("organization", key, value)
