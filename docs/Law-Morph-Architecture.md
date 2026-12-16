# Law-Morph | Product design and implementation

**Design goal** — An associate should be able to read a claim, follow its citation and inspect the governing language without losing their place. The library is the first complete workflow. Build retrieval on top of evidence the associate can already inspect.

**Implemented in 0.1.0** — React and FastAPI, PDF and HTML import, document navigation, linked chunks, source previews, JSON exports, exact lookup and SQLite keyword search. The four supplied PDFs produced 1,462 passages. Of those, 1,437 are searchable. See the verification notes inside the ZIP for exclusions and test coverage.

**Still planned** — Vector retrieval, generated answers and refusals, saved research, authentication and the evaluation workflow. This version makes no embedding or LLM API calls.

## 1. What reviewers will test

The brief says “It runs end to end on the included sample data and on new data the reviewer provides.” The upload requirement names bare Acts and rules in PDF or HTML from India Code and the official Gazette. The format of their new data is unspecified. Treat both as acceptance cases. The four bundled PDFs are development fixtures.

Use one legal parser with separate PDF and HTML extractors. Use the same import path for preloaded and uploaded files. Specialise in the conventions of Indian statutory texts. Avoid layout assumptions tied to any one publication. Preserve original language and version metadata. The first index covers English text. Flag scans, unreadable material and skipped languages, and keep the original accessible.

## 2. Frontend direction

Use a quiet law-library reading room as the visual reference. A warm paper surface, dark ink and one deep green accent put the statutory text first. Give source warnings an amber treatment with an icon and a short explanation. Use a restrained book mark, thin rules and generous line spacing. Keep metrics, large cards and promotional copy out of the reading area.

| Element | Design decision |
|---|---|
| Colour | Paper #F7F7F2, white page, ink #192F29, evergreen #175844, muted grey-green secondary text, pale gold source highlight |
| Typography | Serif for document names and statutory text. System sans for controls, labels and search. Tabular numerals for counts and pages. |
| Desktop | Slim header above a document and section navigator, flexible reading column and source inspector. Let the reader scroll without moving the controls. |
| Small screens | Collapse navigation and evidence into separate views. Keep the selected citation when switching. Preserve keyboard focus and visible labels. |
| Interaction | Select a provision to read it. Select a passage to see its legal path, page and context. Open the original or copy the citation. Never mix a paraphrase into a quotation. |
| States | Give distinct messages for no matches, incomplete extraction, missing evidence and unavailable services. Use text alongside status colours. |

The React shell grows around these screens.

- **Library** — Import, see warnings, browse the section tree, inspect the source and search the text. Keep technical chunk details behind the evidence panel.
- **Research** — Reuse the navigation column for matters and threads, the centre for questions and answers, and the inspector for citations. Open a source beside the answer. A follow-up inherits the matter and active document filters.
- **Notes** — Pin a provision and version. Include selected answers, dated sources, page references and quotes in an A4 print stylesheet. Hide controls when printing.
- **Evaluation** — Show progress and counts, then list expected and returned paths with clicks through to evidence. Separate refusals, irrelevant citations and provider errors.
- **Sign-in and settings** — Keep first-run credentials, endpoint configuration, local model status and recent errors outside the reading flow.

## 3. Monorepo and backend design

One repository, two build targets. The React app owns HTML, CSS and JavaScript. FastAPI owns JSON, validation and source access. Use Vite with an API proxy for development. Ship the compiled frontend with the release so the reviewer can run the application without installing Node. Keep the release independent of server-side templates.

| Location | Responsibility |
|---|---|
| Root | README, CHANGELOG, .gitignore, .env.example, local untracked .env and launch scripts |
| frontend/ | React components, styles, API client, index.html, package and lock files |
| backend/app/ | FastAPI entry point, format readers, provision parser, chunker and storage. Keep parsing callable without HTTP. |
| backend/tests/ | Structural fixtures, import tests, edge cases, source-link tests and retrieval checks |
| corpus/ | Bundled public originals. Use version hashes for identity only. |
| docs/ | Architecture, verification results and setup notes |
| data/ | Ignored runtime files, imports, SQLite indexes and exports. Keep outside the frontend. |

Keep the first build small. A route validates the request, calls one application operation and returns a typed result. Readers return ordered source blocks. The parser owns legal hierarchy. The chunker only sees provisions and their spans. Neither React nor the embedding provider decides the legal label. Keep versioned API paths under /api/v1. Use a stable document ID, provision ID and chunk ID in responses. The current positional IDs are scoped to one document and parser version. Before enabling saved citations, persist the parser version and source anchors with each pin so reprocessing cannot silently change its target. Return specific errors for unsupported formats, empty extraction and unknown IDs.

For the complete application, store users, sessions, matters, threads, messages, pins, evidence and evaluation runs in SQLite. Scope private material to the signed-in owner. Keep the public corpus shared. Store secrets in environment variables, expose no keys in the UI and log timing and token counts without client questions or evidence text. Keep the development library on loopback until access control is in place.

## 4. Import and chunking contract

```mermaid
flowchart TD
  P[PDF spans and page geometry] --> B[Ordered evidence blocks]
  H[HTML headings and lists] --> B
  B --> T[Provision tree]
  T --> V{Reliable boundary?}
  V -->|Yes| C[Passage and source spans]
  V -->|Parent only| F[Paragraph under verified parent]
  V -->|No| W[Review warning]
  C --> I[Search index]
  F --> I
  I --> R[Restore governing words]
  R --> S[Open versioned source]
```

1. **Read.** Keep the document hash and original bytes. Record page and coordinates for PDF blocks, or element order for HTML. Preserve raw evidence separately from text normalised for search. Never execute uploaded HTML.
2. **Classify.** Infer typography and margins per document. Detect repeated headers, page numbers, contents, annotations, tables and parallel translations. Keep amendment notes outside ordinary search. Capture status warnings alongside the affected provision.
3. **Parse.** Use headings, indentation, numbering sequence and structural cues together. Scope labels to the document, chapter, schedule and part. Keep 3A and 3 separate. A page break alone never ends a provision. Preserve an ambiguous nested label as text under its nearest reliable parent.
4. **Chunk.** Keep a short provision whole. Start a separate passage at each independent duty, definition or coherent clause group. Use an ordered list of source blocks. Restore parent lead-ins, closing conditions, provisos, explanations and related exceptions before answering. Label illustrations explicitly.
5. **Handle tables.** Use detected cells, or infer columns from repeated alignment and header positions. Join a blank-number continuation to its preceding row only when the table structure agrees. Withhold ambiguous evidence. Preserve headers and never put different penalty rows in one chunk.
6. **Inspect.** Show title, document version, path, role, pages, source locations and search text. Inspect both ends of long provisions. A page image or original passage must be available independently of the vector store.

### Chunk size and exactness

Start with short, coherent legal units. Limit overly long passages by child marker, sentence and finally a word boundary. For MiniLM, check the entire input with its matching tokenizer, targeting 120–180 wordpieces for longer passages and at most 240 including headings and context. Prefer zero routine overlap. For last-resort windows preserve fragment order and parent context. The importer counts WordPieces with the bundled vocabulary. Recheck with the final encoder before embedding and split again if necessary. Never truncate a legal exception silently.

For example, Rule 7(2)(b)(iii) can match a question about mitigation. The evidence also needs the Board as recipient from (2) and the timing and extension language in (b). A question about the entire timeline should retrieve both (a) and (b). Use tree relationships to recover that context. A clause beginning with “unless” can reverse an answer.

## 5. Evidence checks before semantic retrieval

| Source | Test |
|---|---|
| IT Act 2000 | Match 125 body headings, including omitted entries. Exclude contents duplicates. Keep the §66A status warning separate from its body. |
| DPDP Act 2023 | Match 44 headings. Keep §8(7)(a) across pages 7–8. Pair all seven Schedule rows with the correct cells. |
| IT Rules 2021 | Match 23 rule labels. Preserve 3A and 4A–4C. Keep historical wording on page 11 out of the body. |
| DPDP Rules 2025 | Match 23 English rule headings and seven schedules. Join Third Schedule row 2 across pages 35–36. |
| Unfamiliar layout | Change margins and type weight, insert a cover, move a page break and import HTML. Verify legal paths and source text. |

The 215-heading inventory came from an earlier layout experiment. It can catch regressions but cannot measure performance on unseen uploads. Keep the inventory in tests only. Reserve a genuinely unseen PDF and HTML document with independent labels for final verification. Report missed headings, extras, incomplete regions and wrong clause attachments separately.

## 6. Retrieval and final release

Use exact reference resolution for explicit citations. For ordinary queries, combine SQLite FTS5 and semantic search using reciprocal rank fusion. Start with 15 candidates from each, deduplicate and expand the best five. Compare against fixed windows on separate development questions. Measure expected section recall and missing qualifiers.

Keep cloud services optional for public development documents. The earlier plan suggests Qdrant Cloud with hosted MiniLM. If using Chroma Cloud, pass embeddings from a separately configured provider and confirm that both the vector store and the provider will be available for the entire test period. Implement only one development adapter. Keep the adapter behind index and search operations. Package a quantized MiniLM ONNX encoder and matching tokenizer, local vectors and a prebuilt index on the release runner. Rebuild the index when the model, preprocessing or source changes. The reviewer must be able to index a new document locally without a Qdrant account.

Use a configurable LLM endpoint such as Groq for generated answers. Send only the question and selected evidence to an approved endpoint. Bind each claim to evidence IDs. Build labels and links on the server, verify quoted spans and check who, when and under what conditions. If insufficient, display “Not found in the loaded documents” with the closest passages. Distinguish provider failure and incomplete ingestion from lack of evidence. Require commencement evidence for claims about current applicability.

Evaluate 40 answerable questions through the actual answer path. Freeze expected provisions before scoring. The minimum is 32/40 with working links. Keep unsupported probes separate, report false refusals, and inspect 20 answers by hand. Test sign-in, owner isolation, threads, pins, printing, errors and re-indexing. Run the release ZIP on a clean machine from the README in under 15 minutes. Include the installer, React build and sources, backend, model assets and notices, corpus, evaluation results, README and CHANGELOG. A five-minute demo fits both portal instructions. Verify the share link before submission.
