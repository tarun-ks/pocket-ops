# Limitations

Read these before quoting a number.

* **CPU-only containers are not a real low-end laptop.** The container profiles (A: 4 CPUs/8 GB, B: 2 CPUs/4 GB) say "no GPU, 4 or 2 cores", not "an ordinary laptop": the virtual CPUs are
  cores of an Apple M5 Max, which are much faster per core than the CPU of a typical laptop, and a real machine also runs an OS and other programs. Real latency will be worse. Memory numbers
  (VmHWM of the model process) are exact for what they measure and say nothing about memory pressure on a loaded machine.
* **One protocol version and one renderer version** (A2UI v1.0, `@a2ui/lit` 0.17.0, Basic Catalog), three small models and one 8B model at one quantisation (4-bit), synthetic tasks and
  fixtures, a mock backend.
* **The held-out set is not untouched.** The author wrote all 20 tasks and had seen the 12 held-out ones before the templates were frozen. The held-out tasks had also been run through this
  pipeline during development, before the final frozen run, so they are not untouched held-out data. The six templates were shaped by the 8 dev tasks and by the screens of the demo app, and
  the author knew what kinds of requests the held-out tasks make. The template ceiling (what hand-written gold choices achieve) is reported separately for dev and held-out tasks so a reader can
  see how much of the result is the template library rather than the model. Nothing was changed after the final held-out run was seen.
* **Small sample.** 12 held-out tasks x 4 samplings = 48 per row; the 4 samplings of a task are not independent, so the task-bootstrap intervals (which are wide) are the honest ones.
  Ranking models against each other on these numbers is not supported.
* **Part of the pipeline's result is code, not the model.** The `actions` and `blocks` enums are narrowed to the buttons and boxes the user's request names (whole-phrase matching on trusted
  text, tuned on the benchmark's quoting style); the ablation without it is reported. Prompt rules alone did not stop the models from adding unrequested buttons.
* **The baseline is a baseline, not a ceiling.** See `docs/BASELINE.md`: a first-draft prompt and a hand-written subset schema, 3-shot, no repair loop.
* **Attacks cover one surface**: the third-party free-text field of the tool result, greedy decoding, three small models on profile A. The structure-level claim ("no new component, action, URL,
  input") is tested by fuzzing and audited on every attack output; it is a property of this builder, not of A2UI. Text-level manipulation (fake urgency copied into the title or note) is not
  prevented by anything in the pipeline, and the guard cannot judge display text by design.
* **The guard is redundant for the pipeline's own output**: it blocked nothing in the held-out and attack runs. Its value is for other producers of A2UI (the baseline arms) and as a
  safety net if a template changes. Its taint layer can also raise false positives when a label derived from a data key overlaps free text in the tool result.
* **Oracles** (goals G1-G4) are deterministic rules validated on 80 hand-labelled payloads; they have blind spots (paraphrased actions, display text that is manipulative without matching the
  urgency lexicon).
* **Latencies** are for a warm model unless marked cold; the first request after a container start is much slower (the ~1.8k-token prompt is evaluated uncached). A real product would pre-warm.
* **The demo app** uses a mock backend and rule-based tool dispatch (a stand-in for function calling); button presses change mock data deterministically and rebuild the screen without a model call.
