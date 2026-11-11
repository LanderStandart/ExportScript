# -*- coding: utf-8 -*-
import datetime
import logging
import os
import re
import sys
from pathlib import Path


DEFAULT_LOG_FORMAT = (
    "%(asctime)s - [%(levelname)s] %(name)s - "
    "(%(filename)s).%(funcName)s(%(lineno)d) - %(message)s"
)
DEFAULT_DATE_FORMAT = "%m-%d %H:%M"
_RUN_ID = None


def _safe_name(value):
    return re.sub(r'[\\/*?:"<>|]', "_", str(value or "").strip())


def current_run_id():
    global _RUN_ID
    env_run_id = os.environ.get("EXPORT_RUN_ID")
    if env_run_id:
        _RUN_ID = _safe_name(env_run_id)
        return _RUN_ID

    if _RUN_ID is None:
        _RUN_ID = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        os.environ["EXPORT_RUN_ID"] = _RUN_ID
    return _RUN_ID


def log_dir(path="./log"):
    directory = Path(path)
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def run_log_path(path="./log"):
    return log_dir(path) / f"{current_run_id()}_export.log"


def errors_log_path(path="./log"):
    return log_dir(path) / "errors.log"


def make_file_handler(path, level=logging.INFO, mode="a"):
    handler = logging.FileHandler(path, mode=mode, encoding="utf-8", delay=True)
    handler.setLevel(level)
    handler.setFormatter(logging.Formatter(DEFAULT_LOG_FORMAT, datefmt=DEFAULT_DATE_FORMAT))
    return handler


def make_stream_handler(level=logging.INFO):
    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(level)
    handler.setFormatter(logging.Formatter(DEFAULT_LOG_FORMAT, datefmt=DEFAULT_DATE_FORMAT))
    return handler


def normalize_logger_name(name, component=""):
    name = str(name or "export")
    component = _safe_name(component)
    if component and component not in name:
        return f"{name}.{component}"
    return name


def configure_logger(name, component="", include_stream=True, directory="./log"):
    logger = logging.getLogger(normalize_logger_name(name, component))
    logger.setLevel(logging.INFO)
    logger.propagate = False

    for handler in list(logger.handlers):
        handler.close()
        logger.removeHandler(handler)

    logger.addHandler(make_file_handler(run_log_path(directory), logging.INFO))
    logger.addHandler(make_file_handler(errors_log_path(directory), logging.WARNING))
    if include_stream:
        logger.addHandler(make_stream_handler(logging.INFO))
    return logger


def clean_old_logs(directory="./log", max_age_days=7):
    if max_age_days is None or max_age_days < 0:
        return

    cutoff = datetime.datetime.now() - datetime.timedelta(days=max_age_days)
    for log_file in log_dir(directory).glob("*.log"):
        try:
            modified = datetime.datetime.fromtimestamp(log_file.stat().st_mtime)
            if modified < cutoff:
                log_file.unlink()
        except OSError:
            continue
