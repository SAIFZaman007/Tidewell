"""Keeps internal tool syntax out of what the customer sees.

A model sometimes writes a tool call as ordinary text, for example
"use_default_api:find_visit_slots" or "print(default_api.lookup_order(...))", instead of
(or next to) really calling the tool. The system prompt forbids it, but a prompt is not a
guarantee, so the text is also cleaned here, for every provider, while it streams.

The reply is released word by word. A line that may contain tool syntax (it has an
underscore or a backtick, which customer replies do not need) is held until it is complete,
then cleaned.
"""

import re
from collections.abc import Callable, Iterable

EventSink = Callable[[str, str], None]


class ReplyFilter:
    """Cleans the text of one model turn and passes it on as ("text", ...) events."""

    def __init__(
        self, tool_names: Iterable[str], on_event: EventSink, new_paragraph: bool = False
    ) -> None:
        names = "|".join(re.escape(name) for name in tool_names)
        # A tool name or the SDK's "default_api" namespace, with any "print(" or "call:" before.
        self._leak = re.compile(
            r"(?:\b(?:print|call)\b\s*[:(]?\s*)?"
            rf"(?:\w*default_api(?:\s*[.:]\s*\w+)?|\btool_code\b|\b(?:{names})\b)"
        )
        self._on_event = on_event
        self._new_paragraph = new_paragraph  # text from an earlier step is already on screen
        self._shown: list[str] = []
        self._pending = ""  # the part of the current line not released yet
        self._line_started = False  # part of the current line is already released
        self._open_brackets = 0  # inside the arguments of a leaked call that spans lines
        self.removed = False  # True once any tool syntax was taken out

    def feed(self, piece: str) -> None:
        """Take the next piece of the model's text and release what is safe to show."""
        *lines, self._pending = (self._pending + piece).split("\n")
        for line in lines:
            self._end_line(line)
        self._release_words()

    def close(self) -> str:
        """Release the rest and return exactly the text that was shown."""
        self._show(self._clean(self._pending))
        self._pending = ""
        return "".join(self._shown).strip()

    def _end_line(self, line: str) -> None:
        cleaned = self._clean(line)
        # A line that was nothing but tool syntax leaves no empty gap behind.
        if cleaned or not line or self._line_started:
            self._show(cleaned + "\n")
        self._line_started = False

    def _release_words(self) -> None:
        """Show the complete words of an unfinished line, unless it may hold tool syntax."""
        if self._open_brackets or "_" in self._pending or "`" in self._pending:
            return
        end = self._pending.rfind(" ") + 1
        words = self._pending[:end]
        if words and (self._line_started or any(c.isalnum() for c in words)):
            self._line_started = True
            self._pending = self._pending[end:]
            self._show(words)

    def _clean(self, line: str) -> str:
        removed_here = bool(self._open_brackets)
        if removed_here:  # still inside a leaked call from an earlier line
            line = self._skip_arguments(line).lstrip(")")
        if line.lstrip().startswith("```"):  # code fences never belong in a chat reply
            return ""
        while match := self._leak.search(line):
            removed_here = self.removed = True
            rest = line[match.end() :]
            if rest.lstrip().startswith(("(", "{")):
                rest = self._skip_arguments(rest.lstrip())
            line = line[: match.start()] + rest.lstrip(")")
        if removed_here:
            line = line.replace("``", "")
            if not any(c.isalnum() for c in line):
                return ""
        return line

    def _skip_arguments(self, text: str) -> str:
        """Drop text up to the bracket that closes the call; return what follows it."""
        for position, char in enumerate(text):
            if char in "({":
                self._open_brackets += 1
            elif char in ")}":
                self._open_brackets -= 1
                if self._open_brackets <= 0:
                    self._open_brackets = 0
                    return text[position + 1 :]
        return ""

    def _show(self, text: str) -> None:
        if not self._shown:
            text = text.lstrip()
            if text and self._new_paragraph:
                self._on_event("text", "\n\n")
        if text:
            self._shown.append(text)
            self._on_event("text", text)
