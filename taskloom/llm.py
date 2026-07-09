"""Optional summarization/reasoning backends. The default is DETERMINISTIC (extractive, no model),
so a plan that summarizes still yields the same output every run. Swap in LocalModel to route the
one summarize step through a local model — the only place variability can enter a taskloom run."""
from __future__ import annotations

import json
import os
import re
import urllib.request
from typing import List, Optional


class DeterministicProvider:
    """Extractive summarizer: rank sentences by query-term overlap, return the top few in order.
    No model, no randomness — identical input yields identical output."""

    def complete(self, query: str, context: List[str], max_sentences: int = 3) -> str:
        terms = {w.lower() for w in re.findall(r"[a-zA-Z0-9]+", query)}
        sentences: List[str] = []
        for c in context:
            sentences.extend(s.strip() for s in re.split(r"(?<=[.!?])\s+", c) if s.strip())
        def score(s: str) -> int:
            return sum(1 for w in re.findall(r"[a-zA-Z0-9]+", s.lower()) if w in terms)
        ranked = sorted(range(len(sentences)), key=lambda i: (-score(sentences[i]), i))
        keep = sorted(ranked[:max_sentences])
        return " ".join(sentences[i] for i in keep)


class LocalModel:
    """Route summarization through a local Ollama-style endpoint. Never raises; on any failure it
    falls back to the deterministic summarizer so a run always completes."""

    def __init__(self, model: str = None, host: str = None, timeout: int = 60):
        self.model = model or os.environ.get("TASKLOOM_MODEL", "llama3")
        self.host = host or os.environ.get("TASKLOOM_ENDPOINT", "http://127.0.0.1:11434")
        self.timeout = timeout
        self._fallback = DeterministicProvider()

    def complete(self, query: str, context: List[str], max_sentences: int = 3) -> str:
        prompt = (f"Answer in at most {max_sentences} sentences, using only the context.\n\n"
                  f"Context:\n" + "\n".join(context[:8]) + f"\n\nQuestion: {query}\nAnswer:")
        body = json.dumps({"model": self.model, "prompt": prompt, "stream": False,
                           "options": {"temperature": 0.2, "num_predict": 300}}).encode()
        try:
            req = urllib.request.Request(f"{self.host}/api/generate", body,
                                         {"Content-Type": "application/json"})
            out = json.loads(urllib.request.urlopen(req, timeout=self.timeout).read()).get("response", "")
            return out.strip() or self._fallback.complete(query, context, max_sentences)
        except Exception:
            return self._fallback.complete(query, context, max_sentences)
