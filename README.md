# Law-Morph

Law-Morph is a local research library for Indian IT and data protection law. The Day 1 build imports four supplied Acts and rule sets, searches their English provisions and uses a local model to select a passage that answers a question. Each answer quotes stored source text and links to a highlighted provision and the original file.

## Run locally on Windows x64

Use Python 3.11, Node 24 with npm, and PowerShell. Run these commands from the repository root.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
```

In one terminal, start the CPU model server. The first run downloads approximately 519 MB of assets and checks their SHA-256 hashes. Subsequent runs reuse the files under `data/model/`. Keep the terminal open.

```powershell
.\scripts\start-model.ps1
```

In a second terminal, start the application. Startup imports the corpus into `data/library.sqlite3`. Opening the app again preserves uploaded files and citation links.

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Open the [research library](http://127.0.0.1:8000/). Select the Digital Personal Data Protection Act and ask **“What is the short title under section 1?”** Follow the citation, inspect the highlighted text and open the original PDF. Expand **Browse provisions** to inspect other sections and source warnings.

The importer also accepts a text PDF or structured HTML document through **POST /api/v1/documents** in the [API explorer](http://127.0.0.1:8000/docs). Supply a title and choose `Section` for an Act or `Rule` for rules. An identical upload returns the existing document ID. A revised file gets its own ID and keeps the earlier edition readable.

## Model configuration

The supplied launcher runs Qwen2.5-0.5B-Instruct (Q4_K_M) through llama.cpp on loopback port 8081. To use another compatible chat-completions server, edit `endpoint` and `model` in [settings.toml](settings.toml) and restart FastAPI. The endpoint must support JSON object output. `LAW_MORPH_LLM_URL` and `LAW_MORPH_MODEL` override these values. Supply `LAW_MORPH_API_KEY` in the backend process environment if the endpoint requires a key. A configured external endpoint receives the question and retrieved passages. The default runs locally.

If the library opens but a question reports **Answer unavailable**, check the model terminal and the configured endpoint. If the root page returns 404, build the frontend and restart FastAPI. Stop either service with Ctrl+C in its terminal. The current build is intended for a single user on loopback.

## Corpus and coverage

The [corpus manifest](docs/legal_docs/manifest.json) records each bundled file’s checksum, edition description and official reference. The consolidation date of the supplied IT Act copy is unconfirmed. The system quotes the edition held in the library. Assessing which amendments and commencement notifications apply to a matter requires further source review.

| Bundled document | Numbered provisions |
|---|---:|
| Information Technology Act, 2000 | 125 |
| Digital Personal Data Protection Act, 2023 | 44 |
| IT Rules, 2021 | 23 |
| DPDP Rules, 2025 | 23 |

Day 1 retrieval uses exact references and SQLite FTS5. The local model selects one retrieved passage or declines. Every displayed answer comes from a stored character range. Relevance and completeness still need the Day 2 grounding work and later 40-question evaluation. Scans require a text edition. Schedule and appendix layouts, small-print annotations and flagged provisions should be read in the original. Source offsets refer to whitespace-normalised transcription. For HTML, the source location counts extracted blocks.

## Tests

All tests are in [backend/tests](backend/tests). The regular suite uses temporary databases. It covers actual corpus imports, heading inventories, page boundaries, source links, duplicate and failed imports, uploaded examples, model-output checks and error handling.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s backend/tests -v
```

For the complete suite including the real model and browser, start the model, build the frontend and run the following. On Windows the live test uses installed Microsoft Edge. It starts its own FastAPI instance on a free port.

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend/tests/requirements.txt
$env:LAW_MORPH_LIVE = "1"
.\.venv\Scripts\python.exe -m unittest discover -s backend/tests -v
npm.cmd --prefix frontend run lint
```
