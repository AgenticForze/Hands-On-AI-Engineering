# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository Purpose

A curated collection of self-contained, production-ready AI engineering projects organized by category (`ai_agents/`, `rag_apps/`, `multimodal/`, `OCR/`, `audio/`, `fine_tuning/`). Each project lives in its own subdirectory and is fully independent — there is no monorepo build system, shared package, or top-level test runner.

## Running a Project

Every project follows one of two dependency patterns:

**`requirements.txt` projects (majority):**
```bash
cd <category>/<project_name>
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then fill in API keys
```

**`pyproject.toml` projects (use `uv`):**
```bash
cd <category>/<project_name>
uv sync
cp .env.example .env
```

Then launch based on UI framework:
```bash
streamlit run app.py      # Streamlit projects
python app.py             # Gradio or CLI projects
uv run python app.py      # uv-managed projects
```

There are no shared tests, linters, or CI scripts at the repo root. If a project has a `tests/` folder, run it with `pytest` from within that project directory.

## Architecture Patterns

Projects follow three consistent patterns — recognize which one you're working in before editing:

### 1. Streamlit + single file (~35 projects)
All logic in `app.py`. State is managed via `st.session_state`. Examples: `rag_apps/youtube_transcript_rag`, `multimodal/multimodal_weather_app`.

### 2. Gradio + split files (~8 projects)
`agent.py` (or `rag_graph.py`) owns all LLM/retrieval logic and exports a callable or LangGraph `app`; `main.py` (or `app.py`) imports it and wires up the Gradio interface. Examples: `ai_agents/agentic_rag_system` (uses `rag_graph.py` + `main.py`), `ai_agents/startup_analyst` (uses `agent.py` + `app.py`).

### 3. CrewAI / Agno multi-agent CLI
Agent definitions, tool bindings, and crew orchestration in `agent.py`; an optional thin `app.py` adds a UI or CLI wrapper. Examples: `ai_agents/multi_agent_financial_analyst`, `ai_agents/research_team`.

## LLM Provider Conventions

Projects deliberately use multiple providers to showcase the ecosystem. The provider for a given project is set in the agent/model constructor, not via a shared config:

| Provider | How accessed |
|----------|-------------|
| Google Gemini | `langchain-google-genai` or `agno.models.google` |
| Mistral | `langchain-mistralai` or `agno.models.mistral` |
| OpenAI | `openai` SDK or `langchain-openai` |
| OpenRouter (MiniMax, Qwen, DeepSeek) | `agno.models.openai.like.OpenAILike` with `base_url="https://openrouter.ai/api/v1"` |
| Orq.ai (routing) | `agno.models.openai.like.OpenAILike` with Orq base URL |
| Ollama (local) | `langchain-ollama` or direct HTTP |

All API keys are loaded via `python-dotenv` from a `.env` file at the project root. The `.env.example` in each project is the authoritative list of required keys.

## Vector Store Conventions

- **ChromaDB** is the default. Most projects use it in-memory or with a local `./chroma_db` persist directory that is created at runtime and gitignored.
- When a project deletes and recreates the Chroma directory on each run (e.g., `shutil.rmtree(CHROMA_DB_PATH)` before ingestion), that is intentional — re-indexing is part of the upload flow.
- **Qdrant** is used in `rag_apps/rag_agent_with_database_routing` with multiple named collections acting as domain-specific databases.

## Adding a New Project

Mandatory files: `README.md`, `requirements.txt` **or** `pyproject.toml`, `.env.example`, and a main entry-point file.

**Naming:** `snake_case` directory names only (e.g., `my_cool_agent`, not `my-cool-agent`).

**Commit message format:**
- `Add: <project-name>` — new project
- `Fix: <description>` — bug fix
- `Update: <description>` — docs or code update
- `Refactor: <description>` — restructuring

**One project per PR.** PRs must be linked to a GitHub issue created before work begins.

## Environment Variables Pattern

Every project sources its secrets from a local `.env` file via:
```python
from dotenv import load_dotenv
load_dotenv()
os.getenv("SOME_API_KEY")
```

The `.env` file is gitignored. Never commit real keys. The `.env.example` shows every variable the project needs with placeholder values.
