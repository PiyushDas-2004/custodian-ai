import os
from io import BytesIO

import pytest
from PIL import Image, ImageDraw, ImageFont

from app.intelligence import extract_invoice, read_document


@pytest.mark.skipif(
    os.environ.get("CUSTODIAN_TEST_OCR") != "1",
    reason="Enable with CUSTODIAN_TEST_OCR=1 and a configured local Tesseract engine.",
)
@pytest.mark.parametrize("format_name", ["PNG", "JPEG", "PDF"])
def test_tesseract_reads_synthetic_raster_document(format_name):
    image = Image.new("RGB", (900, 300), "white")
    ImageDraw.Draw(image).multiline_text(
        (40, 35),
        "Invoice\nInvoice Number: INV-1001\nCurrency: USD\nTotal: 1050.00",
        fill="black",
        font=ImageFont.load_default(size=40),
        spacing=14,
    )
    buf = BytesIO()
    image.save(buf, format_name)
    pages = read_document(buf.getvalue(), f"fictional.{format_name.lower()}")
    result = extract_invoice(pages)
    assert result["invoice_number"] == "INV-1001"
    assert result["currency"] == "USD"
    assert result["total"] == "1050.00"
    assert result["evidence"]["total"][0]["page"] == 1
