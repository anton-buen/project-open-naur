"""
LLM-powered architectural audit engine for cross-domain alignment analysis.

This module orchestrates structured reasoning over project communication ledgers
using Groq's OpenAI-compatible API, extracting domain constraints, risk assessments,
and terminology normalization through Pydantic-validated JSON schemas.
"""

import json
import os
from typing import List, Literal

from dotenv import load_dotenv
from openai import BadRequestError, OpenAI, RateLimitError
from pydantic import BaseModel, ConfigDict, Field

load_dotenv()

GROQ_BASE_URL = "https://api.groq.com/openai/v1"

# Strictly allowlisted Groq Free Plan production models ($0 on Free Plan)
FREE_GROQ_MODELS = (
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
)
DEFAULT_AUDIT_MODEL = "openai/gpt-oss-120b"


def _resolve_groq_api_key() -> str:
    """Resolve GROQ_API_KEY from local .env or Streamlit Cloud secrets."""
    api_key = os.getenv("GROQ_API_KEY")
    if api_key:
        return api_key.strip()

    try:
        import streamlit as st

        if "GROQ_API_KEY" in st.secrets:
            return str(st.secrets["GROQ_API_KEY"]).strip()
    except Exception:
        pass

    raise RuntimeError(
        "Missing GROQ_API_KEY. Set GROQ_API_KEY in your local .env "
        "or in Streamlit Cloud -> Manage app -> Settings -> Secrets."
    )


def _get_client() -> OpenAI:
    """Initialize an OpenAI-compatible client pointed at Groq."""
    return OpenAI(
        base_url=GROQ_BASE_URL,
        api_key=_resolve_groq_api_key(),
    )


class JargonTerm(BaseModel):
    """Represents a caught terminology collision and its strict definition."""

    model_config = ConfigDict(extra="forbid")

    term: str = Field(description="The vague buzzword caught in the ledger")
    definition: str = Field(description="The strict, highly technical definition")


class DomainConstraint(BaseModel):
    """Represents an architectural constraint isolated to a specific engineering discipline."""

    model_config = ConfigDict(extra="forbid")

    domain: Literal["PROD", "FE", "BE", "DEVOPS", "DATA", "UI"] = Field(
        description="The discipline acronym"
    )
    business_impact: str = Field(
        description="The layman translation of the blocker"
    )
    deep_dive: str = Field(
        description="The hardcore, code-level architectural constraint"
    )
    risk_level: Literal["LOW", "MEDIUM", "HIGH"] = Field(description="Risk severity")


class ArchitecturalAudit(BaseModel):
    """
    Structured output of a complete architectural audit.

    Contains global risk assessment, missing disciplinary perspectives,
    isolated domain constraints, and terminology normalization results.
    """

    model_config = ConfigDict(extra="forbid")

    global_risk_score: Literal["LOW", "MEDIUM", "HIGH"] = Field(
        description="Overall risk"
    )
    global_rationale: str = Field(description="Executive summary")
    missing_chairs: List[str] = Field(description="Missing disciplines")
    constraints: List[DomainConstraint]
    jargon_caught: List[JargonTerm] = Field(description="Caught jargon")


def run_architectural_audit(
    chat_ledger: str, target_model: str = DEFAULT_AUDIT_MODEL
) -> ArchitecturalAudit:
    """
    Execute a structured LLM-powered architectural audit over a project communication ledger.

    Enforces Groq Free Plan models only, automatically falling back from
    openai/gpt-oss-120b to openai/gpt-oss-20b if rate-limited.
    """
    client = _get_client()

    # Coerce any legacy caller model (e.g. deepseek-v4-flash-free) onto our free allowlist
    primary_model = (
        target_model if target_model in FREE_GROQ_MODELS else DEFAULT_AUDIT_MODEL
    )
    candidate_models = [primary_model] + [
        m for m in FREE_GROQ_MODELS if m != primary_model
    ]

    schema_definition = ArchitecturalAudit.model_json_schema()
    system_prompt = f"""
    You are Project Naur, an ontological linter and Principal Architect.
    Analyze the following project chat ledger.
    Calculate the cross-domain blast radius, catch vague jargon, and identify if any vital engineering roles (Missing Chairs) are absent from the decision-making process.
    Be brutally objective and highly technical in your deep dives.

    You MUST respond in pure JSON format. Your output must strictly adhere to the following JSON schema:
    {json.dumps(schema_definition)}
    """

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"Here is the raw chat ledger:\n\n{chat_ledger}"},
    ]

    last_error: Exception | None = None
    for model_id in candidate_models:
        try:
            try:
                response = client.chat.completions.create(
                    model=model_id,
                    messages=messages,
                    response_format={
                        "type": "json_schema",
                        "json_schema": {
                            "name": "architectural_audit",
                            "strict": True,
                            "schema": schema_definition,
                        },
                    },
                    temperature=0.1,
                )
            except BadRequestError:
                response = client.chat.completions.create(
                    model=model_id,
                    messages=messages,
                    response_format={"type": "json_object"},
                    temperature=0.1,
                )

            raw_json_string = response.choices[0].message.content or "{}"
            return ArchitecturalAudit.model_validate_json(raw_json_string)
        except RateLimitError as err:
            last_error = err
            continue

    if last_error is not None:
        raise last_error
    raise RuntimeError("All free Groq models are currently rate-limited.")
