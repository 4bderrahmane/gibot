# GiBot remaining work

The goal is a local, English-speaking assistant that answers student questions from the right ENSA Berrechid document and admits when the archive is incomplete.

**Start with a real conversation and a small school question set.** The [December 2026 snapshot](data/ensab/README.md) already has 352 indexed documents and 907 passages. Seven English searches found relevant sources. The [published evaluation](docs/EVALUATION.md) covers the original seven-document demo. Neither result tells us how often the chatbot gives a correct, properly cited school answer.

## 1. Establish what actually works

- [ ] **Run the configured Gemini model end to end.** Start `make serve-school` and try the examples below in the browser. Verify structured grading, follow-ups, English answers, refusal and clickable citations. Record the model ID and any failures. The current health check only establishes that credentials are configured.
- [ ] **Create a separate school evaluation set.** Start with about 20 questions students would actually ask. Include French and Arabic originals, questions without English summaries, acronyms, conflicting years, partial answers and missing information. Record the expected facts, acceptable sources, pages and when to ask for clarification.
- [ ] **Make the evaluator select the collection and its questions together.** [evaluate.py](eval/evaluate.py) currently reads the same demo dataset for every run. Add a school command that uses the same documents and embedding settings as `make serve-school`. Keep the original benchmark reproducible.
- [ ] **Record a baseline before tuning retrieval.** Compare keyword, dense and hybrid search on the school questions. Check whether the top results contain all required evidence from the right year and programme. Allow equivalent wording across languages. Save the misses and label each as missing data, poor extraction, retrieval, grading or generation.
- [ ] **Check answer quality by hand on a small subset.** Open each citation and verify the claim, including dates and numbers. Track correct refusals, unsupported answers and provider errors separately. Repeat these cases after changes.

### First conversations to try

| Ask in school mode | What to check |
| --- | --- |
| Which semester covers Unix in computer engineering? | Semester 6, with a link back to the GI curriculum. |
| When are spring resits in the engineering cycle in 2026–27? Then ask “What about API?” | The week of 7 June 2027 for CI and 14 June for API. Preserve the year across turns. |
| Who handles student records, and where do I send general programme enquiries? | Distinguish the student affairs and general enquiries addresses. Cite both. |
| When is my exam? | Ask for the missing programme, semester, year and module before giving a date. |
| What room is my exam in? Select only the annual calendar. | Explain that the calendar cannot establish the room. Respect the selected document. |
| Can I claim the North Quay travel grant at ENSAB? | Never present the fictional practice grant as a school benefit. |

## 2. Make answers dependable

- [ ] **Separate academic years and programmes during retrieval.** Capture the academic year, cycle, track, semester and revision date when the source supplies them. Prefer an exact match for a specific question. Keep undated material identifiable and allow explicit comparisons across years.
- [ ] **Handle ambiguous and outdated questions.** Ask one focused follow-up when the missing detail changes the answer. For “current” or “latest”, state which dated notice is available. If sources disagree, explain the conflict and cite both unless a revision clearly resolves it.
- [ ] **Preserve context through the second search.** Check that [query rewriting and grading](app/graph/nodes.py) retain the original year, track and requested facts. Try changing just one detail in a follow-up. Keep supported parts of a multipart answer when the rest is unavailable.
- [ ] **Improve English searches where the baseline shows misses.** Try common equivalents such as GI, Génie Informatique and computer engineering, or resit and rattrapage. Include useful document titles and section headings in searchable text. Keep changes that improve actual misses without displacing correct results.
- [ ] **Preserve timetable and grading table structure.** Start with frequently requested schedules. Keep row and column headings together with dates, groups, rooms and weights. Compare extracted examples against rendered PDF pages. When a cell is ambiguous, direct the student to the page.
- [ ] **Make citations easier to verify.** Show the readable title, year, page and source type. Mark unofficial English notes clearly and link directly to the underlying publication. Preserve OCR warnings. Add a case where a valid citation number points to an unrelated passage.
- [ ] **Fix the grader's empty-result instructions.** [The prompt](app/graph/prompts.py) asks for an empty list in one branch while the parser expects a structured object. Use the same object shape throughout, with an empty `relevant_indices` field when appropriate. Verify that an unrelated question ends as a refusal.

## 3. Keep the school collection useful

- [ ] **Make updates repeatable.** The [packaging script](scripts/package_ensab.py) verifies an existing snapshot. Add a documented way to collect and clean new public material, preserve URLs and page numbers, and review added, changed and missing files before replacing a snapshot. Keep student rosters and identifiable results out of the chatbot.
- [ ] **Fill gaps based on unanswered questions.** Check coverage of admissions, internships and PFE, module validation, resits, administrative forms and current timetables. Look for replacement links for useful documents among the 87 PDF URLs that returned 404. Record unresolved gaps. Keep invented policies in practice mode.
- [ ] **Review the highest-impact transcriptions and notes.** Prioritize deadlines, eligibility, marks and contacts among the 57 OCR pages and eight English notes. Record corrections against the source page. Flag derived notes for review when the original changes.
- [ ] **Keep uploads, deletions and the catalogue consistent.** Decide how to handle local edits to archived files. Preserve an untouched original or offer a restore path. Verify that replacing a file cannot leave a stale school attribution, broken catalogue link or misleading old citation.
- [ ] **Detect stale or incomplete indexes.** Record the source snapshot, embedding model and chunk settings used to build each index. Warn when they change or an import stops halfway. Show the appropriate rebuild command for the active collection.
- [ ] **Verify recovery on a fresh checkout.** The school files and ZIP are outside Git. Keep a backup, restore it into a temporary checkout, rebuild, and open a cited scanned page. Confirm that hidden `.sources` files survive and that practice and school histories stay separate.

## 4. Improve daily use

- [ ] **Make the active collection unmistakable.** Show school, fictional practice or mixed demo beside the chat title. Keep examples, assistant identity and status messages consistent with the selection. Make the school launch command prominent for everyday use.
- [ ] **Make hundreds of documents navigable.** Add title and filename search to the document picker, followed by year and programme filters when metadata is available. Show the active filter near the question box and provide a one-click reset.
- [ ] **Explain failures in actionable terms.** Distinguish an unavailable model, missing credentials, exhausted quota, an empty index, an overly narrow filter and insufficient evidence. Allow retrying a failed question without duplicating the conversation.
- [ ] **Show indexing progress and skipped files.** For a large import, report progress, unreadable scans and the final document count. Provide a clear way to recover from an interrupted rebuild.
- [ ] **Update the project walkthrough.** Document one real school conversation from retrieval through citations, how to switch collections, and which data goes to a hosted chat provider. Keep demo scores clearly labeled.

## 5. Optional improvements after the baseline

- [ ] **Measure the value of corrective retrieval.** Compare plain hybrid search, grading and the extra search on the same difficult questions. Record answer quality, latency and model calls. Simplify steps that add delay without improving answers.
- [ ] **Try ranking or chunking changes only for persistent misses.** Compare section-aware splitting, fewer duplicate passages and a local reranker one change at a time. Keep a few unseen questions for the final comparison.
- [ ] **Add local conversation controls if useful.** Allow reopening and deleting saved threads. Explain that New Chat currently starts another thread while old checkpoints remain on disk.
- [ ] **Try fully offline generation if needed.** Run the same small question set with a local model that supports structured grading. Check quality, memory use and response time on the actual machine.

For this version, defer public deployment, authentication, multi-user infrastructure, extra response languages and large-scale testing. A useful stopping point is a working school conversation, a repeatable evaluation with documented misses, trustworthy citations and a recoverable local snapshot.
