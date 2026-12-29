"""Text rules shared by estimation and generation (no model imports)."""
import re
import json
from pathlib import Path

from scripts.generate_long_story import normalize_story_text

MAX_TEXT = 20_000
SUFFIX = "Esto es un ejemplo"
TAG = re.compile(r'\([^()\n]*\)')
CATALOG = json.loads((Path(__file__).resolve().parents[1] / 'emotions.json').read_text(encoding='utf-8'))
STYLES = {f'({tag})': ('tone' if index == 0 else 'emotion')
          for index, group in enumerate(CATALOG[:3]) for tag, _ in group['items']}
SOUNDS = {f'({tag})' for tag, _ in CATALOG[3]['items']}


def words(text: str) -> list[str]:
    # Emotion tags are instructions, not spoken words.
    return re.sub(r"\([^()\n]*\)", "", text).split()


def preview_parts(text: str) -> tuple[str, str]:
    text = normalize_story_text(text)
    if not words(text):
        raise ValueError("Escribe un texto para narrar.")
    tokens = re.finditer(r"\([^()\n]*\)|[^\s(]+|\(", text)
    end, count = 0, 0
    for match in tokens:
        if count >= 30:
            break
        token = match.group()
        end = match.end()
        if not (token.startswith("(") and token.endswith(")")):
            count += 1
    return text[:end], SUFFIX


def chunks_for(text: str) -> list[str]:
    def divide(sentence: str, limit: int = 160) -> list[str]:
        if len(sentence) <= limit:
            return [sentence]
        tags = list(TAG.finditer(sentence))
        boundaries = [m for m in re.finditer(r'\s+', sentence)
                      if not any(t.start() <= m.start() < t.end() for t in tags)
                      and words(sentence[:m.start()]) and words(sentence[m.end():])]
        if not boundaries:
            # Never mutilate a single word just to satisfy a character target.
            return [sentence]
        # Prefer punctuation away from the ends. Balancing prevents tiny tails
        # and keeps lists together instead of generating every item separately.
        punctuation = [m for m in boundaries
                       if sentence[m.start() - 1] in ',;:'
                       and min(m.start(), len(sentence) - m.end()) >= 40]
        split = min(punctuation or boundaries,
                    key=lambda m: abs(m.start() - len(sentence) / 2))
        return divide(sentence[:split.start()], limit) + divide(sentence[split.end():], limit)

    normalized = normalize_story_text(text)
    chunks = []
    pending = ''
    for line in re.finditer(r'([^\n]+)(\n(?:[ \t]*\n)*|$)', normalized):
        content, newline = line.groups()
        content = ' '.join(content.split())
        if not words(content) and not any(tag.group() in SOUNDS for tag in TAG.finditer(content)):
            pending = (pending + ' ' + content).strip()
            continue
        content = (pending + ' ' + content).strip()
        pending = ''
        active = {}
        # Reserve space for every style category potentially carried forward.
        reserve = sum(max((len(t.group()) + 1 for t in TAG.finditer(content)
                           if STYLES.get(t.group()) == category), default=0)
                      for category in set(STYLES.values()))
        protected = list(TAG.finditer(content))
        breaks = [m for m in re.finditer(r'(?<=[.!?…])\s+', content)
                  if not any(t.start() <= m.start() < t.end() for t in protected)]
        start = 0
        sentences = []
        for boundary in breaks:
            sentences.append(content[start:boundary.start()])
            start = boundary.end()
        sentences.append(content[start:])
        for sentence in sentences:
            for part in divide(sentence, max(40, 160 - reserve)):
                leading = re.match(r'^(?:\([^()\n]*\)\s*)*', part).group()
                overrides = {STYLES[t.group()] for t in TAG.finditer(leading) if t.group() in STYLES}
                prefix = ' '.join(tag for category, tag in active.items() if category not in overrides)
                chunks.append((prefix + ' ' + part).strip())
                for tag in TAG.finditer(part):
                    if tag.group() in STYLES:
                        active[STYLES[tag.group()]] = tag.group()
        if newline:
            chunks[-1] += '\n' * min(2, newline.count('\n'))
    return chunks


def pause_after_ms(text: str) -> int:
    if text.endswith('\n\n'):
        return 350
    if text.endswith('\n'):
        return 220
    ending = text.rstrip().rstrip('\"\'»”’)]}').rstrip()
    if ending.endswith(('.', '!', '?', '…')):
        return 220
    if ending.endswith((':', ';')):
        return 120
    if ending.endswith(','):
        return 80
    return 60


def estimate(text: str, seconds_per_word: float | None = None) -> dict:
    count = len(words(text))
    pauses = sum(pause_after_ms(c) for c in chunks_for(text)[:-1]) / 1000 if count else 0
    seconds = count * (seconds_per_word or 0.4) + pauses
    return {
        "words": count,
        "characters": len(text),
        "seconds": round(seconds, 1),
        "lower_seconds": round(seconds * 0.75, 1),
        "upper_seconds": round(seconds * 1.3, 1),
        "calibrated": seconds_per_word is not None,
    }
