"""
models.py
---------
Pydantic request/response models for the FastAPI layer.
"""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


# --- Chat ------------------------------------------------------------------

class ChatTurn(BaseModel):
    role: str = Field(..., description="'user' or 'assistant'")
    content: str


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, description="Natural-language question.")
    history: Optional[list[ChatTurn]] = Field(
        default=None, description="Prior turns for follow-up context."
    )


class QueryResult(BaseModel):
    columns: list[str]
    rows: list[list[Any]]
    row_count: int
    truncated: bool


class ChatResponse(BaseModel):
    ok: bool
    question: str
    explanation: str = ""
    sql: str = ""
    result: Optional[QueryResult] = None
    chart: Optional[dict[str, Any]] = None
    error: Optional[str] = None


# --- Named (dashboard) queries --------------------------------------------

class NamedQueryRequest(BaseModel):
    params: dict[str, Any] = Field(
        default_factory=dict, description="Parameter values the template expects."
    )


class NamedQueryInfo(BaseModel):
    query_name: str
    description: str
    param_names: list[str]
    visualization_type: str


class NamedQueryResponse(BaseModel):
    ok: bool
    query_name: str
    description: str = ""
    sql: str = ""
    result: Optional[QueryResult] = None
    chart: Optional[dict[str, Any]] = None
    error: Optional[str] = None


# --- ETL -------------------------------------------------------------------

class ETLRunResponse(BaseModel):
    ok: bool
    summary: dict[str, Any] = Field(default_factory=dict)
    error: Optional[str] = None
