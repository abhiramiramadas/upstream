"""Topic definitions and matching.

Version one uses a curated keyword taxonomy: transparent, testable and good
enough to prove the pipeline end to end. Each topic lists phrases that count as
a mention; matching is case-insensitive and on word boundaries. Embedding-based
clustering (to discover topics nobody listed) is a later milestone.
"""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Topic:
    slug: str
    name: str
    category: str
    summary: str
    phrases: tuple[str, ...]
    exact: tuple[str, ...] = ()   # case-sensitive tokens such as acronyms


TOPICS: tuple[Topic, ...] = (
    Topic("ai-agents", "AI Agents", "Artificial Intelligence",
          "Systems that plan and carry out multi-step tasks using tools.",
          ("ai agent", "ai agents", "agentic", "multi-agent", "autonomous agent", "agent framework",
           "coding agent", "computer use agent", "browser agent")),
    Topic("small-language-models", "Small Language Models", "Artificial Intelligence",
          "Compact models built for efficient local and on-device inference.",
          ("small language model", "small language models", "on-device llm", "local llm", "llama.cpp",
           "ollama", "quantization", "quantized model", "gguf", "edge ai"), ("SLM", "SLMs")),
    Topic("reasoning-models", "Reasoning Models", "Artificial Intelligence",
          "Models that spend extra compute thinking through a problem before answering.",
          ("reasoning model", "reasoning models", "chain-of-thought", "chain of thought", "test-time compute",
           "inference-time scaling")),
    Topic("ai-coding-tools", "AI Coding Tools", "Developer Tools",
          "Assistants that generate, review, test and maintain code.",
          ("ai coding", "coding assistant", "code generation", "copilot", "cursor ide", "claude code",
           "vibe coding", "code review bot", "ai pair programmer")),
    Topic("mcp", "Model Context Protocol", "Developer Tools",
          "An open protocol for connecting AI assistants to tools and data.",
          ("model context protocol", "mcp server", "mcp servers"), ("MCP",)),
    Topic("rag", "Retrieval-Augmented Generation", "Artificial Intelligence",
          "Grounding model answers in retrieved documents and search results.",
          ("retrieval-augmented", "retrieval augmented", "vector database", "vector search", "graphrag"),
          ("RAG",)),
    Topic("multimodal-generation", "Generative Video & Images", "Artificial Intelligence",
          "Models that create images, video, audio and 3D from prompts.",
          ("video generation", "text-to-video", "image generation", "text-to-image", "diffusion model",
           "diffusion models", "text-to-speech", "world model", "world models")),
    Topic("ai-safety", "AI Safety & Alignment", "Artificial Intelligence",
          "Research and practice on making AI systems reliable, honest and controllable.",
          ("ai safety", "ai alignment", "interpretability", "jailbreak", "red teaming", "prompt injection")),
    Topic("open-source-robotics", "Robotics & Embodied AI", "Robotics",
          "Robots and embodied models learning to act in the physical world.",
          ("robotics", "robot", "robots", "humanoid", "embodied ai", "robot learning",
           "vision-language-action"), ("ROS", "ROS2")),
    Topic("synthetic-data", "Synthetic Data", "Data & Infrastructure",
          "Artificially generated datasets used to train and evaluate models.",
          ("synthetic data", "data augmentation", "synthetic dataset")),
    Topic("gpu-infrastructure", "AI Infrastructure & Chips", "Data & Infrastructure",
          "The GPUs, accelerators and data centres that train and serve models.",
          ("gpu", "gpus", "nvidia", "tpu", "accelerator", "data center", "datacenter", "inference chip", "cuda")),
    Topic("rust", "Rust", "Languages & Runtimes",
          "Memory-safe systems programming spreading into new codebases.",
          ("rust", "rustlang", "in rust", "rust crate")),
    Topic("webassembly", "WebAssembly", "Languages & Runtimes",
          "Portable, sandboxed binaries running in browsers and on servers.",
          ("webassembly", "wasm", "wasi")),
    Topic("js-runtimes", "JavaScript Runtimes", "Languages & Runtimes",
          "Node.js alternatives and the tooling built around them.",
          ("bun", "deno", "node.js", "nodejs", "typescript")),
    Topic("local-first", "Local-first Software", "Developer Tools",
          "Apps that keep data on the device and sync without depending on a server.",
          ("local-first", "crdt", "crdts", "offline-first")),
    Topic("security", "Software Supply Chain Security", "Security",
          "Vulnerabilities, compromised packages and the tooling to catch them.",
          ("vulnerability", "zero-day", "supply chain attack", "malware", "ransomware", "exploited", "security flaw"),
          ("CVE",)),
    Topic("quantum-computing", "Quantum Computing", "Emerging Hardware",
          "Progress toward useful, error-corrected quantum computers.",
          ("quantum computing", "quantum computer", "qubit", "qubits", "quantum error correction")),
    Topic("open-weight-models", "Open-weight Models", "Artificial Intelligence",
          "Models whose weights are published for anyone to run and fine-tune.",
          ("open-weight", "open weights", "open-source model", "open source llm", "llama", "mistral",
           "qwen", "deepseek", "gemma", "hugging face")),
)

_PATTERNS = {
    t.slug: [re.compile(r"(?<![\w-])" + re.escape(p) + r"(?![\w-])", re.IGNORECASE) for p in t.phrases]
    + [re.compile(r"(?<![\w-])" + re.escape(e) + r"(?![\w-])") for e in t.exact]
    for t in TOPICS
}
BY_SLUG = {t.slug: t for t in TOPICS}


def match_topics(text: str) -> list[str]:
    """Slugs of every topic the text mentions, strongest (most phrase hits) first."""
    scored = []
    for slug, patterns in _PATTERNS.items():
        hits = sum(1 for p in patterns if p.search(text))
        if hits:
            scored.append((hits, slug))
    return [slug for _, slug in sorted(scored, key=lambda x: (-x[0], x[1]))]
