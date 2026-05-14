# RE Single-Agent Flow — Complete File & Function Walkthrough

Two separate workflows. Both use the same LLM client. Nothing else is shared.

---

## FLOW 1: RE Classification (no BRD)

**Command to run:**
```
python scripts/run_re_elicitation.py --system single --dataset nice --pilot
```

---

### STEP 1 — Entry Point
**File:** `scripts/run_re_elicitation.py`
**Function:** `main()` (line 205)

What happens:
- Calls `run_re_pilot("data/pilots/nice_pilot10.jsonl", "nice")`
- That file has 10 pre-written requirement sentences from the NICE dataset
- Each sentence already has a ground-truth label (FR/NFR/NONE) — the agent never sees it

---

### STEP 2 — Load data
**File:** `scripts/run_re_elicitation.py`
**Function:** `run_re_pilot(pilot_path, dataset_name)` (line 47)

What happens:
- Calls `load_jsonl("data/pilots/nice_pilot10.jsonl")`
- Returns a list of dicts. Each dict is one sentence:
  ```json
  {
    "id": "nice_00377",
    "text": "System shall let customers cancel their account...",
    "label": "FR",
    "nfr_subtype": null,
    "project_id": "8",
    "source": "nice",
    "split": "test"
  }
  ```
- Creates `REAgent()` and `CostTracker()`
- Loops over every record and calls `agent.classify(rec)`

---

### STEP 3 — Classify one sentence
**File:** `src/systems/single_agent/re_agent.py`
**Function:** `REAgent.classify(record)` (line 26)

What happens:
1. Calls `format_re_classify_prompt(record)` to build the user message
2. Wraps it in `[SystemMessage(SYSTEM_RE), HumanMessage(user_prompt)]`
3. Calls `structured_llm.invoke(messages)` — one Claude API call
4. Gets back a `REPrediction` Pydantic object
5. If the response fails validation → appends error to messages and retries (max 2 retries)
6. If all retries fail → returns safe fallback: `REPrediction(requirement_type="NONE", rationale="parse_failure")`
7. Returns `(REPrediction, {"llm_calls": int, "total_tokens": int})`

---

### STEP 4 — Build the prompt
**File:** `src/llm/prompts/re_prompts.py`
**Function:** `format_re_classify_prompt(record)` (line 28)

What happens:
- Reads `record["text"]` and `record["id"]`
- If `record["source"] == "secreq"`, adds an extra instruction to set `is_security_relevant`
- Returns a string like:
  ```
  Classify the following sentence:

  "System shall let customers cancel their account..."

  Record id: nice_00377

  Respond with a JSON object matching this schema:
  { "id": "...", "requirement_type": "FR"|"NFR"|"NONE", ... }
  ```

**Also used:** `SYSTEM_RE` (line 10) — the system message that defines FR/NFR/NONE and subtypes.
This is the same system message used by multi-agent for fairness.

---

### STEP 5 — LLM call
**File:** `src/llm/client.py`
**Function:** `get_structured_llm(REPrediction)` (line 120)

What happens:
- Reads `USE_LOCAL_LLM` env var
- If Claude: returns `ChatAnthropic(...).with_structured_output(REPrediction)`
  - Claude natively enforces the schema — invalid JSON raises immediately
- If Ollama: returns `OllamaStructuredOutput(llm, REPrediction)`
  - Calls LLM, gets raw text
  - Manually strips markdown fences (` ```json ``` `)
  - Finds `{` `}` boundaries if prose wraps the JSON
  - Runs `json.loads()` then `REPrediction(**data)`

---

### STEP 6 — Output schema
**File:** `src/schemas/re_schema.py`
**Class:** `REPrediction`

What the LLM must return:
```python
{
  "id": "nice_00377",              # echoes back the input id
  "requirement_type": "FR",        # FR | NFR | NONE
  "nfr_subtype": null,             # only set if NFR
  "is_security_relevant": null,    # only set for SecReq records
  "rationale": "This describes a system behavior..."
}
```

---

### STEP 7 — Save results
**File:** `scripts/run_re_elicitation.py`
**Function:** `run_re_pilot()` (line 47, continued)

What happens:
- Appends each `REPrediction` to `predictions` list
- Calls `tracker.record(llm_calls, total_tokens, task_id)` after each sentence
- After all records done:
  - `write_jsonl(predictions, "outputs/single_agent/nice_pilot_<TIMESTAMP>.jsonl")`
  - `tracker.save("outputs/single_agent/nice_cost_<TIMESTAMP>.json")`

---

### STEP 8 — Evaluate
**File:** `src/evaluation/re_metrics.py`
**Functions:** `compute_re_metrics()`, `compute_secreq_metrics()`

What happens:
- Aligns predictions to ground truth by `id`
- Builds `y_true` (from ground truth `label`) and `y_pred` (from `REPrediction.requirement_type`)
- Runs `sklearn.classification_report` → macro F1, per-class precision/recall/F1
- Exact label match: either you predicted `FR` or you didn't

---

## FLOW 2: RE Elicitation (with BRD)

**Command to run:**
```
python scripts/run_re_elicitation.py --system single --dataset nice
```

---

### STEP 1 — Entry Point
**File:** `scripts/run_re_elicitation.py`
**Function:** `main()` (line 205)

What happens:
- Parses `--system` and `--dataset` args
- Sets output suffix (`_pure` if dataset is pure, else empty)
- Loads `data/processed/re_elicitation_projects.jsonl`
- If `--pilot` flag → limits to first 5 projects
- Calls `run_single(projects)`

---

### STEP 2 — Load data
**File:** `scripts/run_re_elicitation.py`
**Function:** `load_jsonl(path)` (line 43)

What happens:
- Reads `data/processed/re_elicitation_projects.jsonl`
- Each line is one project:
  ```json
  {
    "project_id": "1",
    "brd_document": "# Business Requirements Document\n\n**Project:** Exercise Event Monitoring...\n\n1. PROBLEM STATEMENT...",
    "ground_truth_requirements": [
      {"id": "nice_00001", "text": "The system shall...", "label": "FR", ...},
      ...
    ]
  }
  ```
- The BRD was synthesized by Claude from the ground_truth_requirements (in the data prep step)
- The agent only ever sees `brd_document` — it never sees `ground_truth_requirements`

---

### STEP 3 — Run single agent on projects
**File:** `scripts/run_re_elicitation.py`
**Function:** `run_single(projects)` (line 63)

What happens:
- Creates `REElicitationAgent()`
- Loops over every project
- Reads `proj.get("brd_document") or proj.get("use_case_description", "")`
  - The fallback to `use_case_description` is for backward compatibility with older data files
- Calls `agent.elicit(pid, brd_document)` for each project
- Builds result dict with `generated_requirements` and `ground_truth_requirements` together
- After loop: `write_jsonl(results, "outputs/re_elicitation/single_agent/results_claude_<TIMESTAMP>.jsonl")`

---

### STEP 4 — Elicit requirements from BRD
**File:** `src/systems/single_agent/re_elicitation_agent.py`
**Function:** `REElicitationAgent.elicit(project_id, use_case_description)` (line 36)

What happens:
1. Calls `format_elicitation_prompt(brd_document)` to build the user message
2. Wraps it in `[SystemMessage(SYSTEM_RE_ELICITATION), HumanMessage(user_prompt)]`
3. Calls `structured_llm.invoke(messages)` — one Claude API call
4. Gets back `_RequirementsList` Pydantic object (a list of `GeneratedRequirement`)
5. If fails → appends error and retries (max 2 retries)
6. If all retries fail → returns `([], usage)` — empty list, no crash
7. Returns `([req.model_dump() for req in response.requirements], usage)`

---

### STEP 5 — Build the prompt
**File:** `src/llm/prompts/re_elicitation_prompts.py`
**Function:** `format_elicitation_prompt(use_case)` (line 23)

What happens:
- Takes the full BRD text
- Returns a structured prompt telling Claude to work through 3 steps:
  - Step 1 — ACTORS: for every role in the BRD, generate requirements covering their full workflow
  - Step 2 — DATA ENTITIES: for every data object, generate CRUD-style requirements
  - Step 3 — PROCESSES: for every workflow described, generate step-by-step requirements
- Rules: use exact BRD terminology, write operation-level (not feature-level) requirements, do NOT invent NFRs
- Target: generate between 60 and 80 requirements

**Also used:** `SYSTEM_RE_ELICITATION` (line 8) — tells Claude to classify each generated requirement
as FR or NFR, and to not invent NFRs unless the BRD explicitly mentions a quality concern.

---

### STEP 6 — LLM call
**File:** `src/llm/client.py`
**Function:** `get_structured_llm(_RequirementsList)` (line 120)

Same as classification — Claude path uses `.with_structured_output()`,
Ollama path uses `OllamaStructuredOutput` wrapper with manual JSON parsing.

The difference is the schema passed in is `_RequirementsList` not `REPrediction`.

---

### STEP 7 — Output schema
**File:** `src/schemas/re_elicitation_schema.py`
**Class:** `GeneratedRequirement`

What the LLM must return (wrapped in `{"requirements": [...]}`):
```python
{
  "req_id": "R001",
  "text": "The system shall allow investigators to log in using their employee ID and password.",
  "type": "FR",              # FR | NFR only — no NONE here
  "nfr_subtype": null,       # only set if NFR
  "source": "main",
  "rationale": "Investigators need authenticated access to the system."
}
```

60–80 of these objects returned in one LLM call.

---

### STEP 8 — Save results
**File:** `scripts/run_re_elicitation.py`
**Function:** `run_single()` (line 63, continued)

Output file per line:
```json
{
  "project_id": "1",
  "system": "single_agent",
  "generated_requirements": [...60-80 reqs...],
  "llm_calls": 1,
  "total_tokens": 4200,
  "ground_truth_requirements": [...original reqs from NICE...]
}
```

Saved to: `outputs/re_elicitation/single_agent/results_claude_<TIMESTAMP>.jsonl`

---

### STEP 9 — Evaluate
**File:** `scripts/evaluate_re_elicitation.py` → `src/evaluation/re_elicitation_metrics.py`
**Command:** `python scripts/evaluate_re_elicitation.py --dataset nice`
**Function:** `compute_metrics(project_id, system, generated, ground_truth)` (line 65)

What happens:
- Loads the latest results file per system
- For each project: encodes all generated requirement texts and all ground-truth texts
  using `sentence-transformers` (`all-MiniLM-L6-v2`)
- Builds a cosine similarity matrix: `sim[i][j]` = similarity between GT req i and generated req j
- Coverage (recall): for each GT req, is there any generated req with similarity >= 0.6?
- Precision: for each generated req, is there any GT req with similarity >= 0.6?
- Semantic F1 = harmonic mean of coverage and precision
- Also computes FR-only and NFR-only coverage separately
- Calls `aggregate_metrics()` to average across all projects
- Saves full results to `outputs/re_elicitation/evaluation_<TIMESTAMP>.json`

Why cosine similarity and not exact match:
- "The system shall allow admins to deactivate accounts" and
  "The system shall enable administrators to disable user access"
  are the same requirement worded differently — exact match would penalize this.

---

## Where the BRD comes from (data prep — one time only)

**Command:** `python scripts/prepare_re_elicitation.py --dataset nice`
**File:** `scripts/prepare_re_elicitation.py`

Steps:
1. Reads existing `data/processed/re_elicitation_projects_old.jsonl` (has project_id + ground_truth_requirements)
2. For each project, calls Claude with `format_brd_synthesis_prompt()` from `re_elicitation_prompts.py`
3. Claude writes a realistic 8-section BRD from the requirements (Problem Statement, Objectives, Stakeholders, etc.)
4. Skips projects that already have a `brd_document` field
5. Writes to `data/processed/re_elicitation_projects.jsonl`

This is a one-time setup step. Once the JSONL file exists, you never run it again.

---

## File Map

```
CLASSIFICATION (no BRD)                    ELICITATION (with BRD)
──────────────────────────                 ──────────────────────────────────
scripts/
  run_re_elicitation.py  ←entry            run_re_elicitation.py  ←entry
      │ calls                                  │ calls
src/systems/single_agent/
  re_agent.py                              re_elicitation_agent.py
      │ uses                                   │ uses
src/llm/prompts/
  re_prompts.py                            re_elicitation_prompts.py
      │ output validated by                    │ output validated by
src/schemas/
  re_schema.py (REPrediction)              re_elicitation_schema.py (GeneratedRequirement)
      │ LLM via                                │ LLM via
src/llm/
  client.py  (same for both)               client.py  (same for both)
      │ results evaluated by                   │ results evaluated by
src/evaluation/
  re_metrics.py                            re_elicitation_metrics.py
  (sklearn exact F1)                       (cosine similarity F1)

data/
  pilots/nice_pilot10.jsonl                processed/re_elicitation_projects.jsonl
  (10 sentences, pre-labeled)              (full BRD docs + ground truth reqs)

outputs/
  single_agent/                            re_elicitation/single_agent/
  nice_pilot_<TS>.jsonl                    results_claude_<TS>.jsonl
  nice_cost_<TS>.json
```
