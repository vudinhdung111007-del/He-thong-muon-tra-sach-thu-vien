"""Log có cấu trúc: mỗi sự kiện một dòng JSON, lọc và đếm được (ch. 12, slide 43)."""

import json
import logging
from datetime import datetime

logger = logging.getLogger("thu_vien")


def log_event(level: str, event: str, **details) -> None:
    line = {"ts": datetime.now().astimezone().isoformat(timespec="seconds"), "level": level, "event": event}
    logger.log(getattr(logging, level), json.dumps(line | details, ensure_ascii=False))
