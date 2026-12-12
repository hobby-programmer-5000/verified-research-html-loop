"""Chrome's dark-theme colours for the page of tests/test_audit_fixes.py::test_ac_vrh_b1_dark_override_of_same_selector_wins."""
import pathlib, re, shutil, subprocess, html
D = pathlib.Path(__file__).resolve().parent
style = """<style>:root { --paper:#FFFFFF; --ink:#111111; --card:#FFFFFF; }
@media (prefers-color-scheme: dark) { :root { --paper:#000000; --ink:#EEEEEE; }
  .callout { background: #000000; } }
.callout { color: var(--ink); background: var(--card); }</style>"""
js = ("<script>addEventListener('load',()=>{const c=getComputedStyle(document.querySelector('.callout'));"
      "document.documentElement.dataset.r=c.color+'|'+c.backgroundColor+'|'+matchMedia('(prefers-color-scheme: dark)').matches})</script>")
page = D / "page.html"
page.write_text(f'<!doctype html><html><head><meta charset="utf-8"><title>p</title>{style}{js}</head><body><p class="callout">x</p></body></html>', encoding="utf-8")
prof = D / "profile_throwaway"
for dark in (False, True):
    args = [r"C:\Program Files\Google\Chrome\Application\chrome.exe", "--headless=new", "--disable-gpu", "--no-first-run",
            f"--user-data-dir={prof}", "--virtual-time-budget=2000", "--dump-dom", page.as_uri()]
    if dark:
        args.insert(1, "--force-dark-mode")
    dom = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", timeout=120).stdout
    m = re.search(r'data-r="([^"]*)"', dom)
    print("dark" if dark else "light", html.unescape(m.group(1)) if m else None)
shutil.rmtree(prof, ignore_errors=True)
