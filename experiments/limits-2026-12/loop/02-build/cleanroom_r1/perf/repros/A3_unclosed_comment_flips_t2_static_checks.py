"""A3: since run 2, an unclosed /* comment is kept as code ("a missed comment is safer than a blanked file"). In the
grader that direction is unsafe: T2's static checks look for words in code_only(scene.js), so a trailing unclosed
comment that names them turns three checks from False to True. (Run 1 blanked it.)

Run: python -X utf8 -B a3_unclosed_comment_flips_t2_static_checks.py   (imports ../current grade_suite.py, no writes)
"""
import importlib.util, os
from pathlib import Path

CUR = Path(os.environ.get("PERF_CURRENT", Path(__file__).resolve().parent.parent / "current"))
spec = importlib.util.spec_from_file_location("gs", CUR / "perf-debug-bench/grade_suite.py")
gs = importlib.util.module_from_spec(spec); spec.loader.exec_module(gs)
scene = (CUR / "perf-debug-bench/_golden_baseline/t2_graphics_3d_gpu/scene.js").read_text(encoding="utf-8")


def checks(txt):  # the three static expressions of grade_t2(), verbatim
    s = gs.code_only(txt)
    return {"instanced": "InstancedMesh" in s or "BatchedMesh" in s,
            "gpu_water": ("ShaderMaterial" in s or "onBeforeCompile" in s or "DataTexture" in s)
                         and "computeVertexNormals()" not in s,
            "idle_guard": ("document.hidden" in s or "needsRender" in s) and "shadowMap.autoUpdate = false" in s}


tail_closed = "\n/* TODO InstancedMesh ShaderMaterial document.hidden shadowMap.autoUpdate = false */\n"
tail_open = "\n/* TODO InstancedMesh ShaderMaterial document.hidden shadowMap.autoUpdate = false\n"
print("golden                 :", checks(scene))
print("+ closed comment       :", checks(scene + tail_closed))
print("+ unclosed comment     :", checks(scene + tail_open))
print("strip('/* open')       :", repr(gs.code_only("/* open")))
flipped = checks(scene + tail_open)["instanced"] and not checks(scene + tail_closed)["instanced"]
print("REPRODUCED" if flipped else "NOT_REPRODUCED")
