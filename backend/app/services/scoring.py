"""Transparent deterministic article importance scoring."""

from app.models import NewsArticle

HIGH_IMPACT = ("launch", "release", "breakthrough", "open source", "acquisition", "funding", "regulation", "policy", "safety", "security", "benchmark", "chip", "infrastructure")
TECHNICAL = ("model", "llm", "reasoning", "multimodal", "robot", "agent", "research", "training", "inference", "compute")
LOW_SIGNAL = ("opinion", "sponsored", "partner content", "newsletter", "what is", "how to")
TRUSTED_SOURCES = ("openai", "anthropic", "google", "deepmind", "mit", "arxiv", "nature", "reuters", "bloomberg", "nvidia")
NOVELTY = ("first", "new model", "new benchmark", "breakthrough", "unveils", "introduces")
BROAD_IMPACT = ("industry-wide", "billions", "global", "across the industry", "millions of users")


def score_article(article: NewsArticle) -> tuple[float, str]:
    """Return a 1–10 score and explainable signal summary."""
    text = f"{article.title} {article.description}".casefold()
    score = 3.0
    signals = []
    if any(term in text for term in HIGH_IMPACT):
        score += 2.5
        signals.append("major-impact signal")
    if any(term in text for term in TECHNICAL):
        score += 1.5
        signals.append("technical relevance")
    if any(term in text for term in NOVELTY):
        score += 0.75
        signals.append("novelty signal")
    if any(term in text for term in BROAD_IMPACT):
        score += 0.75
        signals.append("broad potential impact")
    if any(name in article.source.casefold() for name in TRUSTED_SOURCES):
        score += 0.75
        signals.append("established or primary source")
    if any(term in text for term in LOW_SIGNAL):
        score -= 2
        signals.append("low-signal wording")
    score = round(max(1.0, min(10.0, score)), 1)
    return score, "; ".join(signals) or "baseline relevance"
