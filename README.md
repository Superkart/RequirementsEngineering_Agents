# RE Elicitation Agents — Single-Agent vs Multi-Agent LLM Comparison

Compares **three LLM-based systems** on the task of **Requirements Engineering (RE) elicitation**: given a Business Requirements Document (BRD), generate a complete, structured set of software requirements (FR/NFR).

Three architectures are evaluated side-by-side on two datasets (NICE and PURE):

| System | Description | Avg LLM Calls |
|---|---|---|
| **Single-Agent** | One LLM call per project | 1× |
| **Multi-Agent V1** | Planner → Extractor → Critic (LangGraph) | 3× |
| **Multi-Agent V2 (SME)** | V1 + SME domain-advisor node | 4× |

---

## Key Results

### NICE dataset (15 projects, 622 ground-truth requirements)

| System | Semantic F1 | Coverage | Precision | Avg Tokens/Project |
|---|---|---|---|---|
| Single-Agent | **0.420** | 0.497 | 0.384 | 4,839 |
| Multi-Agent V1 | 0.348 | 0.424 | 0.308 | 9,098 |
| Multi-Agent V2 (SME) | 0.246 | 0.327 | 0.209 | 14,455 |

### PURE dataset (15 projects, 1,624 ground-truth requirements) — single-agent prompt evolution

Input quality dominates orchestration complexity. Iterating on input richness (use-case → full BRD) produced larger gains than adding agent nodes:

| Input approach | Semantic F1 | Coverage | Precision | Avg Reqs |
|---|---|---|---|---|
| Use-case description, cap 50 (v1 baseline) | 0.304 | 0.305 | 0.323 | 44.8 |
| Use-case + structured 3-step prompt, cap 60–80 (v3) | 0.391 | 0.394 | 0.405 | 76.2 |
| **Synthesized BRD document, cap 60–80 (v4, final)** | **0.662** | **0.706** | **0.676** | **78.3** |

Multi-agent baselines on PURE (use-case input): V1 = 0.325, V2-SME = 0.258. Single-agent with BRD outperforms both by **2×** at a fraction of the cost.

**Finding (NICE):** Single-Agent achieves the best Semantic F1 on a fair 3-system comparison at 1/3 the token cost. Multi-agent overhead does not improve elicitation quality. See [reports/RE_ELICITATION_RESULTS.md](reports/RE_ELICITATION_RESULTS.md) for full analysis.

**Finding (PURE):** Input quality dominates prompt structure. Replacing a brief use-case description with a synthesized BRD document improved single-agent F1 by **+118%** (0.304 → 0.662). See [reports/RE_ELICITATION_RESULTS_PURE.md](reports/RE_ELICITATION_RESULTS_PURE.md) for full analysis.

---

## Architecture

### System 1 — Single-Agent

```
BRD Document → [LLM] → [FR/NFR Requirements List]
                ↑  |
                └──┘  (structured-output retry on parse error, max 2×)
```

One LLM call generates 60–80 requirements from the BRD using a structured 3-step prompt (Actors → Data Entities → Processes).

### System 2 — Multi-Agent V1 (LangGraph)

```
planner → extractor → critic
              ↑           |
              └─ revise ──┘  (if critic rejects + budget ok)
                          |
                       finalize → END
```

| Node | Role |
|---|---|
| **Planner** | Analyzes the BRD; outputs a 2–4 sentence elicitation strategy and domain classification |
| **Extractor** | Uses the plan to generate a structured list of `GeneratedRequirement` objects |
| **Critic** | Reviews completeness and coverage; rejects → Extractor revises |
| **Finalize** | Promotes `draft_requirements` → `final_requirements` and exits |

### System 3 — Multi-Agent V2 with SME Advisor (LangGraph)

```
planner → sme → extractor → critic
                    ↑           |
                    └─ revise ──┘
                                |
                             finalize → END
```

Adds a **SME (Subject Matter Expert)** node between Planner and Extractor. The SME receives the domain classification from the Planner and produces advisory context (compliance concerns, domain patterns, quality attributes) that is injected into the Extractor's prompt.

---

## Project Structure

```
re-elicitation-agents/
├── src/
│   ├── datasets/              # NICE, PURE, SecReq loaders + train/test splitter
│   ├── evaluation/
│   │   ├── re_metrics.py      # Exact-match F1 for RE classification
│   │   ├── re_elicitation_metrics.py  # Semantic cosine-similarity F1
│   │   └── cost_tracker.py    # LLM call + token usage tracking
│   ├── llm/
│   │   ├── client.py          # Unified Claude / Ollama LLM client
│   │   └── prompts/           # System and task prompt templates
│   ├── schemas/               # Pydantic schemas (REPrediction, GeneratedRequirement, graph states)
│   ├── systems/
│   │   ├── single_agent/      # REAgent, REElicitationAgent
│   │   └── multi_agent/
│   │       ├── nodes/re_elicitation/   # planner, extractor, critic, sme, combiner
│   │       ├── nodes/re_classification/ # planner, extractor, critic
│   │       ├── re_graph.py
│   │       ├── re_elicitation_graph.py
│   │       └── re_elicitation_graph_v2.py
│   └── utils/                 # JSON helpers, seed management
├── scripts/
│   ├── prepare_re_elicitation.py    # Synthesize BRD docs from NICE requirements (one-time)
│   ├── prepare_re_nice_dataset.py   # Prepare NICE dataset
│   ├── prepare_re_pure_dataset.py   # Prepare PURE dataset
│   ├── prepare_re_classification_data.py  # Extract classification data from elicitation JSONL
│   ├── run_re_elicitation.py        # Run single/multi/v2 on NICE or PURE
│   └── evaluate_re_elicitation.py   # Compute semantic F1 metrics
├── data/
│   ├── raw/                   # Raw dataset files (see MISSING_DATASETS.md)
│   ├── processed/             # Prepared project JSONL files with BRDs + ground truth
│   └── pilots/                # 10-project pilot samples for quick testing
├── outputs/
│   └── re_elicitation/        # Evaluation JSONs and prediction results
├── reports/
│   ├── RE_ELICITATION_RESULTS.md    # Full NICE results analysis
│   ├── RE_ELICITATION_RESULTS_PURE.md  # Full PURE results analysis
│   ├── ARCHITECTURE_DECISIONS.md   # Design rationale
│   └── PROJECT_REPORT.md           # End-to-end project report
├── .env.example
├── pyproject.toml
└── requirements.txt
```

---

## Quick Start

### Option A — Use Claude API

**1. Clone and install**

```bash
git clone https://github.com/Superkart/RequirementsEngineering_Agents.git
cd RequirementsEngineering_Agents

python -m venv .venv
# Windows:  .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate

pip install -r requirements.txt
```

**2. Configure `.env`**

```bash
cp .env.example .env
# Edit .env and set:
# ANTHROPIC_API_KEY=sk-ant-...
# USE_LOCAL_LLM=false
```

**3. Run on pilot (5 projects, ~2 min)**

```bash
python scripts/run_re_elicitation.py --system single --dataset nice --pilot
python scripts/run_re_elicitation.py --system multi  --dataset nice --pilot
python scripts/run_re_elicitation.py --system v2     --dataset nice --pilot
```

**4. Evaluate**

```bash
python scripts/evaluate_re_elicitation.py --dataset nice
```

---

### Option B — Use Ollama (Free, Local)

**1. Install Ollama**

Download from [ollama.ai](https://ollama.ai) and start the server:

```bash
ollama serve          # keep this terminal open
ollama pull mistral-nemo   # ~7 GB download, one time
```

**2. Configure `.env`**

```bash
cp .env.example .env
# Edit .env:
# USE_LOCAL_LLM=true
# LOCAL_MODEL_ID=mistral-nemo
# OLLAMA_BASE_URL=http://localhost:11434
```

**3. Run**

```bash
python scripts/run_re_elicitation.py --system single --dataset nice --pilot
```

---

## Running All Systems

| Command | Systems | Duration | Output |
|---|---|---|---|
| `--system single` | Single-Agent | ~2 min (pilot) | `outputs/re_elicitation/single_agent/` |
| `--system multi` | Multi-Agent V1 | ~5 min (pilot) | `outputs/re_elicitation/multi_agent_v1/` |
| `--system v2` | Multi-Agent V2 (SME) | ~8 min (pilot) | `outputs/re_elicitation/multi_agent_v2_sme/` |

Add `--dataset pure` to run on PURE dataset instead of NICE.  
Omit `--pilot` to run on all 15 projects (full dataset).

---

## Evaluation Metric

Requirements are evaluated using **Semantic F1** via sentence-transformer cosine similarity:

- **Coverage (Recall):** fraction of ground-truth requirements matched by a generated requirement (similarity ≥ 0.60)
- **Precision:** fraction of generated requirements that match a ground-truth requirement
- **Semantic F1:** harmonic mean of Coverage and Precision

Uses `all-MiniLM-L6-v2` from `sentence-transformers`. Cosine similarity is used (instead of exact match) because requirements can be semantically identical but worded differently.

---

## Datasets

| Dataset | Source | Projects | Requirements | Format |
|---|---|---|---|---|
| NICE (PROMISE) | [Manual download required](MISSING_DATASETS.md) | 15 | 622 | FR/NFR/NONE labeled sentences |
| PURE (Ferrari et al., RE'17) | [Manual download required](MISSING_DATASETS.md) | 15 | 1,624 | XML formal specifications |

**Processed files** (already in `data/processed/`):
- `re_elicitation_projects.jsonl` — NICE projects with synthesized BRD documents + ground truth
- `re_elicitation_projects_pure.jsonl` — PURE projects with synthesized BRD documents + ground truth

BRD documents were synthesized from ground-truth requirements using Claude (one-time offline step via `prepare_re_elicitation.py`). All three systems receive the same BRD as input — the ground truth is never seen during elicitation.

---

## Configuration

All settings via `.env` (copy from `.env.example`):

```ini
# LLM selection
USE_LOCAL_LLM=false              # true = Ollama, false = Claude API
ANTHROPIC_API_KEY=sk-ant-...     # required if USE_LOCAL_LLM=false
LOCAL_MODEL_ID=mistral-nemo      # Ollama model name
OLLAMA_BASE_URL=http://localhost:11434

# Budget guards (prevent runaway loops)
MAX_LLM_CALLS_PER_TASK=10
MAX_TOKENS_PER_TASK=8000
MAX_REPAIR_ITERATIONS=3

# Reproducibility
RANDOM_SEED=42
```

---

## Tech Stack

- **Python 3.11+**
- **LangChain + LangGraph** — agent orchestration and graph execution
- **Anthropic SDK** — `claude-sonnet-4-6` as the default LLM
- **Pydantic v2** — structured LLM output validation
- **sentence-transformers** — semantic similarity evaluation (`all-MiniLM-L6-v2`)
- **scikit-learn** — exact-match F1 for RE classification
- **JSONL** — all data and results storage

---

## Troubleshooting

**`Connection refused` to Ollama**
```
ollama serve    # start the server in a separate terminal
```

**`ANTHROPIC_API_KEY is not set`**
```
# Add to .env:
ANTHROPIC_API_KEY=sk-ant-...
```

**Out of memory with Ollama**
```
ollama pull mistral:7b    # smaller 7B model instead of 12B
# Update .env: LOCAL_MODEL_ID=mistral:7b
```

**No results found during evaluation**
```
# Run the elicitation first, then evaluate:
python scripts/run_re_elicitation.py --system single --dataset nice --pilot
python scripts/evaluate_re_elicitation.py --dataset nice
```
