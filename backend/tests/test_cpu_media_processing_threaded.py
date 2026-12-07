import asyncio
import io
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("SECRET_KEY", "unit-test-secret-key-with-more-than-32-characters")
os.environ.setdefault("JUDGE_SECRET", "unit-test-judge-secret-with-more-than-32-characters")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("STORAGE_DIR", "/tmp/pandacode-test-objects")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pymupdf
from PIL import Image
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from app import main


class CpuMediaProcessingThreadedTests(unittest.IsolatedAsyncioTestCase):
    async def test_image_decode_and_conversion_use_threadpool(self):
        output = io.BytesIO()
        Image.new("RGB", (8, 8), "red").save(output, format="PNG")
        file = UploadFile(io.BytesIO(output.getvalue()), filename="avatar.png", headers={"content-type": "image/png"})
        calls = []

        async def tracked_run(func, *args, **kwargs):
            calls.append(func.__name__)
            return await run_in_threadpool(func, *args, **kwargs)

        with patch.object(main, "run_in_threadpool", tracked_run, create=True):
            result = await main.normalized_webp(file, max_width=64, quality=80)

        self.assertTrue(result.startswith(b"RIFF"))
        self.assertEqual(calls, ["_convert_image"])

    async def test_pdf_opening_and_text_extraction_use_threadpool(self):
        source = pymupdf.open()
        page = source.new_page()
        page.insert_text((72, 72), "Threaded PDF")
        pdf_bytes = source.tobytes()
        source.close()
        file = UploadFile(io.BytesIO(pdf_bytes), filename="problem.pdf",
                          headers={"content-type": "application/pdf"})
        calls = []

        async def tracked_run(func, *args, **kwargs):
            calls.append(func.__name__)
            return await run_in_threadpool(func, *args, **kwargs)

        with patch.object(main, "run_in_threadpool", tracked_run, create=True):
            result = await main.extract_pdf(file)

        self.assertIn("Threaded PDF", result.extracted_text)
        self.assertEqual(calls, ["Document", "extract_pdf_text"])


if __name__ == "__main__":
    unittest.main()
