"""Explainable keyword category classifier used before optional AI enrichment."""

RULES = [
    ("AI Policy / Regulation", ("regulation", "regulatory", "legislation", "lawmakers", "policy", "executive order", "eu ai act")),
    ("AI Security", ("security", "cyberattack", "vulnerability", "safety evaluation", "red team", "deepfake")),
    ("AI Hardware", ("gpu", "chip", "semiconductor", "data center", "datacenter", "compute cluster", "accelerator")),
    ("Robotics", ("robot", "robotics", "humanoid", "autonomous vehicle")),
    ("Computer Vision", ("computer vision", "image generation", "video generation", "vision model")),
    ("AI Agents", ("agent", "agentic", "tool use", "computer use")),
    ("Open Source AI", ("open source", "open-source", "weights released", "hugging face")),
    ("AI Startups", ("startup", "series a", "series b", "seed round", "raises $", "funding round")),
    ("AI Models", ("model release", "model launches", "foundation model", "language model", "llm", "gpt-", "claude", "gemini")),
    ("Research", ("paper", "researchers", "study finds", "arxiv", "benchmark", "scientists")),
    ("Industry / Business", ("acquisition", "acquires", "merger", "earnings", "partnership", "investment")),
    ("AI Tools", ("tool", "app", "plugin", "developer platform", "api launch")),
    ("Generative AI", ("generative", "text-to-image", "text to video", "生成", "image model")),
    ("Big Tech", ("microsoft", "google", "meta", "amazon", "apple", "nvidia", "openai")),
]


def classify_category(title: str, description: str = "", fallback: str = "AI News") -> str:
    text = f"{title} {description}".casefold()
    for category, keywords in RULES:
        if any(keyword in text for keyword in keywords):
            return category
    return fallback if fallback else "AI News"


def is_ai_relevant(title: str, description: str = "") -> bool:
    text = f"{title} {description}".casefold()
    return any(term in text for term in ("ai", "artificial intelligence", "machine learning", "llm", "neural", "robot", "gpt", "model", "deep learning"))
