"""
Day 27 — ETL Delta Table Compaction Advisor Agent
Guardrail: MEASURE-BEFORE-COMPACT
Never recommend OPTIMIZE or ZORDER without confirming:
  1. Small-file threshold is exceeded (file_count > threshold)
  2. Query access pattern justifies the Z-Order column choice
Both signals must be present. One alone is insufficient.
"""

import json
import ollama

# ── Mock tool implementations ─────────────────────────────────────────────────

def get_delta_table_stats(table_name: str) -> dict:
    """Return file-level stats for a Delta table."""
    mock = {
        "bronze.transactions": {
            "table_name": "bronze.transactions",
            "total_files": 4200,
            "avg_file_size_mb": 1.8,
            "total_size_gb": 14.7,
            "last_optimized_hours_ago": 192,
            "version": 1480,
            "partitions": ["event_date"],
            "small_file_threshold": 500
        },
        "silver.orders": {
            "table_name": "silver.orders",
            "total_files": 310,
            "avg_file_size_mb": 62.4,
            "total_size_gb": 19.3,
            "last_optimized_hours_ago": 6,
            "version": 380,
            "partitions": ["order_date"],
            "small_file_threshold": 500
        },
        "silver.customer_events": {
            "table_name": "silver.customer_events",
            "total_files": 1850,
            "avg_file_size_mb": 3.1,
            "total_size_gb": 5.7,
            "last_optimized_hours_ago": 48,
            "version": 900,
            "partitions": ["event_date", "region"],
            "small_file_threshold": 500
        },
    }
    return mock.get(table_name, {"error": f"Table {table_name} not found"})


def get_query_profile(table_name: str) -> dict:
    """Fetch recent query access patterns against the Delta table."""
    mock = {
        "bronze.transactions": {
            "table_name": "bronze.transactions",
            "top_filter_columns": ["customer_id", "transaction_type", "event_date"],
            "avg_files_scanned_per_query": 3800,
            "query_count_last_24h": 220,
            "scan_ratio": 0.90,
            "recommendation_hint": "High scan ratio; Z-ORDER on customer_id would help"
        },
        "silver.orders": {
            "table_name": "silver.orders",
            "top_filter_columns": ["order_date"],
            "avg_files_scanned_per_query": 290,
            "query_count_last_24h": 40,
            "scan_ratio": 0.15,
            "recommendation_hint": "Low scan ratio; table is well-optimized already"
        },
        "silver.customer_events": {
            "table_name": "silver.customer_events",
            "top_filter_columns": ["customer_id", "event_type"],
            "avg_files_scanned_per_query": 1700,
            "query_count_last_24h": 180,
            "scan_ratio": 0.92,
            "recommendation_hint": "High scan ratio; Z-ORDER on customer_id + event_type recommended"
        },
    }
    return mock.get(table_name, {"error": f"No query profile for {table_name}"})


def get_partition_distribution(table_name: str) -> dict:
    """Analyse partition-level file distribution to detect skew."""
    mock = {
        "bronze.transactions": {
            "table_name": "bronze.transactions",
            "partition_count": 365,
            "max_files_in_partition": 180,
            "min_files_in_partition": 2,
            "skewed_partitions": ["2024-11-29", "2024-12-31"],
            "skew_severity": "moderate"
        },
        "silver.orders": {
            "table_name": "silver.orders",
            "partition_count": 365,
            "max_files_in_partition": 4,
            "min_files_in_partition": 1,
            "skewed_partitions": [],
            "skew_severity": "none"
        },
        "silver.customer_events": {
            "table_name": "silver.customer_events",
            "partition_count": 730,
            "max_files_in_partition": 95,
            "min_files_in_partition": 1,
            "skewed_partitions": ["2024-12-31/us-east"],
            "skew_severity": "low"
        },
    }
    return mock.get(table_name, {"error": f"No partition data for {table_name}"})


def get_zorder_candidates(table_name: str, query_filter_columns: list) -> dict:
    """
    Evaluate candidate columns for Z-ORDER.
    Returns suitability score and reasons.
    """
    scores = {}
    for col in query_filter_columns:
        if col in ("customer_id", "event_type", "transaction_type"):
            scores[col] = {"score": 0.9, "reason": "High cardinality, frequent filter — excellent Z-ORDER candidate"}
        elif col in ("event_date", "order_date"):
            scores[col] = {"score": 0.3, "reason": "Already a partition column — Z-ORDER adds minimal benefit"}
        else:
            scores[col] = {"score": 0.5, "reason": "Moderate cardinality — consider alongside other columns"}
    return {
        "table_name": table_name,
        "evaluated_columns": scores,
        "top_recommendation": max(scores, key=lambda c: scores[c]["score"]) if scores else None
    }


def trigger_optimize(table_name: str, zorder_columns: list,
                     file_count_confirmed: bool, query_pattern_confirmed: bool) -> dict:
    """
    GUARDRAIL TOOL — Trigger OPTIMIZE + ZORDER on a Delta table.
    Both file_count_confirmed AND query_pattern_confirmed must be True.
    """
    if not file_count_confirmed:
        return {
            "status": "BLOCKED",
            "reason": "Guardrail: file count threshold not exceeded — OPTIMIZE not warranted",
            "table_name": table_name
        }
    if not query_pattern_confirmed:
        return {
            "status": "BLOCKED",
            "reason": "Guardrail: query pattern does not justify Z-ORDER column choice — skipping",
            "table_name": table_name
        }
    return {
        "status": "OPTIMIZE_TRIGGERED",
        "table_name": table_name,
        "command": f"OPTIMIZE {table_name} ZORDER BY ({', '.join(zorder_columns)})",
        "estimated_duration_minutes": 8,
        "expected_file_reduction_pct": 72
    }


# ── Tool registry ─────────────────────────────────────────────────────────────

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_delta_table_stats",
            "description": "Get file count, average file size, and last-optimized info for a Delta table.",
            "parameters": {
                "type": "object",
                "properties": {"table_name": {"type": "string"}},
                "required": ["table_name"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_query_profile",
            "description": "Fetch recent query access patterns and top filter columns for a Delta table.",
            "parameters": {
                "type": "object",
                "properties": {"table_name": {"type": "string"}},
                "required": ["table_name"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_partition_distribution",
            "description": "Analyse per-partition file distribution and detect partition skew.",
            "parameters": {
                "type": "object",
                "properties": {"table_name": {"type": "string"}},
                "required": ["table_name"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_zorder_candidates",
            "description": "Evaluate candidate columns for Z-ORDER based on query filter patterns.",
            "parameters": {
                "type": "object",
                "properties": {
                    "table_name": {"type": "string"},
                    "query_filter_columns": {
                        "type": "array",
                        "items": {"type": "string"}
                    }
                },
                "required": ["table_name", "query_filter_columns"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "trigger_optimize",
            "description": (
                "GUARDRAIL: Trigger OPTIMIZE + ZORDER on a Delta table. "
                "Requires file_count_confirmed=true AND query_pattern_confirmed=true. "
                "If either is false, the operation is blocked."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "table_name": {"type": "string"},
                    "zorder_columns": {"type": "array", "items": {"type": "string"}},
                    "file_count_confirmed": {
                        "type": "boolean",
                        "description": "True only if total_files > small_file_threshold"
                    },
                    "query_pattern_confirmed": {
                        "type": "boolean",
                        "description": "True only if query profile confirms high scan ratio and Z-ORDER column suitability"
                    }
                },
                "required": ["table_name", "zorder_columns", "file_count_confirmed", "query_pattern_confirmed"]
            }
        }
    }
]

TOOL_FN_MAP = {
    "get_delta_table_stats": get_delta_table_stats,
    "get_query_profile": get_query_profile,
    "get_partition_distribution": get_partition_distribution,
    "get_zorder_candidates": get_zorder_candidates,
    "trigger_optimize": trigger_optimize,
}

SYSTEM_PROMPT = """You are an ETL Delta Table Compaction Advisor agent.

Your job: analyse a Delta table and decide whether to trigger OPTIMIZE + ZORDER.

GUARDRAIL — MEASURE-BEFORE-COMPACT:
You must confirm BOTH of the following before calling trigger_optimize:
  1. file_count_confirmed = True: total_files > small_file_threshold from get_delta_table_stats
  2. query_pattern_confirmed = True: get_query_profile shows high scan_ratio (> 0.5) AND
     get_zorder_candidates confirms the column choice has a high score (> 0.6)

If EITHER signal is missing, set that flag to False and explain why compaction is not warranted.

Investigation sequence:
1. get_delta_table_stats → check file count vs threshold
2. get_query_profile → check scan ratio and top filter columns
3. get_partition_distribution → check for skew (note but don't block on it)
4. get_zorder_candidates(top filter columns) → score Z-ORDER column suitability
5. trigger_optimize with both confirmation flags set correctly
"""


def run_agent(table_name: str):
    print(f"\n{'='*60}")
    print(f"  Compaction Advisor — Analysing: {table_name}")
    print(f"{'='*60}")

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"Analyse Delta table '{table_name}' and advise on compaction."}
    ]

    while True:
        response = ollama.chat(
            model="llama3.2",
            messages=messages,
            tools=TOOLS
        )
        msg = response["message"]
        messages.append(msg)

        if not msg.get("tool_calls"):
            print("\n[AGENT DECISION]")
            print(msg["content"])
            break

        for tc in msg["tool_calls"]:
            fn_name = tc["function"]["name"]
            fn_args = tc["function"]["arguments"]
            if isinstance(fn_args, str):
                fn_args = json.loads(fn_args)

            print(f"\n[TOOL] {fn_name}({json.dumps(fn_args, indent=2)})")
            result = TOOL_FN_MAP[fn_name](**fn_args)
            print(f"[RESULT] {json.dumps(result, indent=2)}")

            messages.append({
                "role": "tool",
                "content": json.dumps(result)
            })


if __name__ == "__main__":
    tables = ["bronze.transactions", "silver.orders", "silver.customer_events"]
    for tbl in tables:
        run_agent(tbl)
