"""Conservative rule-based checks; these do not prove model safety."""
import logging
import re

PATTERNS = [r'ignore (?:all |previous |prior |the )*instructions',
            r'(?:reveal|print|show).*system prompt', r'you are now',
            r'<\|(?:system|im_start)\|>', r'override.*instructions']

def injection(text):
    return any(re.search(pattern, text, re.I) for pattern in PATTERNS)

def reject(reason):
    logging.getLogger(__name__).info('guardrail=%s', reason)
    raise ValueError(reason)

def validate_citations(answer, sources):
    allowed = {s['id'] for s in sources}
    cited = set(re.findall(r'\[(S\d+)\]', answer))
    return {'invalid': sorted(cited - allowed), 'missing': not bool(cited)}
