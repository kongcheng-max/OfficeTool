# tests/smoke/test_end_to_end.py
"""
冒烟测试：验证端到端流程 —— 上传文档 → 触发解析 → 获取结果。

前置条件：
  1. docker compose --profile ragflow up -d 全部服务已启动
  2. RAGFlow Web UI 已配置 API Key（若需要）
"""

import time
import sys
import httpx

BASE_URL = "http://localhost:8000"


def create_minimal_pdf() -> bytes:
    """生成一个最小的有效 PDF 文件（单页空白）"""
    return (
        b"%PDF-1.4\n"
        b"1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
        b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
        b"3 0 obj<</Type/Page/MediaBox[0 0 612 792]/Parent 2 0 R>>endobj\n"
        b"xref\n0 4\n0000000000 65535 f \n0000000009 00000 n \n"
        b"0000000058 00000 n \n0000000115 00000 n \n"
        b"trailer<</Size 4/Root 1 0 R>>\nstartxref\n190\n%%EOF"
    )


def test_health_endpoint():
    """1. 健康检查"""
    print("[TEST 1] Health check...", end=" ")
    response = httpx.get(f"{BASE_URL}/api/health", timeout=5)
    assert response.status_code == 200, f"Expected 200, got {response.status_code}"
    data = response.json()
    assert data["status"] == "ok"
    print("PASS")


def test_document_upload():
    """2. 上传文档 → 201"""
    print("[TEST 2] Document upload...", end=" ")
    pdf = create_minimal_pdf()
    files = {"file": ("smoke-test.pdf", pdf, "application/pdf")}
    response = httpx.post(
        f"{BASE_URL}/api/v1/documents/upload",
        files=files,
        timeout=10,
    )
    assert response.status_code == 201, f"Expected 201, got {response.status_code}: {response.text}"
    data = response.json()
    assert "document_id" in data
    assert data["status"] == "pending"
    doc_id = data["document_id"]
    print(f"PASS (id={doc_id})")
    return doc_id


def test_document_status(doc_id: str):
    """3. 查询文档状态 → 200"""
    print(f"[TEST 3] Document status for {doc_id}...", end=" ")
    response = httpx.get(
        f"{BASE_URL}/api/v1/documents/{doc_id}",
        timeout=5,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["filename"] == "smoke-test.pdf"
    print(f"PASS (status={data['status']})")


def test_format_validation():
    """4. 格式校验 → 400"""
    print("[TEST 4] Invalid format rejection...", end=" ")
    files = {"file": ("virus.exe", b"malware", "application/octet-stream")}
    response = httpx.post(
        f"{BASE_URL}/api/v1/documents/upload",
        files=files,
        timeout=10,
    )
    assert response.status_code == 400
    data = response.json()
    assert data["error"] == "INVALID_FORMAT"
    print("PASS")


def test_ragflow_web_ui():
    """5. RAGFlow Web UI 可访问"""
    print("[TEST 5] RAGFlow Web UI...", end=" ")
    response = httpx.get("http://localhost:9381", timeout=10)
    assert response.status_code == 200, f"Expected 200, got {response.status_code}"
    print("PASS")


if __name__ == "__main__":
    print("=" * 50)
    print("OfficeTool Phase 01 — Smoke Tests")
    print("=" * 50)

    all_passed = True
    tests = [
        test_health_endpoint,
        test_format_validation,
        test_ragflow_web_ui,
    ]

    for test_func in tests:
        try:
            test_func()
        except Exception as e:
            print(f"FAIL — {e}")
            all_passed = False

    # 端到端流程
    try:
        doc_id = test_document_upload()
        test_document_status(doc_id)
    except Exception as e:
        print(f"E2E FAIL — {e}")
        all_passed = False

    print("=" * 50)
    if all_passed:
        print("ALL TESTS PASSED")
    else:
        print("SOME TESTS FAILED")
        sys.exit(1)


# ============================================================
# Phase 02 — Smoke Tests
# ============================================================

def test_knowledge_bases_crud():
    """Test knowledge base CRUD lifecycle."""
    import requests
    base = "http://localhost:8000"
    # Create
    r = requests.post(f"{base}/api/v1/knowledge-bases", json={"name": "烟雾测试KB", "description": "auto-test"})
    assert r.status_code == 201, f"Create KB failed: {r.text}"
    kb_id = r.json()["id"]
    # List
    r = requests.get(f"{base}/api/v1/knowledge-bases")
    assert r.status_code == 200
    # Get
    r = requests.get(f"{base}/api/v1/knowledge-bases/{kb_id}")
    assert r.status_code == 200
    assert r.json()["name"] == "烟雾测试KB"
    # Delete
    r = requests.delete(f"{base}/api/v1/knowledge-bases/{kb_id}")
    assert r.status_code == 204

def test_chat_completions():
    """Test chat completions endpoint returns SSE."""
    import requests
    base = "http://localhost:8000"
    r = requests.post(f"{base}/api/v1/chat/completions",
        json={"question": "测试问题", "top_k": 3}, stream=True)
    assert r.status_code == 200
    content_type = r.headers.get("content-type", "")
    assert "text/event-stream" in content_type
    chunks = list(r.iter_content(chunk_size=None, decode_unicode=True))
    assert len(chunks) > 0

def test_chat_history():
    """Test chat history endpoint."""
    import requests
    base = "http://localhost:8000"
    r = requests.get(f"{base}/api/v1/chat/history")
    assert r.status_code == 200
    assert isinstance(r.json(), list)
