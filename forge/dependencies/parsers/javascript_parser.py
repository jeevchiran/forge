"""JavaScript/TypeScript import extraction using regex."""

from __future__ import annotations

import re

# import X from 'module'
# import { X } from 'module'
# import * as X from 'module'
# import 'module'
_IMPORT_FROM = re.compile(r"""import\s+(?:[\w{}\s,*]+\s+from\s+)?['"]([^'"]+)['"]""")

# require('module')
_REQUIRE = re.compile(r"""require\s*\(\s*['"]([^'"]+)['"]\s*\)""")

# dynamic import('module')
_DYNAMIC_IMPORT = re.compile(r"""import\s*\(\s*['"]([^'"]+)['"]\s*\)""")


def extract_js_imports(source_code: str) -> list[str]:
    """Extract import specifiers from JavaScript/TypeScript source.

    Returns a list of import specifiers (e.g., ['./utils', 'react', '../config']).
    """
    imports: list[str] = []
    for pattern in (_IMPORT_FROM, _REQUIRE, _DYNAMIC_IMPORT):
        for match in pattern.finditer(source_code):
            specifier = match.group(1)
            if specifier not in imports:
                imports.append(specifier)
    return imports
