# Evaluating the English chatbot

## What the local experiment found

On the seven bundled documents, hybrid retrieval covered every labeled span for all 29 answerable questions at five passages per query. At six passages BM25 also covered every question. The advantage depends on the retrieval depth and this small corpus.

Each cell counts questions with **all** required spans present somewhere in the returned passages.

| Passages requested | BM25 | Dense | Hybrid |
| ---: | ---: | ---: | ---: |
| 1 | 18/29 | 20/29 | 20/29 |
| 3 | 26/29 | 25/29 | 26/29 |
| 5 | 27/29 | 28/29 | 29/29 |
| 6 | 29/29 | 28/29 | 29/29 |

The run used 31 chunks, 1,400 characters per chunk with 200 characters of overlap, BAAI/bge-small-en-v1.5, Qdrant/bm25 and reciprocal rank fusion. The app defaults to six passages. The CLI defaults to five.

At five passages, hybrid passage precision was 27.59%. Most returned passages contained no labeled span. Passing those extra passages to a model has a cost, even when retrieval coverage is perfect.

Reproduce from the repository root with the default embedding and chunk settings.

```bash
for k in 1 3 5 6; do
    uv run python eval/evaluate.py --mode retrieval --k "$k"
done
```

Reports under `eval/results/` include per-question rankings, matches and misses. These figures measure retrieval before grading, rewriting or generation. They cannot establish that correction improves answers.

## How labels work

The [dataset](../eval/dataset.json) has 29 answerable or partially answerable questions and eight refusal cases. It includes paraphrases, multipart questions and two follow-ups. Retrieval uses a supplied standalone query for each follow-up. Full evaluation supplies the prior conversation and lets the graph resolve the question.

Each answerable item has short required text spans in `evidence`. Matching ignores case and repeated whitespace. A passage from any source can count. A correct filename alone earns nothing. The MATLAB licensing sentence in q15 crosses a PDF page boundary, so its two parts are labeled separately.

| Metric | Per-question calculation |
| --- | --- |
| Evidence recall | Fraction of distinct required spans found |
| All evidence | One if every required span appears, otherwise zero |
| Passage precision | Fraction of returned passages containing at least one span |
| Reciprocal rank | One divided by the first matching rank, or zero for no match |

Reports average each measure across answerable questions. Literal spans can miss equivalent wording or count text without enough surrounding context. This is a development set written against the same small corpus. Relabel it if you change the documents.

## Is correction worth the extra calls?

Run the same questions through four variants. Full evaluation uses the configured model for generation and judging and may incur charges.

```bash
uv run python eval/evaluate.py --mode full --k 5 \
  --variants no_rag hybrid graded corrective --ids q05 q14 q19 q30 q32
```

Remove `--ids` for the whole dataset. The default pair is `no_rag corrective`.

| Variant | Evidence available to the generator |
| --- | --- |
| no_rag | Conversation only |
| hybrid | First retrieved passages without grading |
| graded | Graded passages from the first search |
| corrective | Graded passages with a bounded search for missing evidence |

Compare graded with corrective to isolate the extra search. Inspect answers, citations, graph steps and judge rationales alongside mean latency and chat calls. Timing and call counts exclude judging and index construction. Provider-internal retries may be invisible.

Correctness uses expected facts. Faithfulness asks whether cited passages support factual claims and excludes abstentions and answers without a judgment. Review the refusal and failure counts alongside that conditional score. An invalid grade or citation is a processing failure and earns no credit for correctly refusing an out-of-scope question.

The judge shares the answer model's biases. Read a sample of disagreements manually before drawing conclusions. No hosted answer scores are claimed here.
