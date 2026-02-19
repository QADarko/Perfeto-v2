# Minimal JSONPath: $.a.b[0].c for existence and value.
from __future__ import annotations

import re
from typing import Any, Tuple

JSONPATH_TOKEN = re.compile(r"""
    (?:
      \.([A-Za-z0-9_-]+)
    )
    |
    (?:
      \[([0-9]+)\]
    )
""", re.VERBOSE)


def jsonpath_get(obj: Any, path: str) -> Tuple[bool, Any]:
    if not isinstance(path, str) or not path.startswith("$."):
        return False, None
    cur = obj
    for m in JSONPATH_TOKEN.finditer(path[1:]):
        key = m.group(1)
        idx = m.group(2)
        if key is not None:
            if isinstance(cur, dict) and key in cur:
                cur = cur[key]
            else:
                return False, None
        elif idx is not None:
            if isinstance(cur, list):
                i = int(idx)
                if 0 <= i < len(cur):
                    cur = cur[i]
                else:
                    return False, None
            else:
                return False, None
    return True, cur
