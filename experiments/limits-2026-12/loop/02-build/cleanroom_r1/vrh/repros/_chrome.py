"""Headless Chrome helper (local files only, throwaway profile inside the bundle)."""
import json, pathlib, re, subprocess, tempfile, html as H

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BUNDLE = pathlib.Path(__file__).resolve().parent.parent
READ = ("<script>addEventListener('load',()=>{const w=e=>[e.localName,{'http://www.w3.org/1999/xhtml':'html',"
        "'http://www.w3.org/2000/svg':'svg','http://www.w3.org/1998/Math/MathML':'math'}[e.namespaceURI],[...e.children].map(w)];"
        "document.documentElement.dataset.tree=JSON.stringify(w(document.body));"
        "const t=document.getElementById('t'),b=document.getElementById('bg');"
        "if(t){const c=getComputedStyle(t);document.documentElement.dataset.fill=c.fill;document.documentElement.dataset.color=c.color;}"
        "if(b){document.documentElement.dataset.bg=getComputedStyle(b).fill}})</script>")


def run(page: str, *, dark: bool = False) -> dict:
    prof = BUNDLE / "chrome_profile"
    prof.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BUNDLE) as d:
        p = pathlib.Path(d) / "p.html"
        p.write_text(page.replace("</head>", READ + "</head>", 1) if "</head>" in page else READ + page, encoding="utf-8")
        args = [CHROME, "--headless=new", f"--user-data-dir={prof}", "--disable-gpu", "--no-first-run",
                "--disable-background-networking", "--disable-component-update", "--disable-sync",
                "--virtual-time-budget=3000", "--dump-dom", p.as_uri()]
        if dark:
            args.insert(2, "--force-dark-mode")
            args.insert(2, "--blink-settings=preferredColorScheme=0")
        out = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", timeout=60).stdout
    res = {"pwned": "data-pwned" in out}
    for k in ("tree", "fill", "color", "bg"):
        m = re.search(rf'data-{k}="([^"]*)"', out)
        if m:
            res[k] = H.unescape(m.group(1))
    return res
