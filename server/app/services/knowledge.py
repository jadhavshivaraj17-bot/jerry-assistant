"""Local work profile, rules, and preferences. Nothing here is a personal name."""

from __future__ import annotations


class WorkKnowledge:
    shared = None

    def __init__(self) -> None:
        self.pack: dict | None = None
        self.paused = False
        self.learning = False
        self.learned: list[str] = []

    def reset(self) -> None:
        self.pack = None
        self.paused = False
        self.learning = False
        self.learned = []

    def import_pack(self, body: dict) -> dict:
        self.pack = {
            "profile": str(body.get("profile") or ""),
            "workstreams": _lines(body.get("workstreams")),
            "sources": _lines(body.get("sources")),
            "rules": _lines(body.get("rules")),
            "preferences": _lines(body.get("preferences")),
        }
        return self.view()

    def add_rule(self, rule: str) -> dict:
        text = rule.strip()
        if text and self.pack is not None:
            self.pack["rules"] = [*self.pack["rules"], text]
        return self.view()

    def remove_rule(self, rule: str) -> dict:
        if self.pack is not None:
            self.pack["rules"] = [item for item in self.pack["rules"] if item != rule]
        return self.view()

    def learn(self, note: str) -> None:
        text = note.strip()
        if self.learning and not self.paused and text:
            self.learned.append(text)

    def set_paused(self, paused: bool) -> dict:
        self.paused = paused
        return self.view()

    def wipe(self) -> dict:
        self.reset()
        return self.view()

    def view(self) -> dict:
        return {
            "paused": self.paused,
            "learning": self.learning,
            "pack": self.pack,
            "learned": list(self.learned),
            "context": self.context_block(),
        }

    def context_block(self) -> str:
        if self.paused or not self.pack:
            return ""
        profile = self.pack["profile"].strip()
        work = ", ".join(item for item in self.pack["workstreams"] if item.strip())
        rules = "\n".join(item for item in self.pack["rules"] if item.strip())
        lines = []
        if profile:
            lines.append(f"Work profile: {profile}")
        if work:
            lines.append(f"Active work: {work}")
        if rules:
            lines.append(f"Standing rules:\n{rules}")
        return "\n".join(lines)


def _lines(raw) -> list[str]:
    if not isinstance(raw, list):
        return []
    return [str(item).strip() for item in raw if str(item).strip()]


WorkKnowledge.shared = WorkKnowledge()
