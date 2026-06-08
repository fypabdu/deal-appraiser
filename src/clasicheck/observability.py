"""Optional graph run tracing via LangSmith or Langfuse.

Enable by setting TRACE_PROVIDER in the environment and calling configure_tracing()
at application startup. When TRACE_PROVIDER is "none" (the default), all tracing
calls are no-ops so production behavior is unchanged.

LangSmith setup (requires langchain-core):
  TRACE_PROVIDER=langsmith
  LANGCHAIN_API_KEY=<your key>
  LANGCHAIN_PROJECT=<your project name>  (optional, defaults to "clasicheck")

Langfuse setup (requires langfuse):
  TRACE_PROVIDER=langfuse
  LANGFUSE_PUBLIC_KEY=<your key>
  LANGFUSE_SECRET_KEY=<your secret>
"""

import os
from enum import StrEnum

import structlog

log = structlog.get_logger(__name__)


class TracingProvider(StrEnum):
    NONE = "none"
    LANGSMITH = "langsmith"
    LANGFUSE = "langfuse"


def configure_tracing(
    provider: TracingProvider = TracingProvider.NONE,
    *,
    project: str = "clasicheck",
) -> None:
    """Configure optional run tracing. Safe to call multiple times; no-ops when disabled."""
    if provider == TracingProvider.NONE:
        os.environ.pop("LANGCHAIN_TRACING_V2", None)
        log.debug("tracing.disabled")
        return

    if provider == TracingProvider.LANGSMITH:
        os.environ["LANGCHAIN_TRACING_V2"] = "true"
        os.environ.setdefault("LANGCHAIN_PROJECT", project)
        log.info("tracing.langsmith.enabled", project=project)
        return

    if provider == TracingProvider.LANGFUSE:
        # Langfuse integrates with LangChain callbacks; the env vars are set by the caller.
        log.info("tracing.langfuse.enabled", project=project)
        return
