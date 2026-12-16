# Law-Morph backend implementation plan

Build the backend around the action a reviewer will take first. Ask a question, read an answer, click its citation, and compare the quote with the uploaded Act or rule. Get that working on Day 1. Then use the same evidence path for search, saved threads, printable notes and evaluation.

## Starting point and scope

The repository already contains four PDFs in `docs/legal_docs/`: the IT Act 2000, DPDP Act 2023, IT Rules 2021 and DPDP Rules 2025. Keep them there. The backend has the package layout from the proposed architecture, dependency lists and empty Python modules. The repository architecture note describes an earlier 0.1.0 build and passage counts. Use its difficult examples as regression cases. Establish fresh counts and results from this checkout before reporting progress.

Ship a shared library of Indian IT and data protection Acts and rules, with private matters and threads per user. The release should handle both bundled and newly uploaded text PDFs and HTML. Keep the first searchable corpus in English, retain originals, and tell the reader when a scan, translation or ambiguous layout limits coverage. Questions about judgments, other jurisdictions or personalised advice fall outside this product.

## Implementation choices

| Decision | Implementation | Reason |
|---|---|---|
| Application | One FastAPI application with the existing ingestion, vectorstore, generation, database, auth and evaluation packages. Use Pydantic at HTTP and model-response boundaries. | Each package has a specific job that can be tested without a running web server. |
| Storage | Use Python’s SQLite driver with foreign keys enabled. Keep the schema and parameterised queries in the planned database files. Store original uploads under a generated name in the application data directory. | Transactions, FTS5 and the small corpus fit one database. This simplifies the proposed SQLAlchemy setup and clean installation. |
| Search | SQLite FTS5 for keywords. Run one pinned MiniLM encoder locally using ONNX Runtime and its matching tokenizer. Store normalised chunk vectors with their model revision in SQLite and score them with a NumPy dot product. | An exact scan is easy to check at this corpus size. The existing `vectorstore/` package can own it without a separately installed vector service. |
| Generation | One HTTP client for a configurable chat-completions endpoint. Use one tested model configuration for the release. Set endpoint, model and timeout in a settings file, and read any provider key from the environment. | The same answer pipeline can use a local compatible server or a firm-approved hosted endpoint. A hosted configuration requires the reviewer to have a working key. |
| Delivery | Target one documented install path. Plan for Docker Compose, with the built React app served by FastAPI, a persistent data volume, bundled encoder assets and a pre-indexed seed database. | The reviewer gets one origin, one start command and the four documents on first launch. Node and document downloads stay out of the runtime setup. |

**Resolve the generation dependency on Day 1.** For a self-contained review install, try a compact, redistributable CPU instruction model with a compatible local server as the Compose default. Measure startup, answer quality and latency on an ordinary CPU before committing to its size. If using an external endpoint instead, confirm how the reviewer can access it and test that exact setup on a clean machine. A developer’s private key cannot be a release dependency. This decision affects the install budget more than the choice of web framework.

## Data to persist

| Tables | Minimum data and relationships |
|---|---|
| `documents` | ID, title, Act/rules type, source URL when known, edition or publication date when known, unique content hash, original file path, parser version, import status and warnings. A changed file creates a new version. |
| `sections` | ID, document ID, optional parent ID, display order, kind, legal label stored as text, heading, evidence text and source location. Preserve labels such as `3A`. Scope lookup by document version and full legal path. |
| `chunks` and search index | ID, section ID, ordinal, start/end offsets in section evidence, search text, embedding and encoder revision. Use the chunk ID as the FTS row key. Search representations can be rebuilt from stored evidence. |
| `users`, `sessions` | Unique login, password hash, session token hash, user ID and expiry. |
| `matters`, `threads`, `messages` | Matter owner, matter title, thread’s matter, thread title, ordered messages, role, text, answer status and timestamp. An assistant message is the saved answer. |
| `citations`, `pinned_sections` | Cited message or pinning thread, immutable section/version ID, source offsets and exact quote where applicable. Mark closest matches separately from supporting citations. Make a pin unique within a thread. |
| `usage_logs`, `evaluation_runs` | Request ID, operation, status, model, elapsed time, optional provider token counts. Store evaluation configuration, corpus version hashes, question-level outcomes and totals. JSON is sufficient for results from 40 questions. |

Keep cited source versions readable. If document removal is exposed, archive referenced versions from new searches while preserving their source links. Use the same rule when updating a document. Rebuilding a search index must leave a saved answer’s evidence intact.

## Five working days

### Day 1 · Wednesday 16 December · Corpus to clickable answer

1. **Establish the corpus.** Open all four local PDFs and record title, edition, official source, hash and language coverage in a small manifest. Inspect a contents page, a body heading, a cross-page clause and a schedule before writing the parsing rules. Mark provenance or dates that still need confirmation.
2. **Create the evidence path.** In `extractor.py`, use PyMuPDF for ordered blocks with page anchors and lxml for HTML headings, paragraphs and element anchors. In `processor.py`, retain readable source text and produce a separate cleaned search representation. Strip repeated furniture and contents entries from searchable text. Render uploaded HTML as escaped text.
3. **Parse the reliable structure first.** In `parser.py`, recognise chapters, numbered sections/rules and schedules. Carry the current provision across page breaks. Keep uncertain nested labels under their verified parent. Preserve provisos, explanations and exceptions with their governing text. Flag unreadable or ambiguous spans and exclude them from answer evidence. A file with no reliable provisions gets a visible import error.
4. **Persist and link.** Use `pipeline.py` for both the seed import and a later upload. Return counts and warnings. Commit a ready document, sections, chunks and required index rows together after extraction succeeds. Use the unique file hash to make repeated imports idempotent. Implement section detail and original-file access now, so a bad parser boundary is visible immediately.
5. **Prove one real answer.** Use an explicit provision lookup or FTS5 to retrieve one section. Send it and a question to the chosen LLM. Return one supported statement, the exact quote and a server-built citation. Wire a basic page to open the section and original. Record install prerequisites and model timings while doing this.

**Day 1 acceptance.** Re-run the seed import without duplicate records. Open a provision from each document and compare it with the original. Demonstrate one real question through the basic page. Record actual parser gaps and counts in the daily report.

### Day 2 · Thursday 17 December · Hybrid retrieval and grounded answers

1. **Chunk within a provision.** In `chunker.py`, keep short sections whole. Split longer ones at subsection or clause boundaries, then at sentence boundaries if necessary. Measure the final embedding input with the encoder tokenizer. Start with a ceiling of 240 wordpieces for a 256-token encoder and include the heading in the count. Keep fragment order, offsets and parent labels. Keep a table row with its headers only when cell alignment is reliable.
2. **Build both indexes.** In `embeddings.py` and `indexing.py`, encode local chunks in batches and verify dimensions and model revision. Use the same tokenizer, pooling and normalisation for questions and chunks. Re-indexing an unchanged version must preserve citation targets. Verify a newly uploaded document becomes searchable through both paths.
3. **Rank evidence.** In `retrieval.py`, resolve explicit document-plus-provision references directly. A bare section number can match multiple Acts, so honour a document filter or return the labelled alternatives. For other queries, fetch up to 15 keyword and 15 semantic candidates, combine their ranks using reciprocal rank fusion, and start with five distinct passages. Bring back governing lead-ins and qualifying text from the parent section. Tune on a few development questions separate from the final 40.
4. **Give the model a narrow output contract.** Supply the question and labelled evidence passages. Request either a refusal or a list of short claims, each with an evidence ID and verbatim supporting quote. Conversation history can clarify the question. Retrieve evidence afresh for each turn. For timing, applicability or exceptions, require evidence for the specific qualification being asserted.
5. **Verify before saving or returning.** In `citations.py`, resolve every evidence ID against this request’s retrieved set. Find the quote in the stored evidence, map it to source offsets, and derive the legal label and link on the server. Display the source substring. Permit only traceable whitespace normalisation when matching. Reject empty quotes, dangling IDs, mismatched versions and claims without evidence. Prefer a short extractive answer for a difficult provision. A string match establishes the quote’s origin. Human review must still check its meaning.

| Outcome | Behaviour visible to the reader |
|---|---|
| Supported | Return `answered`, with a verified citation for every claim. Clicking it opens the provision at the supporting passage. |
| Evidence insufficient | Return `not_found` with “Not found in the loaded documents” and up to three labelled closest sections, if available. Keep them outside the answer citations. |
| Invalid model output | Allow one bounded retry with the same evidence. If it still fails validation, show that a verified answer could not be produced. Record the validation failure. |
| Model or index unavailable | Return a service error with a request ID and actionable status. Exclude service failures from refusal counts and count them as misses in the 40-question score. |

**Day 2 acceptance.** Exercise an exact reference, a paraphrase with little keyword overlap, a question with a material exception and an unsupported question. Check that a fabricated ID or quotation never reaches the reader as a citation. Disconnect the model once and verify the visible error.

### Day 3 · Friday 18 December · Library, private research and evaluation set

- **Library.** Expose the common import path for PDF and HTML, document list, import warnings, ordered section tree, source detail and search. Bound upload size and reject unsupported inputs with a specific error. Validate one unfamiliar official PDF and one HTML layout beyond the four development documents.
- **Saved research.** Create a matter, open a thread inside it, ask two questions and reload it. Save the question, assistant reply and citations in one transaction after validation. Use a client request ID unique per thread to avoid duplicate turns on retry. Pin/unpin a section and expose a printable note containing the matter, thread, dated answers, quotes, pins and source links. React can apply print styling to these same saved records.
- **Ownership.** Introduce current-user lookup as soon as private records exist. Resolve each thread through its matter owner for reading, asking, pinning and export. Use a separate connection per request and keep model calls outside SQLite write transactions.
- **Author the 40 cases.** Read the originals and write 40 answerable questions with independently checked expected provision paths. Start with ten per document. Include exact lookups, paraphrased duties, exceptions and easily confused provisions. For multi-part answers list all required provisions and mark any acceptable equivalent paths explicitly. Write additional unsupported probes in a separate list. Freeze the expected answers before the scored run.

**Day 3 acceptance.** Upload a new document and open a citation into it. Restart the app and reopen a saved thread and pinned source. Print a note and compare its quotes with what was saved. A second user cannot read or export the first user’s work.

### Day 4 · Monday 21 December · Evaluation, tests and install rehearsal

- **Run evaluation through production code.** `evaluator.py` calls the same retrieval, generation and verification functions as an interactive question. An authenticated start request creates one run. For this single-process release, an in-process background task can persist each result as it finishes while the screen polls for progress. Mark an interrupted run visibly on restart and allow a new run.
- **Define the score before running it.** A question passes when the verified citations cover every required document/provision pair, all links resolve, and every returned citation is among the case’s accepted supporting paths. A refusal, invalid answer or service error on an answerable case scores zero. **Citation accuracy = passed cases / 40. Release target = at least 32/40.** Report wrong or extra paths per case. Separately display false refusals on the 40, refusal rate on the unsupported probes, and service errors. Record top-five retrieval recall to distinguish missed retrieval from faulty generation.
- **Finish login and diagnostics.** Provide first-user setup, hashed passwords, expiring server-side sessions, logout and owner-scoped routes. Use an HTTP-only same-site cookie and protect state-changing requests against cross-site submission. Log retrieval, generation and total latency plus token usage when available. Keep credentials, client questions and matter contents out of diagnostic logs. Health should show database, corpus/index and model readiness.
- **Exercise the risky seams.** Use the test matrix below. Use a deterministic model stub to test invalid outputs and service failures. Run the scored evaluation and final smoke test against the real release model. Save the run details and results.
- **Rehearse the release.** Build from pinned dependencies, confirm FTS5 availability, package the encoder and seed data, and start against an empty volume. Copy seed data only on first launch. Restart with user data present and confirm it survives. Time the documented setup, including required downloads.

**Day 4 acceptance.** A reviewer can sign in, upload, ask, save, print and start the 40-question evaluation. The screen shows progress, score, expected paths, actual linked paths and errors. Use that evening’s results to prioritise Day 5 fixes.

### Day 5 · Tuesday 22 December · Audit and release

1. Review 20 real answers by hand against the originals. Record the question, expected and actual provision, exact quote, whether it supports the claim, and any missing condition or exception. Check every link. Fix wrong paths or overclaims and rerun affected tests and the full 40 with the frozen expectations.
2. Install the versioned release on a clean machine from the README alone. Target **under 15 minutes** to a usable first answer. Include first-user setup, model configuration, one new upload, a refusal, a saved thread and evaluation startup in the smoke test. Record the environment, actual time and prerequisites.
3. Package source, built UI, corpus and provenance, required model assets and notices, evaluation questions and results, README and CHANGELOG. Cover install, configure, use, troubleshoot, back up and uninstall. Inspect the zip for private keys, credentials and local matter data.
4. Record a **five-minute demo** showing installation and real use. Five minutes fits both video durations in the portal. Submit one viewable Drive or GitHub link containing the versioned zip, video and README, with the final summary on the project page. For each working-day report, record actual work, learning or blocker, next step, hours and an optional work link.

## API contract for the frontend

Keep the proposed route names under `/api/v1`. Use the same citation object across research, threads, notes and evaluation. It needs a document version ID, section ID, human-readable legal path, exact quote, span, page or HTML anchor, and a reader URL. The reader URL opens a human-readable view, with access to the original.

| Flow | Routes | Required behaviour |
|---|---|---|
| Session | `POST /auth/register`, `POST /auth/login`, `GET /auth/me`, `POST /auth/logout` | Create a user, establish the session and invalidate it on logout. |
| Library | `POST /documents`, `GET /documents`, `GET /documents/{id}`, `GET /documents/{id}/sections`, `GET /documents/{id}/source`, `GET /sections/{id}` | Return import results, warnings and navigable evidence. Serve original HTML as a download. |
| Search and ask | `POST /search`, `POST /research/ask` | Accept question and optional document filter. Ask also accepts an optional owned thread and request ID. Return one of the Day 2 outcomes. |
| Matters and threads | `POST /matters`, `GET /matters`, `POST /threads`, `GET /matters/{id}/threads`, `GET /threads/{id}` | Create, list and reopen the user’s research with messages and citations in order. |
| Pins and notes | `POST /threads/{id}/pins`, `DELETE /threads/{id}/pins/{pin_id}`, `GET /threads/{id}/export` | Pin a versioned section and return the saved material needed by the printable page. |
| Evaluation and operations | `POST /evaluation/run`, `GET /evaluation/results`, `GET /evaluation/results/{id}`, `GET /usage`, `GET /health` | Expose run progress and results, scoped usage and minimal health status. Keep settings in a file. |

## Minimum test matrix

| Area | Regression to catch |
|---|---|
| Parser and provenance | Contents heading indexed twice, `3A` merged into `3`, page break dropping a clause, wrong schedule row or language attached. Use the earlier architecture note’s DPDP Act §8(7)(a) and Third Schedule continuation as fixtures after checking them against the local originals. |
| Import consistency | Duplicate upload or midway failure publishes extra/partial sections. Reimporting a changed edition breaks an earlier citation. Empty/scanned PDFs report success. New HTML is readable and safe to display. |
| Retrieval | Exact number returns the wrong Act, a paraphrase misses the right section, a chunk loses its lead-in or exception, or a new document only appears in keyword results. |
| Generation and verification | Fabricated evidence ID, genuine number with an invented quote, prose contradicting a qualifier, empty retrieval, unsupported question and provider timeout. Use manual review for semantic support. |
| Persistence and access | Restart loses a thread, retry duplicates a turn, expired session still works, another user can pin to or export a private thread, or export drops the quote/link. |
| Evaluation and packaging | Multi-section answer gets credit with one required citation missing, failed calls disappear from the denominator, a restart overwrites user data, or the first launch depends on a developer cache. |

If time gets tight, keep the acceptance path intact. A flagged table with an original-page link is preferable to a guessed penalty row. A single tested model endpoint, a working printable page and a reproducible evaluation do more for this submission than provider switching, OCR, a separate vector database or an agent framework.
