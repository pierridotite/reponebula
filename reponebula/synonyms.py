"""Words that mean the same thing in tool descriptions, so a request finds a tool that
uses other words. Each group is a set of tokens (as text.tokens gives them: lowercase,
plural folded). A request word pulls in the other words of its groups at a lower weight.
Add a group when the bench or a user shows a miss."""
from __future__ import annotations

GROUPS = [
    "browser chrome chromium playwright puppeteer selenium webdriver",
    "scrape scraper scraping crawl crawler crawling spider extract extraction",
    "android adb",
    "phone mobile smartphone",
    "ios iphone ipad xcode",
    "test testing tester qa e2e",
    "automation automate automated automating",
    "gui ui interface",
    "screen screenshot",
    "llm gpt claude gemini openai anthropic",
    "agent agentic autonomou",
    "rag retrieval",
    "embedding vector semantic",
    "database db sql postgres postgresql mysql sqlite",
    "deploy deployment deploying",
    "doc docs documentation",
    "image picture photo",
    "video movie clip",
    "subtitle caption srt",
    "speech voice tts stt transcription transcribe whisper asr",
    "translate translation i18n localization l10n",
    "chart plot visualization viz graph dashboard",
    "kubernetes k8s",
    "javascript js node nodejs",
    "typescript ts",
    "python py",
    "latex tex",
    "paper arxiv academic scholarly",
    "pdf document",
    "slide presentation deck ppt pptx powerpoint keynote",
    "spreadsheet excel xlsx csv",
    "email mail gmail inbox",
    "chat chatbot assistant",
    "security vulnerability pentest audit",
    "secret credential password",
    "monitor monitoring observability logging",
    "terminal shell cli bash command",
    "editor ide vscode",
    "note notes obsidian notion",
    "calendar schedule scheduling",
    "music audio sound",
    "map maps geo location gis",
    "search find lookup",
    "summarize summary summarization",
    "code coding programming developer",
    "review reviewer",
    "memory remember recall",
    "workflow pipeline orchestration",
    "replay record recording",
]

_INDEX: dict[str, set[str]] = {}
for _g in GROUPS:
    _words = set(_g.split())
    for _w in _words:
        _INDEX.setdefault(_w, set()).update(_words - {_w})


def related(word: str) -> set[str]:
    """Other words of every group that holds `word`."""
    return _INDEX.get(word, set())
