# The baseline arms: the model writes the A2UI itself

The pipeline's claim is relative: a small local model that only PICKS a template and its fields (and lets code build the A2UI) gets more screens right than the same model asked to WRITE
the A2UI messages. To measure that in the same run, with the same scorer, this repository includes two baseline arms. Code: `pocketops/baseline.py`; runner: `pocketops/run.py --arm`.

| arm | what the model returns | decoding |
|---|---|---|
| `pick` (the pipeline) | a ~35-token JSON choice `{template, title, note, fields, blocks, actions}` | schema-constrained: `fields` can only name keys of this tool result, `template` is a fixed enum, `actions` and `blocks` are narrowed to what the request names |
| `write-plain` | the complete `{"messages": [createSurface, updateComponents, updateDataModel]}` | plain prompt, no constraint |
| `write-constrained` | the same | schema-constrained decoding with a compact JSON Schema of the v1.0 message list (`catalog_schema()`) |

## What is identical across the arms
Models, 12 held-out tasks, mock tools and tool results (delivered as real chat tool-call and tool-result messages), 4 samplings per task (three at temperature 0.7 with seeds 101-103,
one greedy), Qwen3 thinking off, the same container and CPU profile, the same guard, the same scorer (L0-L4 with the official v1.0 renderer), the same log format and the same
analysis. Few-shot examples are 3 per prompt, drawn from the 8 dev tasks only, and a task never sees its own example.

## How the baseline prompt is built
* System prompt: a compact description of A2UI v1.0 (the three messages, flat components, the component list with their properties, value and binding forms, templates with relative
  paths, five rules). It is a hand-written cheat sheet, about 700 tokens, not the full specification. Text is in `pocketops/baseline.py` (`SYSTEM_PROMPT`).
* Three worked examples: the user request, the assistant's tool call, the tool result, then the correct reply, for three dev tasks chosen in a fixed order (`FEWSHOT_ORDER`).
  The correct replies are hand-written A2UI v1.0 reference answers, `tasks/reference_answers.json` (all 20 tasks have one). They are tested to pass the same scorer and guard as everything
  else (tests/test_baseline.py) and to conform to the constrained-decoding schema.
* The user turn is the task prompt plus ` Use surfaceId "main".`
* Generation settings: `num_predict` 2048 and `num_ctx` 8192 (the model writes hundreds of tokens); the pipeline arm uses 320 and 4096 because it writes ~35.

## How the constrained schema is built
`catalog_schema()` is a 9 KB JSON Schema (Draft 2020-12) written for this repository: the message list is `createSurface | updateComponents | updateDataModel` objects (at most 4), every
component is a flat object whose `component` is a constant and whose properties are those of the official Basic Catalog models, strings are capped at 200 characters, child lists at 14,
components at 40 per message (the richest reference answer uses 23). It is a SUBSET of the official catalog schema: no function calls, no `checks`, no accessibility attributes (the tasks
need none) and simplified dynamic values (a plain string or an `{"@path": ...}` binding). Reason: the full generated schema is several times larger, and the length caps are what let a
small model's decoding terminate. L1 still validates every output against the full official models, so an output the subset schema allows can still fail L1.

## How the baseline is scored
`pocketops/run.py process_write`: the reply text is the message list; the guard runs on it; both the raw reply ("before the guard") and what the guard delivers ("after the guard") go through
`pocketops/score.py evaluate` exactly as the builder's output does. A reply that does not parse, or has the wrong shape, fails L0/L1 and the screen would be the guard's fallback card.
The 24- and 80-component caps are reported for the baselines too (`strict24`, `relaxed`).

## What the comparison does and does not show
* It is a fair test of "pick and build" against "write", for these models, these 12 tasks, this prompt, and this protocol version. A better prompt, more examples, a larger model, a
  repair loop or a grammar for the full catalogue could move the baseline; none was tuned beyond a first draft checked on the 8 dev tasks (`results/data/dev_checks.csv`).
* The baseline prompt was written by the same author who designed the templates, who knew which mistakes small models make. The comparison therefore favours neither arm by construction, but
  it is not blind.
* The pipeline arm contains design effort the baseline does not: six hand-built templates and the request-scoped enums (`docs/DECISIONS.md`). The point of the comparison is exactly that
  trade: effort spent once on templates against reliability per request.
