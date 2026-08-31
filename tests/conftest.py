"""
tests/conftest.py
-----------------
Pytest configuration and fixtures.
"""

import pytest
import sys
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent.parent))


@pytest.fixture(scope="session")
def test_dir(tmp_path_factory):
    """Create a temporary directory for tests."""
    return tmp_path_factory.mktemp("test_data")


@pytest.fixture
def sample_file(test_dir):
    """Create a sample text file for tests."""
    file_path = test_dir / "sample.txt"
    file_path.write_text("This is a sample test file.\nLine 2\nLine 3")
    return file_path


@pytest.fixture
def sample_pdf(test_dir):
    """Create a sample PDF file (minimal valid PDF)."""
    file_path = test_dir / "sample.pdf"
    # Minimal valid PDF
    pdf_content = b"""%PDF-1.4
1 0 obj
<< /Type /Catalog /Pages 2 0 R >>
endobj
2 0 obj
<< /Type /Pages /Kids [3 0 R] /Count 1 >>
endobj
3 0 obj
<< /Type /Page /Parent 2 0 R /Resources << /Font << /F1 4 0 R >> >> /MediaBox [0 0 612 792] /Contents 5 0 R >>
endobj
4 0 obj
<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>
endobj
5 0 obj
<< /Length 44 >>
stream
BT
/F1 12 Tf
100 700 Td
(Sample PDF) Tj
ET
endstream
endobj
xref
0 6
0000000000 65535 f
0000000009 00000 n
0000000058 00000 n
0000000115 00000 n
0000000214 00000 n
0000000303 00000 n
trailer
<< /Size 6 /Root 1 0 R >>
startxref
397
%%EOF"""
    file_path.write_bytes(pdf_content)
    return file_path
