import pytest


@pytest.mark.asyncio
async def test_health_check(client):
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.asyncio
async def test_upload_rejects_non_docx(client, auth_headers):
    files = {"file": ("test.pdf", b"not a docx", "application/pdf")}
    response = await client.post(
        "/api/v1/documents",
        params={"target_language": "hi"},
        files=files,
        headers=auth_headers,
    )
    assert response.status_code == 400
    assert "docx" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_documents_requires_auth(client):
    response = await client.get(
        "/api/v1/documents/00000000-0000-0000-0000-000000000001"
    )
    assert response.status_code in (401, 403)


def test_glossary_context_builder():
    from app.models.glossary import GlossaryTerm
    from app.services.glossary_service import build_glossary_context

    terms = [
        GlossaryTerm(term_source="Lessor", term_target="पट्टादाता", language="hi", domain="legal"),
    ]
    context = build_glossary_context(terms)
    assert "Lessor" in context
    assert "पट्टादाता" in context


def test_entity_detection_finds_amount_and_date():
    from app.services.entity_detection import detect_placeholders

    text = "Paid Rs. 1,28,704 on 21.07.2026 for Khasra No. 1882/532."
    placeholders = detect_placeholders(text)
    types = {p.type for p in placeholders}
    assert "amount" in types
    assert "date" in types
    assert "parcel_number" in types
