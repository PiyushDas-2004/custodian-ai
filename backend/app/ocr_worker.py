"""Subprocess entry point for local OCR where the Tesseract CLI is unavailable."""

import os
import sys
from io import BytesIO

from PIL import Image
from tesserocr import PSM, PyTessBaseAPI


def main() -> None:
    path = os.environ.get("TESSDATA_PREFIX")
    settings = {"path": path} if path else {}
    with (
        Image.open(BytesIO(sys.stdin.buffer.read(10 * 1024 * 1024))) as image,
        PyTessBaseAPI(lang="eng", psm=PSM.SINGLE_BLOCK, **settings) as engine,
    ):
        engine.SetImage(image)
        sys.stdout.buffer.write(engine.GetUTF8Text().encode("utf-8"))


if __name__ == "__main__":
    main()
