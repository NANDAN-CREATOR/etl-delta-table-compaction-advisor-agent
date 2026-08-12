# Day 27 — ETL Delta Table Compaction Advisor Agent

## Series
**Agentic AI in Data Engineering** — Day 27 of 100

## Concept
An Ollama-powered LLM agent that advises on Delta Lake table compaction
(OPTIMIZE + ZORDER) by enforcing a **MEASURE-BEFORE-COMPACT** guardrail.
The agent collects file stats, query access patterns, and Z-ORDER column
suitability scores before it is allowed to trigger compaction.

## Guardrail: MEASURE-BEFORE-COMPACT
`trigger_optimize` requires **both** signals to be confirmed:

| Signal | Source | Condition |
|---|---|---|
| `file_count_confirmed` | `get_delta_table_stats` | `total_files > small_file_threshold` |
| `query_pattern_confirmed` | `get_query_profile` + `get_zorder_candidates` | scan_ratio > 0.5 AND column score > 0.6 |

If either signal is missing, compaction is blocked with a clear reason.

## Agentic Pattern
- **LLM**: Ollama (`llama3.2`) with tool-calling loop
- **Tools**: 5 tools — stats → query profile → partition dist → Z-ORDER eval → compact
- **Core ETL domain**: Delta Lake small-file problem, OPTIMIZE, ZORDER

## Tool Chain
```
get_delta_table_stats → get_query_profile → get_partition_distribution
    → get_zorder_candidates → trigger_optimize (GUARDRAIL)
```

## Test Scenarios
| Table | Files | Scan Ratio | Expected Outcome |
|---|---|---|---|
| bronze.transactions | 4200 (> 500) | 0.90 | OPTIMIZE triggered with ZORDER BY customer_id |
| silver.orders | 310 (< 500) | 0.15 | Blocked — file count and scan ratio both too low |
| silver.customer_events | 1850 (> 500) | 0.92 | OPTIMIZE triggered with ZORDER BY customer_id, event_type |

## Setup
```bash
pip install ollama
ollama pull llama3.2
python agent.py
```

## Stack
- Python 3.10+
- Ollama (`llama3.2`)
- Delta Lake / Databricks (mocked)
- Spark query profile (mocked)
