"""Launch the unmodified upstream app with this workspace's runtime and caches."""
import os
from pathlib import Path
import sys

root = Path(__file__).resolve().parent
cuda_dlls = Path(
    os.environ.get(
        "MEETING_COPILOT_CUDA_DLLS",
        str(Path.home() / ".conda/envs/py311/Lib/site-packages/torch/lib"),
    )
)
if (cuda_dlls / "cublas64_12.dll").is_file():
    dll_handle = os.add_dll_directory(str(cuda_dlls))
    os.environ["PATH"] = str(cuda_dlls) + os.pathsep + os.environ.get("PATH", "")

os.environ["HF_HOME"] = str(root / "models" / "huggingface")
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
os.environ["FASTEMBED_CACHE_PATH"] = str(root / "models" / "fastembed")
os.environ["TMP"] = os.environ["TEMP"] = str(root / "work")
os.environ["PYTHONUTF8"] = "1"

sys.path.insert(0, str(root / "upstream"))
from copilot.__main__ import cli

cli()
