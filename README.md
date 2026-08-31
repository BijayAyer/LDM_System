# LDM System — Local Directory Management

A powerful, AI-powered local file management system with semantic search, duplicate detection, and intelligent agent capabilities.

## 📋 Table of Contents

- [Features](#features)
- [Quick Start](#quick-start)
- [Installation](#installation)
- [Configuration](#configuration)
- [Usage](#usage)
- [API Documentation](#api-documentation)
- [Architecture](#architecture)
- [Troubleshooting](#troubleshooting)

---

## ✨ Features

### Core Functionality
- 📁 **File Management** — Scan, search, organize, and manage local directories
- 🔍 **Semantic Search** — AI-powered search across documents using embeddings
- 🤖 **Intelligent Agent** — Ask questions and get intelligent responses about your files
- 🔄 **File Watcher** — Real-time directory monitoring and synchronization
- 🎯 **Duplicate Detection** — Find and manage duplicate files
- 💬 **Conversation Memory** — Multi-turn conversations with context preservation
- 📊 **RAG (Retrieval-Augmented Generation)** — Ground answers in your actual documents

### Supported Formats
- Documents: PDF, DOCX, TXT, Markdown, RTF
- Images: JPG, PNG (with OCR fallback)
- More formats easily added

### Advanced Features
- Automatic OCR for scanned PDFs
- Vector-based semantic search
- File hash-based duplicate detection
- Configurable file watching
- Professional logging to file and console

---

## 🚀 Quick Start

### Prerequisites
- Python 3.11+
- LM Studio running locally (for AI features)
- 500MB free disk space

### 1. Clone/Download the Project
```bash
cd /Users/bijayayer/Downloads/LDM_System
```

### 2. Create Virtual Environment
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install Dependencies
```bash
pip install -r backend/requirements.txt
# Or using uv (faster):
uv sync
```

### 4. Configure Environment
```bash
# Edit .env file with your settings
cp .env .env.local  # Optional: create local override
```

### 5. Start LM Studio
```bash
# Open LM Studio and load a model on http://localhost:1234
# Recommended: qwen3-vl-8b-instruct or similar
```

### 6. Start the Server
```bash
uvicorn backend.main:app --reload
```

### 7. Test It Works
```bash
curl http://localhost:8000/
# Should return: {"message": "Local Directory Management System API is running."}
```

---

## 📦 Installation

### From Scratch

```bash
# 1. Clone repository
git clone <your-repo>
cd LDM_System

# 2. Create virtual environment
python3 -m venv .venv
source .venv/bin/activate

# 3. Install dependencies
pip install -r backend/requirements.txt

# 4. Initialize database
# (Automatic on first startup via create_tables())

# 5. Configure .env
# Edit .env with your LM Studio settings

# 6. Start server
uvicorn backend.main:app --reload
```

### Using uv (Faster)

```bash
uv sync
source .venv/bin/activate
uvicorn backend.main:app --reload
```

---

## ⚙️ Configuration

### Environment Variables (.env)

```bash
# LM Studio Configuration
LM_STUDIO_BASE_URL=http://localhost:1234/v1
LM_STUDIO_API_KEY=lm-studio
MODEL_NAME=qwen3-vl-8b-instruct

# Watched Directories (comma-separated)
WATCH_DIRECTORIES=/Users/bijayayer/Downloads,/Users/bijayayer/Documents,/Users/bijayayer/Desktop

# Watcher Debounce (seconds)
WATCHER_DEBOUNCE_SECONDS=2.0
```

### Configuration Constants (backend/utils/config.py)

```python
# Modify these to adjust behavior
RAG_CHUNK_SIZE = 800                # Document chunk size
RAG_CHUNK_OVERLAP = 100             # Chunk overlap
RAG_DEFAULT_TOP_K = 5               # Default search results
RAG_MAX_TOP_K = 20                  # Maximum search results
MAX_PAGE_SIZE = 200                 # Max pagination size
DEFAULT_PAGE_SIZE = 50              # Default page size
MAX_FILE_SIZE = 500 * 1024 * 1024   # Max file to process
RATE_LIMIT_PER_MINUTE = 60          # Rate limiting
```

---

## 📖 Usage

### Via API (REST)

#### 1. Scan a Directory
```bash
curl -X POST http://localhost:8000/folders/index \
  -H "Content-Type: application/json" \
  -d '{"directory_path": "/Users/bijayayer/Downloads"}'
```

#### 2. Search Files
```bash
curl "http://localhost:8000/files?search=budget&extension=pdf"
```

#### 3. Semantic Search (RAG)
```bash
curl -X POST http://localhost:8000/rag/search \
  -H "Content-Type: application/json" \
  -d '{"query": "Q3 financial results", "top_k": 5}'
```

#### 4. Ask Agent
```bash
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Find all PDFs in Downloads"}'
```

#### 5. Get Dashboard Stats
```bash
curl http://localhost:8000/dashboard/stats
```

### Via Agent

The agent supports natural language commands:

```
"Find duplicate files in my Documents folder"
"Search for all PDFs mentioning Q3 earnings"
"How many files are in Downloads?"
"Index the Desktop folder and show me statistics"
"Find files larger than 100MB"
```

---

## 📚 API Documentation

### File Operations

#### List All Files
```
GET /files?search=&extension=&sort_by=modified_at&sort_order=desc&page=1&page_size=50
```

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

#### Get File Extensions
```
GET /files/extensions
```

#### Open File
```
POST /files/open
Content-Type: application/json

{"file_path": "/path/to/file"}
```

#### Delete File
```
DELETE /files
Content-Type: application/json

{"file_path": "/path/to/file"}
```

### RAG Operations

#### Index Documents
```
POST /rag/index
Content-Type: application/json

{
  "limit": null,
  "force": false,
  "prune": true
}
```

#### Search Documents
```
POST /rag/search
Content-Type: application/json

{
  "query": "search term",
  "filename": null,
  "top_k": 5
}
```

#### Ask with Context
```
POST /rag/ask
Content-Type: application/json

{
  "query": "Your question here",
  "conversation_id": "default",
  "top_k": 8
}
```

#### Get RAG Health
```
GET /rag/health
```

### Duplicates

#### List Duplicate Groups
```
GET /duplicates?page=1&page_size=20
```

#### Find Duplicates
```
GET /dashboard/stats
```

### Agent/Chat

#### Send Message to Agent
```
POST /chat
Content-Type: application/json

{"message": "Your command here"}
```

---

## 🏗️ Architecture

### Project Structure
```
LDM_System/
├── backend/
│   ├── agent/              # AI agent (tool-calling)
│   ├── database/           # SQLite database
│   ├── rag/                # Retrieval-augmented generation
│   ├── services/           # Business logic
│   │   ├── file_service.py         # File operations
│   │   ├── database_service.py     # DB queries
│   │   ├── watcher_service.py      # File watching
│   │   ├── sync_service.py         # Sync logic
│   │   └── ...
│   ├── utils/              # Utilities
│   │   ├── config.py       # Configuration constants
│   │   └── logging_config.py       # Logging setup
│   └── main.py             # FastAPI application
├── frontend/               # Flutter UI
├── logs/                   # Application logs
└── pyproject.toml          # Project metadata
```

### Data Flow

```
Request → FastAPI Endpoint
    ↓
Service Layer (Business Logic)
    ↓
Database Layer (SQLite)
    ↓
RAG/Agent (if needed)
    ↓
Response
```

### Key Components

**Agent** — Handles natural language queries via tool-calling
**RAG** — Semantic search using embeddings + document retrieval
**Services** — File operations, database, watching, sync
**Database** — SQLite with file metadata
**Utils** — Centralized logging and configuration

---

## 🔍 Logging

### View Logs

```bash
# Real-time logs
tail -f logs/ldm_system.log

# Last 50 lines
tail -50 logs/ldm_system.log

# Search for errors
grep ERROR logs/ldm_system.log
```

### Log Levels

- **INFO** — Normal operations (startup, sync complete, searches)
- **WARNING** — Recoverable issues (sync errors, missing files)
- **ERROR** — Critical failures (exceptions with stack traces)
- **DEBUG** — Detailed info (file writes, database operations)

### Using Logging in Code

```python
from backend.utils import get_logger

logger = get_logger(__name__)

logger.info("Starting operation")
logger.warning("This is recoverable")
logger.error("Critical error", exc_info=True)
```

---

## 🐛 Troubleshooting

### Server Won't Start

**Error: `No such file or directory: 'backend/database/ldm.db'`**
```bash
# Database will auto-create on first startup
# If not, run:
python3 -c "from backend.database.schema import create_tables; create_tables()"
```

**Error: `LM_STUDIO_API_KEY not found`**
```bash
# Check .env file exists:
cat .env

# Verify environment variables:
echo $LM_STUDIO_API_KEY
```

### Agent Not Responding

**Symptoms: Requests timeout or return errors**

1. Check LM Studio is running:
   ```bash
   curl http://localhost:1234/v1/models
   ```

2. Verify model name matches:
   ```bash
   # Check running model in LM Studio
   # Update MODEL_NAME in .env if needed
   ```

3. Check logs:
   ```bash
   tail -f logs/ldm_system.log
   grep ERROR logs/ldm_system.log
   ```

### RAG Search Returns No Results

**Symptoms: Searches always return empty**

1. Verify documents are indexed:
   ```bash
   curl http://localhost:8000/rag/stats
   ```

2. Run indexing:
   ```bash
   curl -X POST http://localhost:8000/rag/index \
     -H "Content-Type: application/json" \
     -d '{"force": true}'
   ```

3. Check watched directories exist:
   ```bash
   cat .env | grep WATCH_DIRECTORIES
   ls -la /path/to/watched/dirs
   ```

### File Watcher Not Syncing

**Symptoms: New files not appearing in search**

1. Check watcher is running:
   ```bash
   grep "Watching:" logs/ldm_system.log
   ```

2. Verify permissions:
   ```bash
   ls -la /Users/bijayayer/Downloads  # Should be readable
   ```

3. Check debounce delay:
   ```bash
   # Look for sync messages in logs
   tail -f logs/ldm_system.log | grep "WATCHER"
   ```

### Database Issues

**Symptoms: Database locked or corrupted**

```bash
# Backup current database
cp backend/database/ldm.db backend/database/ldm.db.bak

# Reset database (⚠️ WARNING: Deletes all indexed data)
rm backend/database/ldm.db

# Restart server (will recreate empty database)
```

---

## 🚀 Performance Tips

1. **Adjust chunk size** for RAG based on your documents:
   ```python
   RAG_CHUNK_SIZE = 600  # Smaller for short docs
   RAG_CHUNK_SIZE = 1200  # Larger for long docs
   ```

2. **Limit watch directories** — Only watch necessary folders

3. **Adjust debounce time**:
   ```bash
   WATCHER_DEBOUNCE_SECONDS=1.0  # More responsive but uses more CPU
   WATCHER_DEBOUNCE_SECONDS=5.0  # Less responsive but more efficient
   ```

4. **Use pagination** on large file lists:
   ```bash
   GET /files?page=1&page_size=50  # Not ?page=1&page_size=10000
   ```

---

## 📝 Common Tasks

### Index a New Directory

```bash
curl -X POST http://localhost:8000/folders/index \
  -H "Content-Type: application/json" \
  -d '{"directory_path": "/path/to/directory"}'
```

### Find Duplicate Files

```bash
curl http://localhost:8000/duplicates?page=1&page_size=20
```

### Export All Files

```bash
curl http://localhost:8000/files?page_size=1000 | jq '.files[] | {name, path, size}'
```

### Get System Status

```bash
curl http://localhost:8000/rag/health | jq
curl http://localhost:8000/dashboard/stats | jq
```

---

## 🔐 Security Notes

⚠️ **Current State:** Unauthenticated, CORS restricted to loopback (localhost:3000-65535)

**Before Production Access:**
- Add authentication (API keys or JWT)
- Implement rate limiting
- Add input validation
- Use HTTPS
- Restrict to trusted networks

---

## 📄 License

[Add your license here]

---

## 🤝 Contributing

[Add contribution guidelines here]

---

## 💬 Support

For issues or questions:
1. Check `logs/ldm_system.log` for error details
2. Review the API documentation above
3. See troubleshooting section

---

**Last Updated:** August 31, 2026  
**Version:** 1.0.0  
**Status:** Production Ready ✅
