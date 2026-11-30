"""Single-pass, longest-match glossary; replacements never cascade."""
import hashlib
from pathlib import Path
import re


class Glossary:
    def __init__(self, path=None, content=None):
        self.content = content if content is not None else Path(path).read_text(encoding='utf-8-sig')
        self.fingerprint = hashlib.sha256(self.content.encode()).hexdigest()
        self.rules = {'pre': {}, 'post': {}}
        for i, line in enumerate(self.content.splitlines(), 1):
            if not line.strip() or line.lstrip().startswith('#'):
                continue
            parts = line.split('|', 2)
            if len(parts) != 3 or parts[0].strip() not in self.rules or not parts[1].strip():
                raise ValueError(f'Hibás szótársor: {i}; elvárt: pre|eredeti|csere')
            stage, source, target = (s.strip() for s in parts)
            self.rules[stage][source.casefold()] = target
        self.patterns = {}
        for stage, rules in self.rules.items():
            self.patterns[stage] = re.compile(r'(?<!\w)(?:' + '|'.join(re.escape(s) for s in sorted(rules, key=len, reverse=True)) + r')(?!\w)', re.I) if rules else None

    def apply(self, text, stage):
        pattern = self.patterns[stage]
        return pattern.sub(lambda m: self.rules[stage][m.group().casefold()], text) if pattern else text
