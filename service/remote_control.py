# -*- coding: utf-8 -*-
import configparser
import hashlib
import logging
import os
import platform
import shutil
import sys
import time
from pathlib import Path

try:
    import requests
except ImportError:
    requests = None

try:
    import fdb
except ImportError:
    fdb = None


DEFAULT_COMMAND_URL = "http://service.st-n.ru:9000/api/export-script/command"
DEFAULT_ACK_URL = "http://service.st-n.ru:9000/api/export-script/command/ack"
DEFAULT_HEARTBEAT_URL = "http://service.st-n.ru:9000/api/export-script/heartbeat"
DEFAULT_CONFIG_URL = "http://service.st-n.ru:9000/api/export-script/config"
DEFAULT_CONFIG_PULL_URL = "http://service.st-n.ru:9000/api/export-script/config/pull"
DEFAULT_CONFIG_ACK_URL = "http://service.st-n.ru:9000/api/export-script/config/ack"
DEFAULT_POLL_INTERVAL_SECONDS = 60
RUN_COMMANDS = {
    "run_export",
    "force_run",
    "force_start",
    "start_export",
    "run_sql_script",
    "execute_sql_script",
    "fetch_export_files",
    "fetch_files",
    "fetch_export_logs",
}
SERVICE_CONFIG_FILES = {
    "service/export_schedule.txt": ("service", "service"),
}


class RemoteControlDisabled(Exception):
    pass


def read_config(app_dir):
    config = configparser.ConfigParser()
    path = Path(app_dir) / "config.ini"
    for encoding in ("utf-8", "cp1251"):
        try:
            config.read(path, encoding=encoding)
            return config
        except UnicodeDecodeError:
            continue
    config.read(path)
    return config


def load_env_file(app_dir, filename):
    path = Path(app_dir) / filename
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("'\""))


def load_point_id_from_project_config(app_dir):
    app_dir = Path(app_dir)
    sys.path.insert(0, str(app_dir))
    try:
        from config import DEFAULT_POINT_ID
    except Exception:
        return ""
    return str(DEFAULT_POINT_ID or "").strip()


def load_api_key_from_project_config(app_dir):
    app_dir = Path(app_dir)
    sys.path.insert(0, str(app_dir))
    try:
        from config import API_KEY
    except Exception:
        return ""
    return str(API_KEY or "").strip()


def load_version(app_dir):
    path = Path(app_dir) / "VERSION"
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8", errors="replace").strip()


def read_text_with_encoding(path):
    raw = Path(path).read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig"), "utf-8-sig"
    for encoding in ("cp1251", "utf-8"):
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace"), "utf-8-replace"


def collect_config_files(app_dir):
    app_dir = Path(app_dir)
    config_paths = []
    root_config = app_dir / "config.ini"
    if root_config.exists():
        config_paths.append(("global", "", root_config))

    for relative_path, (kind, module_name) in SERVICE_CONFIG_FILES.items():
        service_config = app_dir / relative_path
        if service_config.exists():
            config_paths.append((kind, module_name, service_config))

    modules_dir = app_dir / "modules"
    if modules_dir.exists():
        for module_config in sorted(modules_dir.glob("*/config.ini")):
            config_paths.append(("module", module_config.parent.name, module_config))

    configs = []
    for kind, module_name, path in config_paths:
        try:
            raw = path.read_bytes()
            content, encoding = read_text_with_encoding(path)
        except OSError:
            continue

        relative_path = path.relative_to(app_dir).as_posix()
        configs.append(
            {
                "kind": kind,
                "module": module_name,
                "path": relative_path,
                "filename": path.name,
                "encoding": encoding,
                "size": len(raw),
                "sha256": hashlib.sha256(raw).hexdigest(),
                "content": content,
            }
        )
    return configs


def collect_profiles(app_dir, config=None):
    config = config or read_config(app_dir)
    alone = option(config, "BASE_CONF", "ALONE", "1").strip().lower()
    if alone not in {"0", "false", "no", "off"}:
        return []
    if fdb is None:
        return []

    host = option(config, "BASE_CONF", "HOST", "") or None
    database = option(config, "BASE_CONF", "PATH", "")
    if not database:
        return []

    profiles = []
    conn = None
    cur = None
    try:
        conn = fdb.connect(host=host, database=database, user="sysdba", password="masterkey")
        cur = conn.cursor()
        cur.execute("select id, caption from g$profiles order by caption")
        for profile_id, caption in cur.fetchall():
            profiles.append(
                {
                    "id": str(profile_id).strip(),
                    "caption": str(caption or "").strip(),
                }
            )
    except Exception:
        return []
    finally:
        try:
            if cur is not None:
                cur.close()
        except Exception:
            pass
        try:
            if conn is not None:
                conn.close()
        except Exception:
            pass
    return profiles


def is_managed_config_path(relative_path):
    relative = Path(str(relative_path).replace("\\", "/"))
    rel_key = relative.as_posix().lower()
    parts = relative.parts
    if rel_key == "config.ini":
        return True
    if rel_key in SERVICE_CONFIG_FILES:
        return True
    return len(parts) == 3 and parts[0].lower() == "modules" and parts[2].lower() == "config.ini"


def safe_config_path(app_dir, relative_path):
    app_dir = Path(app_dir).resolve()
    relative = Path(str(relative_path).replace("\\", "/"))
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"unsafe config path: {relative_path}")
    target = (app_dir / relative).resolve()
    if app_dir not in target.parents and target != app_dir:
        raise ValueError(f"config path leaves app dir: {relative_path}")
    if not is_managed_config_path(relative):
        raise ValueError(f"only managed config files can be updated: {relative_path}")
    return target


def write_text_preserving_config_encoding(path, content, preferred_encoding=""):
    path = Path(path)
    encoding = preferred_encoding if preferred_encoding in {"utf-8-sig", "utf-8", "cp1251"} else ""
    if not encoding and path.exists():
        _, detected = read_text_with_encoding(path)
        if detected in {"utf-8-sig", "utf-8", "cp1251"}:
            encoding = detected
    if not encoding:
        encoding = "cp1251"
    path.write_text(content, encoding=encoding)
    return encoding


def backup_config_file(app_dir, path):
    app_dir = Path(app_dir).resolve()
    path = Path(path).resolve()
    relative = path.relative_to(app_dir)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    backup_path = app_dir / "backup" / "configs" / stamp / relative
    backup_path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        shutil.copy2(str(path), str(backup_path))
    return backup_path


def option(config, section, name, default=""):
    try:
        return config.get(section, name).strip()
    except configparser.Error:
        return default


def option_bool(config, section, name, default=False):
    raw = option(config, section, name, "")
    if raw == "":
        return default
    return raw.lower() in {"1", "true", "yes", "y", "on"}


def option_int(config, section, name, default):
    raw = option(config, section, name, "")
    if raw == "":
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return max(1, value)


def read_client_id(config, app_dir=None):
    configured = (
        option(config, "REMOTE_CONTROL", "point_id", "")
        or option(config, "REMOTE_CONTROL", "client_id", "")
    )
    if configured:
        return configured

    if app_dir:
        project_point_id = load_point_id_from_project_config(app_dir)
        if project_point_id:
            return project_point_id

    if app_dir:
        load_env_file(app_dir, ".env")
        load_env_file(app_dir, "_\u0432\u0430\u0436\u043d\u043e.env")
        load_env_file(app_dir, "_важно.env")
    env_point_id = os.getenv("POINT_ID") or os.getenv("DEFAULT_POINT_ID")
    if env_point_id:
        return str(env_point_id).strip()

    if app_dir:
        project_point_id = load_point_id_from_project_config(app_dir)
        if project_point_id:
            return project_point_id

    base_client = option(config, "BASE_CONF", "client", "")
    if base_client:
        return base_client
    return os.environ.get("COMPUTERNAME") or os.environ.get("HOSTNAME") or "unknown"


def command_matches_client(command, client_id):
    payload = command.get("payload") or {}
    targets = []
    for key in ("point_id", "pointid", "client_id", "client", "target_id", "target"):
        value = payload.get(key)
        if value is not None and value != "":
            targets.append(str(value))

    raw_targets = payload.get("targets") or payload.get("point_ids") or payload.get("clients")
    if isinstance(raw_targets, (list, tuple, set)):
        targets.extend(str(item) for item in raw_targets)
    elif raw_targets:
        targets.extend(item.strip() for item in str(raw_targets).split(",") if item.strip())

    if not targets:
        return True
    client_id = str(client_id)
    return "*" in targets or client_id in targets


def build_headers(config, app_dir=None):
    api_key = option(config, "REMOTE_CONTROL", "api_key", "")
    if not api_key:
        api_key = option(config, "UPDATER", "api_key", "")
    if not api_key and app_dir:
        api_key = load_api_key_from_project_config(app_dir)
    if not api_key and app_dir:
        load_env_file(app_dir, ".env")
        load_env_file(app_dir, "_\u0432\u0430\u0436\u043d\u043e.env")
        load_env_file(app_dir, "_важно.env")
        api_key = os.getenv("API_KEY_MAIN") or os.getenv("API_KEY") or load_api_key_from_project_config(app_dir)
    return {"X-API-Key": api_key} if api_key else {}


def normalize_command(payload):
    if not payload:
        return None
    if isinstance(payload, list):
        payload = payload[0] if payload else None
    if not isinstance(payload, dict):
        return None

    command = (
        payload.get("command")
        or payload.get("action")
        or payload.get("type")
        or ("run_export" if payload.get("run") is True else "")
    )
    command = str(command or "").strip().lower()
    if command not in RUN_COMMANDS:
        return None

    command_id = payload.get("id") or payload.get("command_id") or payload.get("uuid")
    if command_id is None:
        command_id = payload.get("created_at") or payload.get("timestamp") or command

    return {
        "id": str(command_id),
        "command": command,
        "payload": payload,
    }


def poll_command(app_dir, last_command_id=None):
    if requests is None:
        raise RemoteControlDisabled("requests is not installed")

    config = read_config(app_dir)
    if not option_bool(config, "REMOTE_CONTROL", "enabled", default=False):
        raise RemoteControlDisabled("remote control is disabled")

    command_url = option(config, "REMOTE_CONTROL", "command_url", DEFAULT_COMMAND_URL) or DEFAULT_COMMAND_URL
    timeout = option_int(config, "REMOTE_CONTROL", "timeout_seconds", 15)
    client_id = read_client_id(config, app_dir)
    send_heartbeat(app_dir, status="polling", config=config, client_id=client_id)
    params = {
        "client": client_id,
        "service": "StandartExportScript",
        "last_command_id": last_command_id or "",
    }

    response = requests.get(command_url, params=params, headers=build_headers(config, app_dir), timeout=timeout)
    if response.status_code == 204:
        return None
    response.raise_for_status()
    command = normalize_command(response.json())
    if command and command["id"] == str(last_command_id or ""):
        return None
    if command and not command_matches_client(command, client_id):
        return None
    return command


def ack_command(app_dir, command_id, status, message=""):
    if requests is None or not command_id:
        return False

    config = read_config(app_dir)
    if not option_bool(config, "REMOTE_CONTROL", "enabled", default=False):
        return False

    ack_url = option(config, "REMOTE_CONTROL", "ack_url", DEFAULT_ACK_URL)
    if not ack_url:
        return False

    timeout = option_int(config, "REMOTE_CONTROL", "timeout_seconds", 15)
    payload = {
        "id": command_id,
        "status": status,
        "message": message,
        "client": read_client_id(config, app_dir),
        "service": "StandartExportScript",
    }
    response = requests.post(ack_url, json=payload, headers=build_headers(config, app_dir), timeout=timeout)
    send_heartbeat(app_dir, status=f"ack_{status}", config=config, client_id=payload["client"])
    return 200 <= response.status_code < 300


def send_heartbeat(app_dir, status="running", config=None, client_id=None):
    if requests is None:
        return False

    config = config or read_config(app_dir)
    if not option_bool(config, "REMOTE_CONTROL", "enabled", default=False):
        return False

    heartbeat_url = option(config, "REMOTE_CONTROL", "heartbeat_url", DEFAULT_HEARTBEAT_URL)
    if not heartbeat_url:
        return False

    client_id = client_id or read_client_id(config, app_dir)
    timeout = option_int(config, "REMOTE_CONTROL", "timeout_seconds", 15)
    payload = {
        "client": client_id,
        "point_id": client_id,
        "service": "StandartExportScript",
        "status": status,
        "version": load_version(app_dir),
        "hostname": os.environ.get("COMPUTERNAME") or os.environ.get("HOSTNAME") or platform.node(),
        "platform": platform.platform(),
        "pid": os.getpid(),
        "timestamp": int(time.time()),
    }
    try:
        response = requests.post(
            heartbeat_url,
            json=payload,
            headers=build_headers(config, app_dir),
            timeout=timeout,
        )
        return 200 <= response.status_code < 300
    except requests.RequestException:
        return False


def send_config_snapshot(app_dir, config=None, client_id=None):
    if requests is None:
        return False

    config = config or read_config(app_dir)
    if not option_bool(config, "REMOTE_CONTROL", "enabled", default=False):
        return False

    config_url = option(config, "REMOTE_CONTROL", "config_url", DEFAULT_CONFIG_URL)
    if not config_url:
        return False

    client_id = client_id or read_client_id(config, app_dir)
    timeout = option_int(config, "REMOTE_CONTROL", "timeout_seconds", 15)
    payload = {
        "client": client_id,
        "point_id": client_id,
        "service": "StandartExportScript",
        "version": load_version(app_dir),
        "hostname": os.environ.get("COMPUTERNAME") or os.environ.get("HOSTNAME") or platform.node(),
        "timestamp": int(time.time()),
        "configs": collect_config_files(app_dir),
        "profiles": collect_profiles(app_dir, config=config),
    }

    try:
        response = requests.post(
            config_url,
            json=payload,
            headers=build_headers(config, app_dir),
            timeout=timeout,
        )
        return 200 <= response.status_code < 300
    except requests.RequestException:
        return False


def ack_config_update(app_dir, config, client_id, item, status, message=""):
    if requests is None:
        return False

    ack_url = (
        option(config, "REMOTE_CONTROL", "config_ack_url", "")
        or DEFAULT_CONFIG_ACK_URL
    )
    timeout = option_int(config, "REMOTE_CONTROL", "timeout_seconds", 15)
    payload = {
        "client": client_id,
        "point_id": client_id,
        "path": item.get("path") or "",
        "sha256": item.get("sha256") or "",
        "status": status,
        "message": message,
        "service": "StandartExportScript",
        "version": load_version(app_dir),
    }
    try:
        response = requests.post(
            ack_url,
            json=payload,
            headers=build_headers(config, app_dir),
            timeout=timeout,
        )
        return 200 <= response.status_code < 300
    except requests.RequestException:
        return False


def pull_config_updates(app_dir, config=None, client_id=None):
    if requests is None:
        return []

    config = config or read_config(app_dir)
    if not option_bool(config, "REMOTE_CONTROL", "enabled", default=False):
        return []

    pull_url = (
        option(config, "REMOTE_CONTROL", "config_pull_url", "")
        or DEFAULT_CONFIG_PULL_URL
    )
    if not pull_url:
        return []

    client_id = client_id or read_client_id(config, app_dir)
    timeout = option_int(config, "REMOTE_CONTROL", "timeout_seconds", 15)
    payload = {
        "client": client_id,
        "point_id": client_id,
        "service": "StandartExportScript",
        "version": load_version(app_dir),
        "known_configs": [
            {"path": item["path"], "sha256": item["sha256"]}
            for item in collect_config_files(app_dir)
        ],
    }
    response = requests.post(
        pull_url,
        json=payload,
        headers=build_headers(config, app_dir),
        timeout=timeout,
    )
    response.raise_for_status()
    data = response.json()
    configs = data.get("configs") or []
    return configs if isinstance(configs, list) else []


def apply_config_updates(app_dir, logger=None):
    logger = logger or logging.getLogger("remote_control")
    config = read_config(app_dir)
    if not option_bool(config, "REMOTE_CONTROL", "enabled", default=False):
        return []

    client_id = read_client_id(config, app_dir)
    try:
        updates = pull_config_updates(app_dir, config=config, client_id=client_id)
    except Exception as exc:
        logger.warning("Could not pull config updates: %s", exc)
        return []

    applied = []
    for item in updates:
        config_path = item.get("path") or ""
        content = item.get("content")
        if content is None:
            ack_config_update(app_dir, config, client_id, item, "error", "missing content")
            continue

        try:
            target = safe_config_path(app_dir, config_path)
            target.parent.mkdir(parents=True, exist_ok=True)
            backup_path = backup_config_file(app_dir, target)
            encoding = write_text_preserving_config_encoding(target, str(content), item.get("encoding") or "")
            actual_sha = hashlib.sha256(str(content).encode("utf-8")).hexdigest()
            expected_sha = str(item.get("sha256") or "").lower()
            if expected_sha and actual_sha.lower() != expected_sha:
                raise RuntimeError(f"sha256 mismatch after write: expected {expected_sha}, got {actual_sha}")
            ack_config_update(
                app_dir,
                config,
                client_id,
                item,
                "applied",
                f"written with {encoding}, backup={backup_path}",
            )
            applied.append({"path": config_path, "backup": str(backup_path), "encoding": encoding})
            logger.info("Config update applied: %s", config_path)
        except Exception as exc:
            ack_config_update(app_dir, config, client_id, item, "error", str(exc))
            logger.exception("Config update failed for %s: %s", config_path, exc)

    if applied:
        try:
            send_config_snapshot(app_dir, config=read_config(app_dir), client_id=client_id)
        except Exception as exc:
            logger.warning("Could not send config snapshot after applying updates: %s", exc)
    return applied


def poll_interval_seconds(app_dir):
    config = read_config(app_dir)
    if not option_bool(config, "REMOTE_CONTROL", "enabled", default=False):
        return None
    return option_int(
        config,
        "REMOTE_CONTROL",
        "poll_interval_seconds",
        DEFAULT_POLL_INTERVAL_SECONDS,
    )
