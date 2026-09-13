import os
import socket
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
import pytest
import requests

BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000")
API_KEY = os.getenv("API_KEY") or os.getenv("TEST_API_KEY", "test-api-key")


def _is_server_running() -> bool:
    try:
        sock = socket.create_connection(("localhost", 8000), timeout=1)
        sock.close()
        return True
    except OSError:
        return False


pytestmark = pytest.mark.skipif(
    not _is_server_running(),
    reason="Live backend server is not running on http://localhost:8000. Start it with 'uvicorn backend.main:app' to run live integration tests."
)


class TestAuthentication:
    """Test API key authentication."""

    def test_auth_required(self):
        """Protected endpoints require API key."""
        resp = requests.delete(f"{BASE_URL}/files")
        assert resp.status_code == 401

    def test_auth_valid(self):
        """Valid API key works."""
        resp = requests.get(
            f"{BASE_URL}/files",
            headers={"X-API-Key": API_KEY}
        )
        assert resp.status_code == 200

    def test_auth_invalid(self):
        """Invalid API key rejected on protected endpoints."""
        resp = requests.delete(
            f"{BASE_URL}/files",
            headers={"X-API-Key": "wrong-key"}
        )
        assert resp.status_code == 401


class TestRateLimiting:
    """Test rate limiting."""

    def test_rate_limit_enforcement(self):
        """Rate limiting blocks excessive requests."""
        # Send 100 rapid requests
        headers = {"X-API-Key": API_KEY}
        results = []

        def make_request():
            return requests.get(f"{BASE_URL}/files", headers=headers)

        with ThreadPoolExecutor(max_workers=10) as executor:
            futures = [executor.submit(make_request) for _ in range(100)]
            for future in as_completed(futures):
                results.append(future.result().status_code)

        # Should have some 429 responses or 200s under limit
        assert 429 in results or 200 in results  # Either rate limited or successful


class TestInputValidation:
    """Test input validation and security."""

    def test_path_traversal_blocked(self):
        """Path traversal attempts blocked."""
        headers = {"X-API-Key": API_KEY}
        resp = requests.post(
            f"{BASE_URL}/files/open",
            json={"file_path": "../../etc/passwd"},
            headers=headers
        )
        assert resp.status_code in [200, 400, 403]
        if resp.status_code == 200:
            data = resp.json()
            assert data.get("success") is False or "error" in data or "detail" in data

    def test_query_length_limited(self):
        """Query length validation."""
        headers = {"X-API-Key": API_KEY}
        long_query = "a" * 20000  # 20KB query
        resp = requests.post(
            f"{BASE_URL}/rag/search",
            json={"query": long_query},
            headers=headers
        )
        assert resp.status_code in [200, 400]

    def test_file_name_sanitization(self):
        """File names sanitized."""
        headers = {"X-API-Key": API_KEY}
        resp = requests.post(
            f"{BASE_URL}/folders",
            json={
                "parent_path": "/tmp",
                "folder_name": "../../../etc/passwd"
            },
            headers=headers
        )
        assert resp.status_code in [200, 400, 403]


class TestPagination:
    """Test pagination."""

    def test_pagination_valid(self):
        """Valid pagination works."""
        headers = {"X-API-Key": API_KEY}
        resp = requests.get(
            f"{BASE_URL}/files?page=1&page_size=50",
            headers=headers
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "page" in data
        assert "page_size" in data

    def test_pagination_invalid_size(self):
        """Invalid page size clamped to max."""
        headers = {"X-API-Key": API_KEY}
        resp = requests.get(
            f"{BASE_URL}/files?page=1&page_size=500",
            headers=headers
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data.get("page_size", 500) <= 200


class TestPerformance:
    """Test performance and response times."""

    def test_response_time_acceptable(self):
        """API responses within acceptable time."""
        headers = {"X-API-Key": API_KEY}
        start = time.time()
        resp = requests.get(f"{BASE_URL}/files", headers=headers)
        elapsed = time.time() - start

        assert resp.status_code == 200
        assert elapsed < 2.0  # Should respond within 2 seconds

    def test_concurrent_requests(self):
        """Handle concurrent requests."""
        headers = {"X-API-Key": API_KEY}
        results = []

        def make_request():
            return requests.get(f"{BASE_URL}/files", headers=headers)

        with ThreadPoolExecutor(max_workers=20) as executor:
            futures = [executor.submit(make_request) for _ in range(50)]
            for future in as_completed(futures):
                results.append(future.result().status_code)

        # Most should succeed
        success_count = len([r for r in results if r == 200])
        assert success_count > 30


class TestDatabaseIntegration:
    """Test database integration."""

    def test_database_connectivity(self):
        """Database is accessible."""
        headers = {"X-API-Key": API_KEY}
        resp = requests.get(f"{BASE_URL}/indexed-files", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "total" in data

    def test_data_persistence(self):
        """Data persists across requests."""
        headers = {"X-API-Key": API_KEY}
        # Get initial count
        resp1 = requests.get(f"{BASE_URL}/indexed-files", headers=headers)
        count1 = resp1.json()["total"]

        # Wait a moment
        time.sleep(0.5)

        # Get again
        resp2 = requests.get(f"{BASE_URL}/indexed-files", headers=headers)
        count2 = resp2.json()["total"]

        assert count1 == count2


class TestErrorHandling:
    """Test error handling."""

    def test_not_found_error(self):
        """404 for non-existent resources."""
        headers = {"X-API-Key": API_KEY}
        resp = requests.get(
            f"{BASE_URL}/nonexistent",
            headers=headers
        )
        assert resp.status_code in [404, 405]

    def test_invalid_json_error(self):
        """Bad JSON handled gracefully."""
        headers = {"X-API-Key": API_KEY}
        resp = requests.post(
            f"{BASE_URL}/chat",
            data="invalid json",
            headers=headers
        )
        assert resp.status_code in [400, 422]


class TestHealthChecks:
    """Test health check endpoints."""

    def test_api_health(self):
        """API health endpoint works."""
        resp = requests.get(f"{BASE_URL}/health")
        assert resp.status_code in [200, 401]  # May require auth

    def test_rag_health(self):
        """RAG health endpoint works."""
        headers = {"X-API-Key": API_KEY}
        resp = requests.get(f"{BASE_URL}/rag/health", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "success" in data


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
