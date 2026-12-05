"""Topic definitions and matching.

Version one uses a curated keyword taxonomy: transparent, testable and good
enough to prove the pipeline end to end. Each topic lists phrases that count as
a mention; matching is case-insensitive and on word boundaries. Embedding-based
clustering (to discover topics nobody listed) is a later milestone.

Matching has two tiers, tuned on real collected data:
  * the headline (title, plus tags or repo topics) counts on a single hit;
  * body text (abstracts, post text) only counts with two or more hits, because
    a passing mention, such as a paper that uses Qwen as a baseline, doesn't make
    the item *about* that topic.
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
           "ollama", "llm quantization", "model quantization", "weight quantization", "post-training quantization",
           "quantized model", "quantized models", "gguf", "on-device ai"), ("SLM", "SLMs")),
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
           "diffusion models", "text-to-speech", "image editing", "video diffusion")),
    Topic("world-models", "World Models", "Artificial Intelligence",
          "Learned simulators of how environments evolve, used for planning, robotics and games.",
          ("world model", "world models", "world modeling", "learned simulator")),
    Topic("ai-safety", "AI Safety & Alignment", "Artificial Intelligence",
          "Research and practice on making AI systems reliable, honest and controllable.",
          ("ai safety", "ai alignment", "mechanistic interpretability", "interpretability", "jailbreak",
           "jailbreaks", "red teaming", "prompt injection", "reward hacking", "ai risk")),
    Topic("open-source-robotics", "Robotics & Embodied AI", "Robotics",
          "Robots and embodied models learning to act in the physical world.",
          ("robotics", "robot", "robots", "humanoid", "embodied ai", "robot learning",
           "vision-language-action"), ("ROS", "ROS2")),
    Topic("synthetic-data", "Synthetic Data", "Data & Infrastructure",
          "Artificially generated datasets used to train and evaluate models.",
          ("synthetic data", "data augmentation", "synthetic dataset")),
    Topic("gpu-infrastructure", "AI Infrastructure & Chips", "Data & Infrastructure",
          "The GPUs, accelerators and data centres that train and serve models.",
          ("gpu", "gpus", "nvidia", "tpu", "tpus", "ai accelerator", "ai chip", "ai chips", "data center",
           "data centers", "datacenter", "inference chip", "cuda", "hbm")),
    Topic("rust", "Rust", "Languages & Runtimes",
          "Memory-safe systems programming spreading into new codebases.",
          ("rust", "rustlang", "in rust", "rust crate")),
    Topic("webassembly", "WebAssembly", "Languages & Runtimes",
          "Portable, sandboxed binaries running in browsers and on servers.",
          ("webassembly", "wasm", "wasi")),
    Topic("js-runtimes", "JavaScript & TypeScript", "Languages & Runtimes",
          "Runtimes, compilers and tooling across the JavaScript ecosystem.",
          ("bun", "deno", "node.js", "nodejs", "javascript runtime", "typescript")),
    Topic("local-first", "Local-first Software", "Developer Tools",
          "Apps that keep data on the device and sync without depending on a server.",
          ("local-first", "crdt", "crdts", "offline-first")),
    Topic("security", "Security & Vulnerabilities", "Security",
          "Vulnerabilities, malware, compromised packages and the tooling to catch them.",
          ("vulnerability", "vulnerabilities", "zero-day", "supply chain attack", "malware", "ransomware",
           "exploited", "security flaw", "data breach"),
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


def _hits(slug: str, text: str) -> int:
    return sum(len(p.findall(text)) for p in _PATTERNS[slug]) if text else 0


def match_topics(headline: str, body: str = "") -> list[str]:
    """Slugs of every topic the item is about, strongest first.

    A topic matches on one hit in the headline, or two or more in the body.
    """
    scored = []
    for slug in _PATTERNS:
        head, rest = _hits(slug, headline), _hits(slug, body)
        if head or rest >= 2:
            scored.append((3 * head + rest, slug))
    return [slug for _, slug in sorted(scored, key=lambda x: (-x[0], x[1]))]
