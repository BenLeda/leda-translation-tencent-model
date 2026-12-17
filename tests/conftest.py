import os
import tempfile
from pathlib import Path


# Keep unit tests independent of a developer's local provider credentials.
os.environ.setdefault("SKIP_DOTENV", "1")
# 测试里不往仓库写真实反馈库，指到系统临时目录。
os.environ.setdefault(
    "FEEDBACK_DB_PATH", str(Path(tempfile.gettempdir()) / "wig-feedback-test.db")
)
os.environ.setdefault(
    "WHATSAPP_CONTEXT_DB_PATH",
    str(Path(tempfile.gettempdir()) / "wig-whatsapp-context-test.db"),
)
