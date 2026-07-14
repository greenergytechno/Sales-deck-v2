"""
chatbot
-------
NL→SQL analytics chatbot for the Sales Dashboard.

Public surface:
    ChatbotService / ChatbotConfig / Answer   — orchestrator (free-text Q&A)
    run_named_query / list_named_queries       — pre-registered dashboard queries
    validate_sql                               — SQL safety guard
    build_chart_spec                           — result-set → chart spec
"""

from .service import ChatbotService, ChatbotConfig, Answer
from .named_queries import run_named_query, list_named_queries, load_named_query
from .sql_guard import validate_sql, GuardResult
from .visualizer import build_chart_spec
from .nl_to_sql import NLToSQL, NLResult

__all__ = [
    "ChatbotService",
    "ChatbotConfig",
    "Answer",
    "run_named_query",
    "list_named_queries",
    "load_named_query",
    "validate_sql",
    "GuardResult",
    "build_chart_spec",
    "NLToSQL",
    "NLResult",
]
