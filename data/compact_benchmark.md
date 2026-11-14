# Compact SQuAD benchmark

This benchmark addresses the oversized-request failures in the earlier
11-item experiment. It changes the task from an 8,000-word padded haystack
to compact, multi-paragraph reading comprehension. It does not establish
performance at the earlier long-context scale.

## Source and selection

Source: the [official SQuAD v1.1 development corpus](https://rajpurkar.github.io/SQuAD-explorer/dataset/dev-v1.1.json),
distributed under [CC BY-SA 4.0](https://rajpurkar.github.io/SQuAD-explorer/).
SQuAD consists of human questions and answer spans over Wikipedia passages.
The original article titles and QA identifiers are retained for attribution.

`src.compact_benchmark` excludes **all eleven article titles** previously
evaluated in this repository. For every remaining article, it chooses the
first paragraph of 45–180 words with a valid annotated QA, then its first
valid QA. A fixed seeded shuffle chooses fifteen different articles: three
for development and twelve for evaluation. The selection never examines
model responses. Development and evaluation have no shared articles,
supporting passages, questions or distractors. Public SQuAD examples may have
appeared in a model's pretraining; "held out" here means held out of this
project's method development, not necessarily unseen by the pretrained model.

Each context contains the complete supporting paragraph plus up to four
complete same-article distractors. Distractors are ranked by question-word
overlap, breaking ties by original paragraph index. No gold answer is used
to rank them. Paragraph order is shuffled using the fixed seed and QA ID.
The context has no support labels, answer hints or synthetic answer templates.
Every official valid answer alias remains available to the scorer as metadata.
Generation code must pass only `context` and `question` to model prompts.

## Budget and reproducibility

All contexts have at most 700 words and 4,200 UTF-8 bytes. A deliberately
simple token estimate (`ceil(bytes/3)`) is recorded as a **heuristic**, not an
actual model-token count. Instructions, candidate outputs and completion
allowances also consume the provider's request budget. Preflight the chosen
request budget equally for every condition before evaluating.

Generate offline after the official corpus is available locally:

```powershell
python -m src.compact_benchmark --source data/squad_dev_v1.1.json
```

Outputs:

- `compact_qa_dev.json`: method development only.
- `compact_qa_eval.json`: the fixed final evaluation, with every item reported.
- `compact_qa_manifest.json`: selection rules, source hash, article/QA IDs,
  context hashes, seed and budget.

Freeze the manifest before API runs. Tune on development only, then run all
three conditions on **the same evaluation file** without modifying model,
decoding, scoring, or selection rules between methods. Do not drop difficult
items, reorder after observing outcomes, or regenerate seeds until combined
wins. Retain the original dataset and historical results for comparison.
