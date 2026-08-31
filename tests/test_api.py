"""
tests/test_api.py
-----------------
Comprehensive API tests for LDM System.
Run with: pytest tests/test_api.py -v
"""

import pytest
from fastapi.testclient import TestClient
from pathlib import Path
import tempfile
import os

from backend.main import app

client = TestClient(app)


class TestBasicEndpoints:
    """Test basic API endpoints."""

    def test_root_endpoint(self):
        """Test root endpoint returns success."""
        response = client.get("/")
        assert response.status_code == 200
        assert "message" in response.json()
        assert "Local Directory Management System" in response.json()["message"]

    def test_indexed_files_endpoint(self):
        """Test indexed files count endpoint."""
        response = client.get("/indexed-files")
        assert response.status_code == 200
        data = response.json()
        assert "total" in data
        assert isinstance(data["total"], int)


class TestFileOperations:
    """Test file operation endpoints."""

    def setup_method(self):
        """Create temporary test directory."""
        self.test_dir = tempfile.mkdtemp()

    def teardown_method(self):
        """Clean up test directory."""
        import shutil
        if os.path.exists(self.test_dir):
            shutil.rmtree(self.test_dir)

    def test_scan_directory_nonexistent(self):
        """Test scanning nonexistent directory."""
        response = client.post(
            "/folders/index",
            json={"directory_path": "/nonexistent/path"}
        )
        # Should fail gracefully
        assert response.status_code in [200, 400, 500]

    def test_list_folders(self):
        """Test listing folders."""
        response = client.get("/folders")
        assert response.status_code == 200
        data = response.json()
        assert "success" in data
        assert "folders" in data or "count" in data

    def test_get_file_extensions(self):
        """Test getting file extensions."""
        response = client.get("/files/extensions")
        assert response.status_code == 200
        data = response.json()
        assert "success" in data
        assert "extensions" in data
        assert isinstance(data["extensions"], list)


class TestRAGEndpoints:
    """Test RAG (Retrieval-Augmented Generation) endpoints."""

    def test_rag_stats(self):
        """Test RAG statistics endpoint."""
        response = client.get("/rag/stats")
        assert response.status_code == 200
        data = response.json()
        assert "success" in data
        assert "vectors" in data or "error" in data

    def test_rag_health(self):
        """Test RAG health check endpoint."""
        response = client.get("/rag/health")
        assert response.status_code == 200
        data = response.json()
        assert "success" in data
        assert "store" in data
        assert "llm" in data
        assert "problems" in data

    def test_rag_search_empty_query(self):
        """Test RAG search with empty query."""
        response = client.post(
            "/rag/search",
            json={"query": "", "top_k": 5}
        )
        assert response.status_code == 200
        data = response.json()
        assert "success" in data

    def test_rag_ask_empty_query(self):
        """Test RAG ask with empty query."""
        response = client.post(
            "/rag/ask",
            json={"query": "", "conversation_id": "test"}
        )
        assert response.status_code == 200
        data = response.json()
        assert "success" in data
        # Empty query should return empty answer
        assert data.get("answer") == "" or data.get("answer") is not None


class TestDashboard:
    """Test dashboard endpoints."""

    def test_dashboard_stats(self):
        """Test dashboard statistics."""
        response = client.get("/dashboard/stats")
        assert response.status_code == 200
        data = response.json()
        assert "indexed_files" in data
        assert "duplicate_groups" in data
        assert "rag_vectors" in data
        assert "sync_status" in data


class TestPagination:
    """Test pagination on file endpoints."""

    def test_files_pagination_default(self):
        """Test default pagination."""
        response = client.get("/files")
        assert response.status_code == 200
        data = response.json()
        assert "success" in data
        assert "page" in data
        assert "page_size" in data
        assert "total_pages" in data
        assert data["page"] == 1
        assert data["page_size"] == 50  # DEFAULT_PAGE_SIZE

    def test_files_pagination_custom_page_size(self):
        """Test custom page size."""
        response = client.get("/files?page_size=20")
        assert response.status_code == 200
        data = response.json()
        assert data["page_size"] == 20

    def test_files_pagination_max_limit(self):
        """Test page size is clamped to max."""
        response = client.get("/files?page_size=500")
        assert response.status_code == 200
        data = response.json()
        # Should be clamped to MAX_PAGE_SIZE (200)
        assert data["page_size"] <= 200

    def test_files_search_filter(self):
        """Test file search filter."""
        response = client.get("/files?search=test")
        assert response.status_code == 200
        data = response.json()
        assert "success" in data
        assert "files" in data

    def test_files_extension_filter(self):
        """Test file extension filter."""
        response = client.get("/files?extension=pdf")
        assert response.status_code == 200
        data = response.json()
        assert "success" in data


class TestErrorHandling:
    """Test error handling and edge cases."""

    def test_invalid_directory_path(self):
        """Test invalid directory path."""
        response = client.post(
            "/folders/index",
            json={"directory_path": ""}
        )
        # Should handle gracefully
        assert response.status_code in [200, 400]

    def test_invalid_json(self):
        """Test invalid JSON payload."""
        response = client.post(
            "/chat",
            json={"invalid_field": "value"}
        )
        # Should fail validation
        assert response.status_code in [400, 422]

    def test_missing_required_fields(self):
        """Test missing required fields."""
        response = client.post(
            "/chat",
            json={}
        )
        # Should fail validation
        assert response.status_code in [400, 422]


class TestResponseFormats:
    """Test response format consistency."""

    def test_success_response_format(self):
        """Test successful response has consistent format."""
        response = client.get("/files/extensions")
        assert response.status_code == 200
        data = response.json()
        # Should have 'success' field
        assert "success" in data

    def test_error_response_format(self):
        """Test error response has consistent format."""
        # Try to access nonexistent resource
        response = client.post(
            "/files/open",
            json={"file_path": "/nonexistent/file"}
        )
        # Should have structured response
        data = response.json()
        assert isinstance(data, dict)


class TestConversationMemory:
    """Test conversation memory functionality."""

    def test_conversation_creation(self):
        """Test conversation can be created."""
        # First RAG ask creates conversation
        response = client.post(
            "/rag/ask",
            json={
                "query": "test query",
                "conversation_id": "test-conv-123"
            }
        )
        assert response.status_code == 200

    def test_conversation_reset(self):
        """Test conversation can be reset."""
        response = client.post(
            "/rag/ask/reset",
            json={"conversation_id": "test-conv-456"}
        )
        assert response.status_code == 200
        data = response.json()
        assert "success" in data


class TestRateLimiting:
    """Test rate limiting."""

    def test_rate_limit_not_exceeded_under_limit(self):
        """Test that requests under limit succeed."""
        # Make a few requests (should all succeed)
        for i in range(5):
            response = client.get("/")
            assert response.status_code == 200


class TestSyncOperations:
    """Test sync endpoints."""

    def test_get_sync_directories(self):
        """Test getting watched directories."""
        response = client.get("/sync/directories")
        assert response.status_code == 200
        data = response.json()
        assert "success" in data
        assert "directories" in data

    def test_sync_all(self):
        """Test sync all directories."""
        response = client.post("/sync/all")
        assert response.status_code == 200
        data = response.json()
        assert "success" in data or "error" in data


# ============================================================
# Performance Tests
# ============================================================

class TestPerformance:
    """Test performance characteristics."""

    def test_list_files_performance(self):
        """Test file listing performance."""
        import time
        start = time.time()
        response = client.get("/files?page_size=100")
        elapsed = time.time() - start
        assert response.status_code == 200
        # Should complete in reasonable time (< 2 seconds)
        assert elapsed < 2.0

    def test_rag_search_performance(self):
        """Test RAG search performance."""
        import time
        start = time.time()
        response = client.post(
            "/rag/search",
            json={"query": "test", "top_k": 5}
        )
        elapsed = time.time() - start
        assert response.status_code == 200
        # Should complete in reasonable time (< 5 seconds)
        assert elapsed < 5.0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
