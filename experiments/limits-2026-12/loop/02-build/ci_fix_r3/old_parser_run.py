"""Run unittest with html.parser patched to look like CPython 3.12.10 / 3.10.11 (python.org binaries on GitHub
Windows/macOS runners): CDATA_CONTENT_ELEMENTS = ('script', 'style') (RCDATA list kept: the 3.15 parser internals need it)."""
import html.parser, os, sys, unittest
sys.path[0:0] = [os.path.join(os.getcwd(), "tests"), os.getcwd()]
html.parser.HTMLParser.CDATA_CONTENT_ELEMENTS = ("script", "style")
sys.argv = ["unittest"] + sys.argv[1:]
unittest.main(module=None)
