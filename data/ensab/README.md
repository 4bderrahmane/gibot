# ENSA Berrechid public archive

Local snapshot collected on 5 December 2026 from the [school](https://www-ensab.uh1.ac.ma/) and its [continuing education centre](https://cfc-ensab.uh1.ac.ma/). Open [the searchable catalogue](index.html) locally to browse by title, filename, URL or status. It works offline except for links to the original sites.

## Choose a collection

Stop the previous server before switching. From the repository root, run one command and open [the chatbot](http://127.0.0.1:8000).

| Command | What the chatbot can retrieve |
| --- | --- |
| `make serve-school` | 352 school documents and derived notes, indexed into 907 passages |
| `make serve-practice` | 12 English PDFs about the invented North Quay College |
| `make serve` | Original mixed demo and its existing conversations |

Each has its own local Qdrant index and SQLite chat history. The school profile uses multilingual MiniLM so English questions can find French and Arabic passages. Responses are requested in English. The chat model still follows your existing configuration. With a hosted provider, questions and selected passages leave your computer.

Try asking which semester covers Unix in computer engineering, or when the two cycles hold spring resits in 2026–27. In practice mode, compare the two travel grant years or ask for a library fine that the material never specifies. The original evaluation set targets the mixed demo.

## What was collected

- 96 distinct original PDFs covering 221 pages. The loader uses page text saved beside the documents in `school/.sources/`. OCR was used on 57 pages. Four pages yielded no text. Page numbering is preserved.
- 235 cleaned web pages, six curriculum extracts, six image transcriptions and one converted DOCX. The seven original non-PDF attachments are in `attachments/`.
- Eight explicitly unofficial English notes on calendars, courses, contacts, laboratories and continuing education. Each points to the underlying source.
- 17 short notices kept in `archive/` outside the index. The catalogue records omitted links, duplicates and fetch failures, including 87 PDF links that returned HTTP 404. Likely student rosters were kept out of the index. Link-only entries can lead to personal information.
- The fictional PDFs are isolated in `practice/`. Edit and rerun `uv run python scripts/generate_practice.py` to change those scenarios, then rebuild that index.

The snapshot is incomplete and includes historical notices. Check the original year, programme and page before acting on deadlines, names, marks or timetable cells. OCR and translations can be wrong. School citations include the source URL when the document still matches its recorded digest at ingestion. The publications remain their authors' material. Keep this collection local.

## Moving or rebuilding

The downloaded files and ZIP stay outside Git. Keep a copy of `ensab-corpus.zip` when moving machines. Extract it at the project root, preserving the hidden `.sources` directory. The ZIP contains the data and catalogue. The application code lives in the repository. Model weights may download on first use.

With the server stopped, run `make index-school` or `make index-practice` after changing files. Each rebuild replaces only that profile's index. Launching with an empty index also imports the files automatically. To verify the snapshot and regenerate the offline catalogue and ZIP, run `uv run python scripts/package_ensab.py`. The package uses the files listed in `catalog.json` plus the fictional practice PDFs. It excludes chat history, credentials and vector stores.
