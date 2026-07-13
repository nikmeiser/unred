"""Tiny word-level Markov chain for generating filler text that reads as
plausible English but carries no real meaning."""
import random
import re

_WORD_RE = re.compile(r"\S+")


class MarkovGenerator:
    def __init__(self, corpus_text, order=2):
        self.order = order
        words = _WORD_RE.findall(corpus_text)
        if len(words) < order + 1:
            raise ValueError("corpus is too small to build a Markov model")
        self.words = words
        self.chain = {}
        for i in range(len(words) - order):
            key = tuple(words[i:i + order])
            nxt = words[i + order]
            self.chain.setdefault(key, []).append(nxt)
        self.starts = [
            tuple(words[i:i + order])
            for i in range(len(words) - order)
            if words[i][0].isupper()
        ] or list(self.chain.keys())

    def generate(self, target_words):
        if target_words <= 0:
            return ""
        key = random.choice(self.starts)
        out = list(key)
        while len(out) < target_words:
            choices = self.chain.get(key)
            if not choices:
                key = random.choice(self.starts)
                out.extend(key)
                continue
            nxt = random.choice(choices)
            out.append(nxt)
            key = tuple(out[-self.order:])
        out = out[:target_words]
        text = " ".join(out)
        # Cheap cleanup: capitalize sentence starts, ensure trailing period.
        text = re.sub(r"(^\s*\w|[.!?]\s+\w)",
                       lambda m: m.group(0).upper(), text)
        if not text.endswith((".", "!", "?")):
            text += "."
        return text


def load_corpus(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()
