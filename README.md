# WikiReel RAG Ingestion Service

A full-stack web application for scraping Fandom wikis, chunking content, generating embeddings, and serving hybrid search results — purpose-built as the data ingestion and retrieval layer for AI-generated video script pipelines.

---

## Architecture

```
WikiReel RAG Ingestion Service
├── backend/          FastAPI + ChromaDB + SQLite + BM25
└── frontend/         React 18 + Vite + TailwindCSS
```

### Retrieval Pipeline

```
Query
  ↓
BM25 sparse search (top 20)   +   Dense vector search via ChromaDB (top 20)
                                            ↓
                              Reciprocal Rank Fusion (RRF) → top 40
                                            ↓
                         Cross-encoder reranking (ms-marco-MiniLM-L-6-v2)
                                            ↓
                                   Top-K final results
```

---

## Quick Start

### Prerequisites

- Python 3.11+
- Node.js 18+

### Backend

```bash
cd backend

# Copy and configure environment
cp .env.example .env

# Install dependencies
pip install -r requirements.txt

# Start the API server
uvicorn main:app --reload --port 8000
```

The API will be available at `http://localhost:8000`.
Interactive docs: `http://localhost:8000/docs`

### Frontend

```bash
cd frontend

# Install dependencies
npm install

# Start dev server
npm run dev
```

The UI will be available at `http://localhost:5173`.

---

## Configuration (`.env`)

| Variable | Default | Description |
|---|---|---|
| `CHROMA_PATH` | `./data/chromadb` | ChromaDB persistent storage path |
| `SQLITE_PATH` | `./data/wikireel.db` | SQLite database path |
| `BM25_PATH` | `./data/bm25` | BM25 index pickle directory |
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | sentence-transformers model for dense embeddings |
| `RERANKER_MODEL` | `cross-encoder/ms-marco-MiniLM-L-6-v2` | Cross-encoder for reranking |
| `MAX_CONCURRENT_REQUESTS` | `5` | Concurrent scraping requests |
| `RATE_LIMIT_DELAY` | `0.5` | Seconds between page requests |

---

## API Reference

### Wikis

```
POST   /api/wikis                     Register a new wiki
GET    /api/wikis                     List all registered wikis
DELETE /api/wikis/{wiki_id}           Remove wiki + all its data
```

### Scraping

```
POST   /api/scrape/{wiki_id}/start    Start scraping job
POST   /api/scrape/{wiki_id}/stop     Stop running job
GET    /api/scrape/{wiki_id}/status   Job status + progress
GET    /api/scrape/jobs               All job history
WS     /ws/scrape/{wiki_id}           WebSocket live progress stream
```

### Search & Stats

```
POST   /api/search                    Hybrid search
GET    /api/stats/{wiki_id}           Collection stats
```

### Search Request Body

```json
{
  "query": "What are the best champions for beginners?",
  "wiki_id": "uuid-here",
  "top_k": 5,
  "filters": {
    "categories": ["Champions", "Beginner"]
  }
}
```

### Search Response (LLM-ready context blocks)

```json
{
  "query": "What are the best champions for beginners?",
  "wiki_id": "uuid-here",
  "results": [
    {
      "text": "Ashe is one of the most beginner-friendly champions…",
      "score": 0.94,
      "retrieval_source": "hybrid",
      "metadata": {
        "page_title": "Ashe",
        "section_title": "Overview",
        "page_url": "https://leagueoflegends.fandom.com/wiki/Ashe",
        "wiki_id": "uuid-here",
        "categories": ["Champions", "Marksmen"]
      }
    }
  ],
  "total_found": 5
}
```

---

## Frontend Tabs

| Tab | Purpose |
|---|---|
| **Wiki Manager** | Register wikis, view status, delete wikis |
| **Scraping Panel** | Start/stop scrapes, live WebSocket log terminal, job history |
| **Search Tester** | Run hybrid searches with category filters, view reranked results |
| **Stats** | Per-wiki chunk counts, page counts, top categories, storage usage |

---

## Data Flow

1. **Register** a Fandom wiki URL
2. **Scrape** — discovers all pages via MediaWiki API, scrapes them async with rate limiting, resumes from checkpoint on restart
3. **Chunk** — hierarchical section-aware splitting (H2/H3 sections → 400-token sliding window, 80-token overlap)
4. **Embed** — sentence-transformers model encodes each chunk
5. **Store** — chunks go into an isolated ChromaDB collection per wiki; BM25 index rebuilt on completion
6. **Search** — BM25 + dense → RRF merge → cross-encoder rerank → top-K clean results ready for LLM injection

---

## Project Structure

```
wikireel-rag/
├── backend/
│   ├── main.py                   FastAPI app + lifespan setup
│   ├── .env.example              Environment variable template
│   ├── requirements.txt
│   ├── routers/
│   │   ├── wikis.py              Wiki CRUD endpoints
│   │   ├── scraping.py           Scraping jobs + WebSocket
│   │   └── search.py             Hybrid search + stats
│   ├── services/
│   │   ├── scraper.py            Async Fandom wiki scraper
│   │   ├── chunker.py            Section-aware sliding window chunker
│   │   ├── embedder.py           sentence-transformers embedding service
│   │   ├── chroma_store.py       ChromaDB abstraction (one collection/wiki)
│   │   ├── bm25_store.py         BM25 index per wiki (pickle persistence)
│   │   └── search_service.py     Hybrid search + RRF + reranking
│   ├── models/
│   │   └── schemas.py            Pydantic models
│   └── db/
│       └── sqlite_manager.py     SQLite job/wiki/page tracking
└── frontend/
    ├── index.html
    ├── vite.config.js
    ├── tailwind.config.js
    └── src/
        ├── App.jsx
        ├── main.jsx
        ├── index.css
        └── components/
            ├── WikiManager.jsx
            ├── ScrapingPanel.jsx
            ├── SearchPanel.jsx
            └── StatsPanel.jsx
```
