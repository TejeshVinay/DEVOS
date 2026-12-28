"""The shared limit on requests in flight lives with the rest of the model connection code (llm/throttle.py); this keeps the old import path."""

from llm.throttle import ThrottledLLM

__all__ = ["ThrottledLLM"]
