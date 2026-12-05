// Bundled sample data, used only when the API isn't reachable (for example on GitHub Pages).
export const demoTrends = [
  { id: 1, name: "AI Agents", category: "Artificial Intelligence", momentum: 92, mentions: 1840, previous_mentions: 1330, change_percent: 38.4, source_count: 3, is_emerging: false, signal_reason: "", summary: "Systems that plan and carry out multi-step tasks using tools." },
  { id: 2, name: "Small Language Models", category: "Artificial Intelligence", momentum: 84, mentions: 1120, previous_mentions: 897, change_percent: 24.8, source_count: 3, is_emerging: false, signal_reason: "", summary: "Compact models built for efficient local and on-device inference." },
  { id: 3, name: "AI Coding Tools", category: "Developer Tools", momentum: 81, mentions: 965, previous_mentions: 810, change_percent: 19.2, source_count: 3, is_emerging: false, signal_reason: "", summary: "Assistants that generate, review, test and maintain code." },
  { id: 4, name: "Robotics & Embodied AI", category: "Robotics", momentum: 73, mentions: 610, previous_mentions: 527, change_percent: 15.7, source_count: 2, is_emerging: false, signal_reason: "", summary: "Robots and embodied models learning to act in the physical world." },
  { id: 5, name: "Synthetic Data", category: "Data & Infrastructure", momentum: 67, mentions: 420, previous_mentions: 383, change_percent: 9.6, source_count: 2, is_emerging: false, signal_reason: "", summary: "Artificially generated datasets used to train and evaluate models." }
];

export const demoActivity = [
  { day: "Mon", signals: 28 }, { day: "Tue", signals: 35 },
  { day: "Wed", signals: 31 }, { day: "Thu", signals: 48 },
  { day: "Fri", signals: 43 }, { day: "Sat", signals: 59 },
  { day: "Sun", signals: 68 }
];

export const demoSources = [
  { id: 1, title: "A practical guide to building reliable AI agents", source: "Hacker News", topic: "AI Agents", url: "https://news.ycombinator.com/", engagement: 0 },
  { id: 2, title: "Open models and efficient inference are evolving quickly", source: "arXiv", topic: "Small Language Models", url: "https://arxiv.org/", engagement: 0 },
  { id: 3, title: "New developer workflows for AI-assisted code review", source: "GitHub", topic: "AI Coding Tools", url: "https://github.com/trending", engagement: 0 }
];
