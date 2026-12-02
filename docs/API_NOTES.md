# API notes

Everything here was verified by reading the installed sources or by running code, not taken from memory. Versions: A2UI protocol v1.0 (message `"version": "1.0"`), `a2ui-core` 0.8.0
(Python models), `@a2ui/lit` 0.17.0 and `@a2ui/web_core` 0.17.0 (renderer), `@a2ui/markdown-it` 0.2.5 (not used at run time; see below), Ollama 0.40.19.

## Protocol (A2UI v1.0)
- Latest published versions on 2026-12-02: npm `@a2ui/lit` 0.17.0, `@a2ui/web_core` 0.17.0, `@a2ui/markdown-it` 0.2.5; PyPI `a2ui-core` 0.8.0, `a2ui-agent-sdk` 0.13.0 (this repository needs only `a2ui-core`).
- Messages: `createSurface`, `updateComponents`, `updateDataModel`, `deleteSurface` (plus function-call messages), each with `"version": "1.0"` (the STRING "1.0"; "v1.0" is rejected).
  `createSurface.catalogId` must equal the Basic Catalog id `https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json`. The surface root is the component whose id is `"root"`
  (there is no `beginRendering`). `updateDataModel.value` is plain JSON (objects and arrays; no `valueString`/`valueMap` encoding); `path` is a JSON pointer, omitted or "/" = whole model.
- Components are flat: `{"id": "t1", "component": "Text", "text": "..."}`. `Text` has `variant: caption | body` only; headings are Markdown in the text (`"## Title"`). `Button` has
  `variant: default | primary | borderless` and `action: {"event": {"name", "context": {key: value-or-binding}}}`. `TextField` uses `value` (not `text`) and `variant: shortText | longText | number |
  obscured`. `ChoicePicker` replaces the old multiple-choice component (`options`, `value` = array or binding, `variant`, `displayStyle: checkbox | chips`). `Row`/`Column` use `justify`/`align`.
  Container children are an id list or a template `{"componentId", "path"}`.
- Data binding is `{"@path": "/absolute"}`; inside a list template a path without a leading slash is relative to the item. The JavaScript renderer also accepts `{"path": ...}`; the Python
  models accept it by field name. This repository only emits `@path`.
- `AgentToRendererMessageListWrapper.model_validate({"messages": [...]})` (a2ui-core) validates the envelope ONLY: any component body passes. Components are validated separately by the
  Basic Catalog models (`TypeAdapter(AnyComponent)`, discriminated on `component`). Python validation of a bare list fails: the wrapper object is required.
- The official examples (`@a2ui/web_core/src/v1_0/schemas/catalogs/basic/examples/*.json`, 43 files) all pass L1 in this repository (tests/test_render.py).

## Renderer (`@a2ui/lit` + `@a2ui/web_core/catalogs/basic/v1`)
- Entry: `new MessageProcessor([basicCatalog], actionHandler?, {errorHandler})`, `processor.model.onSurfaceCreated.subscribe(cb)`, `processor.processMessages(list)`, then an
  `<a2ui-surface>` element with `.surface = surface`. A surface id must be unique for the processor's lifetime, so the app builds a new processor per render. The action handler receives
  `{name, surfaceId, sourceComponentId, timestamp, context}` with the context already resolved.
- The Basic Catalog components render into the LIGHT DOM (`a2ui-basic-text`, `a2ui-card`, `a2ui-list`, ... with plain class names such as `.a2ui-card`, `.a2ui-button-primary`), so ordinary page
  CSS can reach them. They are themed with documented custom properties (`--a2ui-color-primary`, `--a2ui-card-padding`, `--a2ui-button-border-radius`, `--a2ui-column-gap`, ...) and
  `light-dark()`, which is how `app/static/app.css` themes them; no renderer code is patched.
- `Text` renders Markdown through `setMarkdownRenderer(fn)` (global) or, if none is set, logs a console WARNING (not an error) and shows the raw text. The app installs an escaping renderer
  that allows only the `#` heading prefix the builder writes, so data values and model text can never become links, images or HTML. (`@a2ui/markdown-it` is installed but not used.)
- A surface whose root id is missing renders nothing and raises no error; the headless check therefore also requires non-empty visible text.
- `MessageProcessor` validates payloads itself and reports problems through `errorHandler`; the headless check counts any as a render failure.

## Ollama
- 0.40.19 in the container runs the model as `/usr/lib/ollama/llama-server`. llama.cpp's default thread count follows `/proc/cpuinfo` (all CPUs of the VM) and ignores the container's cpuset:
  a 2-CPU container then runs four spinning threads on two CPUs and generates about 0.4 tokens/s. Setting `options.num_thread` fixes it (`--threads 2` for profile B).
- `format` accepts a JSON Schema; `maxItems: 0` is accepted (an empty `enum` is not legal JSON Schema), so the per-request schema narrows `actions`/`blocks` with `maxItems: 0` when the request names none.
- Qwen3 needs `think: false` in the chat request; models that do not support thinking reject it, so it is sent only for Qwen3.
