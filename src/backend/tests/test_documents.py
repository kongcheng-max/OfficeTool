import io

import pytest
from httpx import AsyncClient

# Minimal valid PDF bytes for testing
VALID_PDF_BYTES = (
    b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
    b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
    b"3 0 obj<</Type/Page/MediaBox[0 0 612 792]/Parent 2 0 R>>endobj\n"
    b"xref\n0 4\n0000000000 65535 f \n0000000009 00000 n \n"
    b"0000000058 00000 n \n0000000115 00000 n \n"
    b"trailer<</Size 4/Root 1 0 R>>\nstartxref\n190\n%%EOF"
)


@pytest.mark.asyncio
async def test_upload_document_success(async_client: AsyncClient):
    """Upload a valid PDF and expect HTTP 201 with document metadata."""
    response = await async_client.post(
        "/api/v1/documents/upload",
        files={"file": ("test.pdf", io.BytesIO(VALID_PDF_BYTES), "application/pdf")},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["filename"] == "test.pdf"
    assert "document_id" in data
    assert data["status"] == "pending"


@pytest.mark.asyncio
async def test_upload_invalid_format(async_client: AsyncClient):
    """Upload an unsupported file format and expect HTTP 400."""
    response = await async_client.post(
        "/api/v1/documents/upload",
        files={"file": ("test.exe", io.BytesIO(b"evil"), "application/octet-stream")},
    )
    assert response.status_code == 400
    data = response.json()
    assert data["error"] == "INVALID_FORMAT"


@pytest.mark.asyncio
async def test_upload_no_file(async_client: AsyncClient):
    """Upload with no file and expect HTTP 422 (validation error)."""
    response = await async_client.post("/api/v1/documents/upload")
    assert response.status_code == 422
