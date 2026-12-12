"""A2 (run-2 F7 follow-up): CSS escapes are decoded for url(...) and image-set(), but the @import check runs on the
raw text. A browser decodes escapes in the string and in the at-keyword, so both forms below fetch from the network.
Expected: external_css_resource (exit 1). Also: a protocol-relative @import string."""
from _gate import show
HEAD = '<!doctype html><html><head><meta charset="utf-8"><title>t</title><style>{css}</style></head><body><p>x</p></body></html>'
for name, css in {
    "import_string_escaped_scheme": '@import "\\68ttps://evil.example/x.css";',
    "import_escaped_at_keyword": '@\\69mport "https://evil.example/x.css";',
    "control_import_plain": '@import "https://evil.example/x.css";',
    "control_url_escaped": '@import url(\\68ttps://evil.example/x.css);',
}.items():
    show(name, HEAD.format(css=css))
