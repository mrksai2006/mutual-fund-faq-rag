# Mutual Fund FAQ Assistant For HDFC

A facts-only RAG assistant that answers objective questions about five HDFC mutual fund schemes — expense ratio, exit load, minimum SIP, lock-in, benchmark — with a single source link and zero investment advice.

![Mutual Fund FAQ Assistant answering a factual question](docs/screenshots/answer.png)

## Features

- **Facts-only answers** — classify → retrieve → generate → validate. Every answer is capped at 3 sentences, cites exactly one Groww scheme page, and carries a `Last updated from sources: <date>` footer.
- **Refusals that hold the line** — advisory, comparative, performance-prediction, PII, and out-of-scope queries are refused before retrieval, with a polite message and an educational link.
- **Deterministic guardrails** — the post-generation validator enforces sentence count, citation presence and domain (`groww.in` only), the disclaimer, and no advice language.
- **Grounded retrieval** — local BGE-small embeddings in ChromaDB, scheme-aware and section-routed (e.g. "benchmark" routes to the benchmark section), with a wider candidate pool so the section boost actually reaches the top-k.
- **Daily corpus refresh** — a GitHub Actions workflow scrapes the five Groww pages every day at 10:00 AM IST, rebuilds chunks, and commits the updated corpus and index; failures open a labeled issue.
- **Minimal chat UI** — welcome message, three example questions, visible "Facts-only. No investment advice." disclaimer, citation card, PII warning.

| Advisory query → refusal |
| --- |
| ![Refusal for an advisory question](docs/screenshots/refusal.png) |

## Tech stack

| Layer | Technology |
| --- | --- |
| Backend | Python 3.11, FastAPI, Uvicorn |
| Retrieval | ChromaDB, sentence-transformers (`BAAI/bge-small-en-v1.5`), custom scheme resolver + section router |
| Ingestion | httpx, BeautifulSoup, trafilatura, custom section-aware chunker |
| Generation | Groq (`openai/gpt-oss-120b`, fast model `qwen/qwen3.8-27b`) with rate limiting |
| Frontend | React 18, TypeScript, Vite, Tailwind CSS |
| Tooling | pytest, GitHub Actions |

## Setup and run

Requires Python 3.11+ and Node.js 18+.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # set GROQ_API_KEY

# 1. Build the corpus (fetches the 5 Groww scheme pages, chunks, embeds, indexes)
python scripts/ingest.py --scheme all

# 2. API
uvicorn src.api.main:app --reload --port 8000

# 3. Frontend (second terminal)
cd frontend && npm install && npm run dev
```

Open http://localhost:5173. The frontend proxies `/chat`, `/schemes`, and `/health` to `127.0.0.1:8000` (override with `VITE_API_URL`).

Already-tracked corpus and index are in `data/processed/` and `data/index/`, so retrieval works immediately; the API needs a valid `GROQ_API_KEY` to generate answers.

### Tests

```bash
pytest tests/ -v
```

Tests copy the corpus to a temporary directory before rebuilding the index, so they never modify tracked files under `data/`. Live-Groq tests are marked `integration` and skip when `GROQ_API_KEY` is unset.

### Verify the corpus

```bash
python scripts/verify_ingest.py
```

Fails if any scheme has empty processed text, too few chunks, or Chroma has fewer than 31 vectors.

## How it works

```text
OFFLINE — corpus build (scripts/ingest.py, daily CI)
  Groww scheme page (HTML)
    → fetch (httpx) → parse & normalize (BeautifulSoup + trafilatura)
    → section-aware chunk (5–10 chunks per scheme, metadata: scheme_id, section, source_url, document_date)
    → embed (BGE-small) → ChromaDB upsert

ONLINE — query serving (FastAPI /chat)
  question
    → sanitize (strip HTML, reject PAN/Aadhaar/phone/email)
    → classify intent: factual | advisory | comparative | performance | pii | out_of_scope
         ├─ non-factual → templated refusal + Groww educational link
         └─ factual
              → resolve scheme (exact / partial / disambiguation)
              → route section (expense ratio → Fund overview, benchmark → Investment objective and benchmark, …)
              → dense retrieval (candidate pool, section boost, top-k)
              → generate with Groq (≤3 sentences, context-only prompt)
              → validate (sentences, single citation in groww.in, footer, disclaimer, no advice)
                   ├─ invalid → retry with strict prompt on fast model
                   └─ still invalid / rate-limited → safe low-confidence answer with source link
```

- **Five schemes** (see [`src/config/schemes.yaml`](src/config/schemes.yaml)): HDFC Large Cap, Mid Cap, Small Cap, ELSS Tax Saver, and Gold ETF Fund of Fund (Direct Growth).
- **No session or PII storage** — the API is stateless; rate limiting is in-memory per client.

More detail: [architecture](docs/Architecture.md) · [problem statement](docs/problemStatement.md) · [evaluation](docs/eval.md) · [edge cases](docs/edge-case.md) · [implementation plan](docs/implementation-plan.md).

## Project structure

```text
mutual-fund-faq-rag/
├── src/
│   ├── api/
│   │   ├── main.py              # FastAPI app: /health, /chat, /schemes
│   │   ├── deps.py              # pipeline singleton + index readiness check
│   │   ├── sanitize.py          # HTML strip + PII rejection
│   │   ├── rate_limit.py        # per-client rate limit
│   │   └── routes/chat.py       # POST /chat, GET /schemes
│   ├── config/
│   │   ├── settings.py          # env-driven Settings
│   │   └── schemes.yaml         # the 5 schemes + Groww source URLs
│   ├── ingestion/
│   │   ├── fetcher.py           # download Groww pages
│   │   ├── parser.py            # HTML → normalized text + document date
│   │   ├── chunker.py           # section-aware chunking + metadata
│   │   └── indexer.py           # embed + Chroma upsert / rebuild / refresh
│   ├── retrieval/
│   │   ├── embedder.py          # BGE-small wrapper
│   │   ├── vector_store.py      # Chroma client + collection
│   │   ├── scheme_resolver.py   # query → scheme
│   │   ├── section_router.py    # query → section
│   │   └── retriever.py         # scheme filter + section boost + ranking
│   └── generation/
│       ├── classifier.py        # factual / advisory / comparative / performance / pii / out_of_scope
│       ├── generator.py         # Groq prompt + answer/footer builders
│       ├── groq_client.py       # SDK wrapper, rate-limit retries, model fallbacks
│       ├── rate_limiter.py      # RPM / RPD / TPM / TPD guards
│       ├── refusal.py           # compliant refusal templates
│       ├── validator.py         # sentence / citation / footer / advice checks
│       └── pipeline.py          # classify → retrieve → generate → validate
├── scripts/
│   ├── ingest.py                # CLI: fetch → parse → chunk → embed → index
│   ├── verify_ingest.py         # post-ingest checks (used by CI)
│   └── view_embeddings.py       # inspect the vector store
├── data/
│   ├── processed/<scheme>/      # groww_scheme_page.txt, .meta.json, chunks.jsonl
│   └── index/                   # Chroma persistent store
├── frontend/
│   └── src/                     # App, ChatInput, ChatMessages, WelcomeSection, Header
├── tests/                       # 10 test modules + eval_set.json
├── docs/                        # architecture, eval, edge cases, plan, screenshots
├── .github/workflows/daily-ingest.yml
├── requirements.txt
└── .env.example
```

### API

| Method | Route | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Liveness check |
| `GET` | `/schemes` | List the five schemes with source URLs |
| `POST` | `/chat` | `{ "message": "..." }` → answer or refusal with citation, footer, disclaimer |

### Daily ingestion scheduler

The corpus is refreshed automatically by [`.github/workflows/daily-ingest.yml`](.github/workflows/daily-ingest.yml) every day at 10:00 AM IST (04:30 UTC):

1. Fetch → parse → chunk → embed → Chroma upsert (`python scripts/ingest.py --scheme all --refresh`)
2. Verify (`scripts/verify_ingest.py`) and run retrieval smoke tests
3. Commit updated `data/processed/` and `data/index/` as `chore(ingest): daily corpus refresh YYYY-MM-DD`
4. On failure, open (or comment on) a GitHub issue labeled `ingest-failure`

Manual trigger: `gh workflow run daily-ingest.yml` or Actions → Daily corpus ingest → Run workflow.

## Environment variables

See [`.env.example`](.env.example). Main ones:

| Variable | Required | Default | Purpose |
| --- | --- | --- | --- |
| `GROQ_API_KEY` | Yes (for answers) | — | Groq API key |
| `GROQ_MODEL` | No | `openai/gpt-oss-120b` | Primary generation model |
| `GROQ_MODEL_FAST` | No | `qwen/qwen3.8-27b` | Strict-retry / classifier model |
| `EMBEDDING_MODEL` | No | `BAAI/bge-small-en-v1.5` | Local embedding model |
| `CHROMA_PERSIST_DIR` | No | `data/index` | Vector store path |
| `GROQ_RPM` / `GROQ_RPD` / `GROQ_TPM` / `GROQ_TPD` | No | 10 / 100 / 8K / 200K (free tier) | Rate-limit guards |

## License

MIT — see [LICENSE](LICENSE).
