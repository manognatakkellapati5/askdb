"""Prompt builder for Text-to-SQL generation with dialect rules and few-shot examples."""

from __future__ import annotations

from pydantic import BaseModel

from backend.app.core.schema_introspect import DatabaseSchema

_DIALECT_RULES: dict[str, tuple[str, ...]] = {
    "sqlite": (
        "Target dialect is SQLite.",
        "Use strftime('%Y-%m', col) or date(col) for date grouping/filtering; "
        "do not use DATE_TRUNC.",
        "Use LIKE for case-insensitive matching; SQLite does not support ILIKE.",
        "Use double quotes for identifiers only if needed, and single quotes for string literals.",
    ),
    "postgresql": (
        "Target dialect is PostgreSQL.",
        "Use DATE_TRUNC('month', col) for period grouping and CAST/:: for explicit casts.",
        "ILIKE may be used for case-insensitive string matching.",
        "Use double quotes for mixed-case or reserved identifiers and single quotes for strings.",
    ),
}

_DEFAULT_DIALECT_RULES: tuple[str, ...] = (
    "Follow standard ANSI SQL syntax.",
    "Use single quotes for string literals and explicit JOIN ... ON clauses.",
)

FEW_SHOT_EXAMPLES: tuple[tuple[str, str], ...] = (
    (
        "What is the total revenue for each product category?",
        (
            "SELECT c.name AS category, ROUND(SUM(oi.line_total), 2) AS total_revenue "
            "FROM order_items oi "
            "JOIN products p ON oi.product_id = p.id "
            "JOIN categories c ON p.category_id = c.id "
            "JOIN orders o ON oi.order_id = o.id "
            "WHERE o.status != 'cancelled' "
            "GROUP BY c.id, c.name "
            "ORDER BY total_revenue DESC;"
        ),
    ),
    (
        "Show monthly order counts and revenue for completed orders.",
        (
            "SELECT strftime('%Y-%m', order_date) AS month, "
            "COUNT(*) AS order_count, "
            "ROUND(SUM(total_amount), 2) AS revenue "
            "FROM orders "
            "WHERE status = 'completed' "
            "GROUP BY month "
            "ORDER BY month;"
        ),
    ),
    (
        "Who are the top 5 customers by total spending?",
        (
            "SELECT cu.id, cu.name, cu.country, ROUND(SUM(o.total_amount), 2) AS total_spent "
            "FROM customers cu "
            "JOIN orders o ON cu.id = o.customer_id "
            "WHERE o.status != 'cancelled' "
            "GROUP BY cu.id, cu.name, cu.country "
            "ORDER BY total_spent DESC "
            "LIMIT 5;"
        ),
    ),
)


class PromptBuilderError(Exception):
    """Safe domain error raised when a prompt cannot be constructed."""


class BuiltPrompt(BaseModel):
    """Structured prompt payload containing system, user, and combined prompt text."""

    system_prompt: str
    user_prompt: str
    full_prompt: str


def get_dialect_rules(dialect: str) -> tuple[str, ...]:
    """Return SQL dialect guidance lines for the given SQLAlchemy dialect name."""
    return _DIALECT_RULES.get(dialect.strip().lower(), _DEFAULT_DIALECT_RULES)


def _format_few_shot_block() -> str:
    """Format the 3 few-shot question/SQL examples for the demo schema."""
    blocks: list[str] = []
    for idx, (question, sql) in enumerate(FEW_SHOT_EXAMPLES, start=1):
        blocks.append(f"Example {idx}:\nQuestion: {question}\nSQL: {sql}")
    return "\n\n".join(blocks)


def build_system_prompt(schema: DatabaseSchema) -> str:
    """Build the Text-to-SQL system prompt from dialect rules, DDL, and few-shot examples."""
    if not schema.ddl.strip():
        raise PromptBuilderError("Database schema DDL cannot be empty.")

    rules = "\n".join(f"- {rule}" for rule in get_dialect_rules(schema.dialect))
    examples = _format_few_shot_block()

    return (
        "You are an expert SQL data analyst. Translate the user's natural-language question "
        "into a valid, read-only SQL query.\n\n"
        "STRICT OUTPUT INSTRUCTIONS:\n"
        "- Return exactly one SELECT statement, no explanation.\n"
        "- Do not include markdown code fences, comments, or extra prose.\n"
        "- Never emit INSERT, UPDATE, DELETE, DROP, ALTER, CREATE, or PRAGMA statements.\n"
        "- Only reference tables and columns defined in the schema below.\n\n"
        f"DATABASE DIALECT RULES ({schema.dialect}):\n"
        f"{rules}\n\n"
        "DATABASE SCHEMA:\n"
        f"{schema.ddl}\n\n"
        "FEW-SHOT EXAMPLES:\n"
        f"{examples}"
    )


def build_prompt(question: str, schema: DatabaseSchema) -> BuiltPrompt:
    """Construct the complete system, user, and combined prompts for a user question."""
    cleaned_question = question.strip()
    if not cleaned_question:
        raise PromptBuilderError("Question cannot be empty.")

    system_prompt = build_system_prompt(schema)
    user_prompt = (
        f"Question: {cleaned_question}\n"
        "SQL:"
    )
    full_prompt = f"{system_prompt}\n\n{user_prompt}"
    return BuiltPrompt(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        full_prompt=full_prompt,
    )
