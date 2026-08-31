# LDM System — Complete API Reference

## Overview

The LDM System provides a REST API for managing local files with AI-powered search and intelligence.

**Base URL:** `http://localhost:8000`  
**Authentication:** Currently unauthenticated (CORS restricted to loopback)

---

## Table of Contents

- [File Operations](#file-operations)
- [Folders](#folders)
- [RAG (Semantic Search)](#rag-semantic-search)
- [Duplicates](#duplicates)
- [Agent/Chat](#agentchat)
- [Statistics](#statistics)
- [Sync](#sync)
- [Error Handling](#error-handling)
- [Examples](#examples)

---

## File Operations

### List All Files

```
GET /files
```

**Query Parameters:**
- `search` (string, optional) - Search by filename or path
- `extension` (string, optional) - Filter by extension (e.g., "pdf")
- `sort_by` (string, optional) - Sort field: `name`, `size`, `modified_at`, `created_at`, `extension` (default: `modified_at`)
- `sort_order` (string, optional) - `asc` or `desc` (default: `desc`)
- `page` (integer, optional) - Page number (default: 1)
- `page_size` (integer, optional) - Items per page (default: 50, max: 200)

**Response:**
```json
{
  "success": true,
  "count": 150,
  "page": 1,
  "page_size": 50,
  "total_pages": 3,
  "files": [
    {
      "path": "/Users/bijayayer/Downloads/document.pdf",
      "name": "document.pdf",
      "extension": ".pdf",
      "size": 1024000,
      "created_at": 1693526400,
      "modified_at": 1693526500,
      "parent": "/Users/bijayayer/Downloads"
    }
  ]
}
```

**Examples:**
```bash
# List all files
curl http://localhost:8000/files

# Search for PDFs
curl http://localhost:8000/files?search=budget&extension=pdf

# Get second page with 20 items per page
curl http://localhost:8000/files?page=2&page_size=20

# Sort by size ascending
curl http://localhost:8000/files?sort_by=size&sort_order=asc
```

---

### Get File Extensions

```
GET /files/extensions
```

**Response:**
```json
{
  "success": true,
  "extensions": [".docx", ".pdf", ".txt", ".md"]
}
```

---

### Open File

```
POST /files/open
```

**Request:**
```json
{
  "file_path": "/path/to/file.pdf"
}
```

**Response:**
```json
{
  "success": true,
  "result": "Opened: /path/to/file.pdf"
}
```

**Error Response:**
```json
{
  "success": false,
  "error": "File not found. It may have been moved or deleted."
}
```

---

### Delete File

```
DELETE /files
```

**Request:**
```json
{
  "file_path": "/path/to/file.pdf"
}
```

**Response:**
```json
{
  "success": true,
  "result": "Deleted: /path/to/file.pdf"
}
```

---

### Get Recent Files

```
GET /files/recent
```

**Response:**
```json
{
  "files": [
    {
      "path": "/path/to/recent1.pdf",
      "name": "recent1.pdf",
      "modified_at": 1693526500
    }
  ]
}
```

---

## Folders

### List All Folders

```
GET /folders
```

**Query Parameters:**
- `search` (string, optional) - Search folder by name

**Response:**
```json
{
  "success": true,
  "count": 5,
  "folders": [
    {
      "path": "/Users/bijayayer/Downloads",
      "name": "Downloads",
      "parent": "/Users/bijayayer",
      "file_count": 150,
      "total_size": 5242880000,
      "last_modified": 1693526500
    }
  ]
}
```

---

### Get Folder Contents

```
GET /folders/contents
```

**Query Parameters:**
- `path` (string, required) - Folder path

**Response:**
```json
{
  "success": true,
  "path": "/Users/bijayayer/Downloads",
  "subfolders": [
    {
      "path": "/Users/bijayayer/Downloads/Photos",
      "name": "Photos",
      "file_count": 50
    }
  ],
  "files": [...]
}
```

---

### Create Folder

```
POST /folders
```

**Request:**
```json
{
  "parent_path": "/Users/bijayayer/Downloads",
  "folder_name": "NewFolder"
}
```

**Response:**
```json
{
  "success": true,
  "result": "/Users/bijayayer/Downloads/NewFolder"
}
```

---

### Delete Folder

```
DELETE /folders
```

**Request:**
```json
{
  "folder_path": "/Users/bijayayer/Downloads/EmptyFolder"
}
```

**Response:**
```json
{
  "success": true,
  "result": true
}
```

---

### Rename Folder

```
POST /folders/rename
```

**Request:**
```json
{
  "folder_path": "/Users/bijayayer/Downloads/OldName",
  "new_name": "NewName"
}
```

**Response:**
```json
{
  "success": true,
  "old_path": "/Users/bijayayer/Downloads/OldName",
  "new_path": "/Users/bijayayer/Downloads/NewName"
}
```

---

### Index Folder

```
POST /folders/index
```

**Request:**
```json
{
  "directory_path": "/Users/bijayayer/Downloads"
}
```

**Response:**
```json
{
  "success": true,
  "directory": "/Users/bijayayer/Downloads",
  "result": {
    "files_scanned": 150,
    "errors": []
  }
}
```

---

### Sync Folder

```
POST /folders/sync
```

Synchronizes filesystem, SQLite, and RAG for a directory.

**Request:**
```json
{
  "directory_path": "/Users/bijayayer/Downloads"
}
```

**Response:**
```json
{
  "success": true,
  "new_inserted": 5,
  "modified_updated": 2,
  "missing_removed": 1,
  "unchanged": 142
}
```

---

## RAG (Semantic Search)

### Get RAG Statistics

```
GET /rag/stats
```

**Response:**
```json
{
  "success": true,
  "vectors": 1234,
  "chunks": 567,
  "files": 89
}
```

---

### Get RAG Health

```
GET /rag/health
```

**Response:**
```json
{
  "success": true,
  "store": {
    "vectors": 1234,
    "chunks": 567,
    "files": 89
  },
  "llm": {
    "reachable": true,
    "base_url": "http://localhost:1234/v1",
    "configured_model": "qwen3-vl-8b-instruct",
    "available_models": ["qwen3-vl-8b-instruct"],
    "resolved_model": "qwen3-vl-8b-instruct"
  },
  "problems": []
}
```

---

### Index Documents

```
POST /rag/index
```

**Request:**
```json
{
  "limit": null,
  "force": false,
  "prune": true
}
```

**Parameters:**
- `limit` (integer, optional) - Max files to index
- `force` (boolean) - Re-index all files
- `prune` (boolean) - Remove orphaned chunks

**Response:**
```json
{
  "success": true,
  "new_indexed": 5,
  "modified_updated": 2,
  "failed": 0,
  "files_removed": 1,
  "chunks_removed": 10,
  "vectors": 1234,
  "chunks": 567,
  "files": 89
}
```

---

### Semantic Search

```
POST /rag/search
```

**Request:**
```json
{
  "query": "Q3 financial results",
  "filename": null,
  "top_k": 5
}
```

**Parameters:**
- `query` (string, required) - Search query
- `filename` (string, optional) - Limit search to specific file
- `top_k` (integer, optional) - Number of results (default: 5, max: 20)

**Response:**
```json
{
  "success": true,
  "found": true,
  "query": "Q3 financial results",
  "count": 3,
  "results": [
    {
      "score": 0.85,
      "metadata": {
        "file_path": "/path/to/file.pdf",
        "file_name": "file.pdf",
        "text": "Q3 financial results show strong growth..."
      }
    }
  ],
  "sources": ["/path/to/file.pdf"]
}
```

---

### Ask with Context

```
POST /rag/ask
```

Answers questions based on indexed documents with conversation memory.

**Request:**
```json
{
  "query": "What were the Q3 results?",
  "conversation_id": "default",
  "top_k": 8
}
```

**Parameters:**
- `query` (string, required) - Question
- `conversation_id` (string, optional) - Conversation ID for memory (default: "default")
- `top_k` (integer, optional) - Search results to use (default: 8)

**Response:**
```json
{
  "success": true,
  "query": "What were the Q3 results?",
  "answer": "According to the documents, Q3 financial results show...",
  "sources": [
    {
      "file_path": "/path/to/file.pdf",
      "file_name": "file.pdf",
      "text": "Q3 financial results...",
      "score": 0.89
    }
  ]
}
```

---

### Reset Conversation

```
POST /rag/ask/reset
```

**Request:**
```json
{
  "conversation_id": "default"
}
```

**Response:**
```json
{
  "success": true,
  "cleared": true
}
```

---

## Duplicates

### List Duplicate Groups

```
GET /duplicates
```

**Query Parameters:**
- `page` (integer, optional) - Page number (default: 1)
- `page_size` (integer, optional) - Items per page (default: 20, max: 100)

**Response:**
```json
{
  "success": true,
  "total_duplicate_groups_found": 5,
  "returned_duplicate_groups": 2,
  "page": 1,
  "page_size": 20,
  "total_pages": 1,
  "duplicate_groups": [
    {
      "hash": "abc123def456...",
      "files": [
        {
          "path": "/path/to/file1.pdf",
          "size": 1024000,
          "modified_at": 1693526500
        },
        {
          "path": "/path/to/file2.pdf",
          "size": 1024000,
          "modified_at": 1693526400
        }
      ]
    }
  ]
}
```

---

## Agent/Chat

### Send Message to Agent

```
POST /chat
```

**Request:**
```json
{
  "message": "Find all PDFs in my Downloads folder"
}
```

**Response:**
```json
{
  "response": "I found 45 PDF files in your Downloads folder. The largest is budget_2023.pdf at 5.2MB..."
}
```

**Example Queries:**
- "How many files are in Downloads?"
- "Find duplicate files"
- "Search for PDFs about finance"
- "Index the Desktop folder"
- "Which files are larger than 100MB?"

---

## Statistics

### Dashboard Statistics

```
GET /dashboard/stats
```

**Response:**
```json
{
  "indexed_files": 150,
  "duplicate_groups": 3,
  "rag_vectors": 1234,
  "sync_status": "Ready"
}
```

### Indexed Files Count

```
GET /indexed-files
```

**Response:**
```json
{
  "total": 150
}
```

---

## Sync

### Get Watched Directories

```
GET /sync/directories
```

**Response:**
```json
{
  "success": true,
  "directories": [
    "/Users/bijayayer/Downloads",
    "/Users/bijayayer/Documents",
    "/Users/bijayayer/Desktop"
  ]
}
```

---

### Sync All Directories

```
POST /sync/all
```

Manually synchronize all watched directories.

**Response:**
```json
{
  "success": true,
  "directories": [
    "/Users/bijayayer/Downloads",
    "/Users/bijayayer/Documents",
    "/Users/bijayayer/Desktop"
  ],
  "results": [
    {
      "new_inserted": 5,
      "modified_updated": 2,
      "missing_removed": 1,
      "unchanged": 142
    }
  ],
  "errors": []
}
```

---

## Error Handling

### Standard Error Response

All endpoints return errors in this format:

```json
{
  "success": false,
  "error": "Description of what went wrong"
}
```

### HTTP Status Codes

| Code | Meaning |
|------|---------|
| 200 | Success |
| 400 | Bad request (validation error) |
| 404 | Not found |
| 422 | Validation error (invalid JSON/parameters) |
| 500 | Server error |
| 429 | Rate limit exceeded |

### Common Errors

**File not found:**
```json
{
  "success": false,
  "error": "File not found. It may have been moved or deleted."
}
```

**Invalid parameters:**
```json
{
  "success": false,
  "error": "Validation error..."
}
```

**Rate limit:**
```json
{
  "success": false,
  "error": "Rate limit exceeded. Max 60 requests per minute."
}
```

---

## Examples

### Complete Workflow

```bash
# 1. Index a directory
curl -X POST http://localhost:8000/folders/index \
  -H "Content-Type: application/json" \
  -d '{"directory_path": "/Users/bijayayer/Downloads"}'

# 2. Get statistics
curl http://localhost:8000/dashboard/stats

# 3. Search for files
curl "http://localhost:8000/files?search=budget"

# 4. Index documents for RAG
curl -X POST http://localhost:8000/rag/index \
  -H "Content-Type: application/json" \
  -d '{}'

# 5. Semantic search
curl -X POST http://localhost:8000/rag/search \
  -H "Content-Type: application/json" \
  -d '{"query": "financial results"}'

# 6. Ask agent
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Find PDF files about Q3"}'
```

### Using with curl

```bash
# Pretty print JSON responses
curl http://localhost:8000/files | jq

# Include response headers
curl -i http://localhost:8000/files

# Custom timeout (10 seconds)
curl --max-time 10 http://localhost:8000/files

# POST with file data
curl -X POST http://localhost:8000/folders/index \
  -H "Content-Type: application/json" \
  -d @- << EOF
{
  "directory_path": "/Users/bijayayer/Downloads"
}
EOF
```

### Using with Python

```python
import requests

BASE_URL = "http://localhost:8000"

# List files
response = requests.get(f"{BASE_URL}/files?page_size=50")
files = response.json()["files"]

# Search files
response = requests.get(f"{BASE_URL}/files?search=budget&extension=pdf")

# Index folder
response = requests.post(
    f"{BASE_URL}/folders/index",
    json={"directory_path": "/Users/bijayayer/Downloads"}
)

# Semantic search
response = requests.post(
    f"{BASE_URL}/rag/search",
    json={"query": "financial results", "top_k": 5}
)
results = response.json()["results"]

# Ask agent
response = requests.post(
    f"{BASE_URL}/chat",
    json={"message": "Find all PDFs"}
)
answer = response.json()["response"]
```

---

**API Version:** 1.0.0  
**Last Updated:** August 31, 2026
