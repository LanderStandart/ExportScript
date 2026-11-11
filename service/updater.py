# -*- coding: utf-8 -*-
import argparse
import configparser
import hashlib
import json
import logging
import os
import shutil
import tempfile
import time
import zipfile
from pathlib import Path
from urllib.parse import urljoin, urlparse, urlunparse

try:
    import requests
except ImportError:
    requests = None


DEFAULT_BASE_URL = "http://service.st-n.ru:9000/"
DEFAULT_MANIFEST_URL = urljoin(DEFAULT_BASE_URL, "updates/export_csv_tomail/manifest.json")
PUBLIC_UPDATE_BASE_URL = "http://service.st-n.ru:9000/"
DEFAULT_TIMEOUT = 30
DEFAULT_CHECK_INTERVAL_SECONDS = 6 * 60 * 60
SERVICE_UPDATE_FILES = {
    "engine/sql_files.py",
    "modules/asna/sql/aptekaru_purchase_marker",
    "modules/asna/sql/aptekaru_receipt_marker",
    "modules/asna/sql/asna_aptekaru_doc_types_sql",
    "modules/asna/sql/asna_doc_treb_pair_condition",
    "modules/asna/sql/asna_doc_treb_pair_join",
    "modules/asna/sql/asna_doc_treb_pair_join_2",
    "modules/asna/sql/asna_has_doc_treb_lookup_index",
    "modules/asna/sql/asna_historical_warebase_sql",
    "modules/asna/sql/asna_historical_warebase_sql_g",
    "modules/hyperion2/sql/hyperion2_get_rep_ids",

    "modules/proapteka/proapteka.py",
    "modules/hyperion2/hyperion2.py",
    "VERSION",
    "main.py",
    "engines.py",
    "analytics/files.py",
    "analytics/sender.py",
    "engine/ftp.py",
    "engine/logging_config.py",
    "engine/processor.py",
    "engine/system.py",
    "engine/oldmy_log.py",
    "modules/asna/asna.py",
    "modules/asna/scripts/ASNA_DOCS_TREB_PROFILE_IDX.sql",
    "modules/asna/sql/move",
    "modules/asna/sql/move_g",
    "modules/asna/sql/move_history",
    "modules/asna/sql/move_history_g",
    "modules/asna/sql/move_history_parts",
    "modules/asna/sql/move_history_parts_g",
    "modules/asna/sql/move_history_docs",
    "modules/asna/sql/move_history_docs_g",
    "modules/asna/sql/move_history_fiscal",
    "modules/asna/sql/move_history_fiscal_g",
    "modules/asna/scripts/PR_GET_WAREBASE_DATE",
    "modules/asna/scripts/PR_GET_WAREBASE_DATE_G",
    "modules/asna/sql/warebase",
    "modules/asna/sql/warebase_g",
    "modules/spot_stada/sql_g/ttoptions",
    "windows_service.py",
    "install_windows_service.bat",
    "tools/generate_spot_validation_reports.py",
    "restart_windows_service.bat",
    "update_windows_service.bat",
    "uninstall_windows_service.bat",
    "run.bat",
    "install_local_python.bat",
}
SERVICE_UPDATE_DIRS = {
    "service",
}


class UpdateSkipped(Exception):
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
        return int(raw)
    except ValueError:
        return default


def load_point_id_from_project_config(app_dir):
    try:
        import sys
        sys.path.insert(0, str(Path(app_dir)))
        from config import DEFAULT_POINT_ID
    except Exception:
        return ""
    return str(DEFAULT_POINT_ID or "").strip()


def read_client_id(config, app_dir):
    configured = (
        option(config, "REMOTE_CONTROL", "point_id", "")
        or option(config, "REMOTE_CONTROL", "client_id", "")
    )
    if configured:
        return configured

    env_point_id = os.getenv("POINT_ID") or os.getenv("DEFAULT_POINT_ID")
    if env_point_id:
        return str(env_point_id).strip()

    project_point_id = load_point_id_from_project_config(app_dir)
    if project_point_id:
        return project_point_id

    return option(config, "BASE_CONF", "client", "")


def local_version(app_dir):
    path = Path(app_dir) / "VERSION"
    if not path.exists():
        return "0"
    return path.read_text(encoding="utf-8", errors="replace").strip() or "0"


def version_key(value):
    result = []
    for part in str(value).replace("-", ".").split("."):
        if part.isdigit():
            result.append((0, int(part)))
        else:
            result.append((1, part))
    return result


def is_newer(remote, current):
    return version_key(remote) > version_key(current)


def file_sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def ensure_url(base_url, value):
    if not value:
        raise UpdateSkipped("manifest does not contain download url")
    if value.startswith(("http://", "https://")):
        return value
    return urljoin(base_url, value.lstrip("/"))


def is_private_update_host(hostname):
    if not hostname:
        return False
    host = hostname.lower()
    if host in {"localhost", "service"} or host.startswith("127."):
        return True
    if host.startswith("192.168.") or host.startswith("10."):
        return True
    if host.startswith("172."):
        parts = host.split(".")
        if len(parts) > 1 and parts[1].isdigit() and 16 <= int(parts[1]) <= 31:
            return True
    return False


def normalize_update_url(url, default_path=""):
    value = (url or "").strip()
    if not value:
        return urljoin(PUBLIC_UPDATE_BASE_URL, default_path.lstrip("/"))

    parsed = urlparse(value)
    if parsed.scheme in {"http", "https"} and is_private_update_host(parsed.hostname):
        public = urlparse(PUBLIC_UPDATE_BASE_URL)
        return urlunparse((
            public.scheme,
            public.netloc,
            parsed.path or "/" + default_path.lstrip("/"),
            parsed.params,
            parsed.query,
            parsed.fragment,
        ))
    return value


def request_json(url, timeout, headers):
    if requests is None:
        raise UpdateSkipped("requests is not installed")
    response = requests.get(url, timeout=timeout, headers=headers)
    response.raise_for_status()
    return response.json()


def download_file(url, destination, timeout, headers):
    if requests is None:
        raise UpdateSkipped("requests is not installed")
    with requests.get(url, timeout=timeout, headers=headers, stream=True) as response:
        response.raise_for_status()
        with Path(destination).open("wb") as handle:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    handle.write(chunk)


def should_skip(relative_path):
    rel_key = relative_path.as_posix()
    parts = relative_path.parts
    if not parts:
        return True
    if rel_key == "service/export_schedule.txt":
        return True
    if "__pycache__" in parts:
        return True
    if parts[0] not in SERVICE_UPDATE_DIRS and rel_key not in SERVICE_UPDATE_FILES:
        return True
    if relative_path.suffix.lower() in {".pyc", ".pyo", ".log"}:
        return True
    return False


def normalize_policy_items(value):
    if not value:
        return []
    if isinstance(value, str):
        raw_items = value.replace(";", ",").split(",")
    elif isinstance(value, (list, tuple, set)):
        raw_items = value
    else:
        return []
    result = []
    for item in raw_items:
        text = str(item or "").strip().replace("\\", "/").strip("/")
        if text:
            result.append(text)
    return result


def merge_policy_rule(target, rule):
    if not isinstance(rule, dict):
        return
    target["blocked_modules"].extend(normalize_policy_items(rule.get("blocked_modules") or rule.get("modules")))
    target["blocked_paths"].extend(normalize_policy_items(rule.get("blocked_paths") or rule.get("paths")))


def update_policy_for_client(manifest, client_id):
    policy = manifest.get("update_policy") or {}
    if not isinstance(policy, dict):
        policy = {}

    result = {"blocked_modules": [], "blocked_paths": []}
    merge_policy_rule(result, policy.get("default"))
    merge_policy_rule(result, policy.get("*"))

    clients = policy.get("clients") or policy.get("points") or {}
    if isinstance(clients, dict):
        client_key = str(client_id or "").strip()
        for key in (client_key, str(client_key).lower()):
            if key and key in clients:
                merge_policy_rule(result, clients.get(key))
                break

    result["blocked_modules"] = sorted(set(result["blocked_modules"]))
    result["blocked_paths"] = sorted(set(result["blocked_paths"]))
    # Newly enabled module is opt-in for explicitly addressed clients only.
    module_clients = policy.get("module_clients") or {}
    for module in ('hyperion2', 'proapteka'):
        allowed_clients = module_clients.get(module, []) if isinstance(module_clients, dict) else []
        if str(client_id or "").strip() not in normalize_policy_items(allowed_clients):
            result["blocked_modules"] = sorted(set(result["blocked_modules"] + [module]))
    return result


def is_blocked_by_policy(relative_path, policy):
    rel_key = relative_path.as_posix()
    parts = relative_path.parts

    for module in policy.get("blocked_modules", []):
        module = str(module).strip().strip("/")
        if module and len(parts) >= 2 and parts[0] == "modules" and parts[1].lower() == module.lower():
            return True

    for blocked_path in policy.get("blocked_paths", []):
        prefix = str(blocked_path).replace("\\", "/").strip("/")
        if prefix and (rel_key == prefix or rel_key.startswith(prefix.rstrip("/") + "/")):
            return True

    return False


def copy_tree(source_dir, app_dir, policy=None):
    copied = 0
    skipped = 0
    policy_skipped = 0
    policy = policy or {"blocked_modules": [], "blocked_paths": []}
    for source_path in Path(source_dir).rglob("*"):
        if source_path.is_dir():
            continue
        relative = source_path.relative_to(source_dir)
        if should_skip(relative):
            skipped += 1
            continue
        if is_blocked_by_policy(relative, policy):
            policy_skipped += 1
            continue
        target_path = Path(app_dir) / relative
        target_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(source_path), str(target_path))
        copied += 1
    return copied, skipped, policy_skipped


def backup_current(app_dir, backup_root):
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    backup_dir = Path(backup_root) / f"before_update_{timestamp}"
    backup_dir.mkdir(parents=True, exist_ok=True)
    copied = 0
    for source_path in Path(app_dir).rglob("*"):
        if source_path.is_dir():
            continue
        relative = source_path.relative_to(app_dir)
        if should_skip(relative):
            continue
        target_path = backup_dir / relative
        target_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(source_path), str(target_path))
        copied += 1
    return backup_dir, copied


def find_payload_root(extract_dir):
    extract_dir = Path(extract_dir)
    if (extract_dir / "service" / "windows_service.py").exists():
        return extract_dir
    children = [item for item in extract_dir.iterdir() if item.is_dir()]
    if len(children) == 1 and (children[0] / "service" / "windows_service.py").exists():
        return children[0]
    return extract_dir


def apply_update(app_dir, manifest, package_path, logger, client_id=""):
    temp_root = Path(app_dir) / "temp" / "updates"
    temp_root.mkdir(parents=True, exist_ok=True)
    backup_root = Path(app_dir) / "backup" / "updates"
    backup_dir, backup_count = backup_current(app_dir, backup_root)
    logger.info("Update backup created: %s (%s files)", backup_dir, backup_count)
    policy = update_policy_for_client(manifest, client_id)
    if policy.get("blocked_modules") or policy.get("blocked_paths"):
        logger.info("Update policy for client %s: %s", client_id or "-", policy)

    with tempfile.TemporaryDirectory(prefix="extract_", dir=str(temp_root)) as extract_dir:
        with zipfile.ZipFile(package_path) as archive:
            archive.extractall(extract_dir)
        payload_root = find_payload_root(extract_dir)
        copied, skipped, policy_skipped = copy_tree(payload_root, app_dir, policy=policy)

    remote_version = str(manifest.get("version", "")).strip()
    if remote_version:
        (Path(app_dir) / "VERSION").write_text(remote_version + "\n", encoding="utf-8")
    logger.info(
        "Update applied: copied=%s skipped=%s policy_skipped=%s version=%s",
        copied,
        skipped,
        policy_skipped,
        remote_version,
    )
    return copied, skipped, policy_skipped


def check_for_update(app_dir, logger=None, force=False):
    app_dir = Path(app_dir).resolve()
    logger = logger or logging.getLogger("updater")
    config = read_config(app_dir)
    enabled = option_bool(config, "UPDATER", "enabled", default=True)
    if not enabled and not force:
        raise UpdateSkipped("updater is disabled")

    state_path = app_dir / "log" / "updater_state.json"
    state_path.parent.mkdir(parents=True, exist_ok=True)
    # The previous updater skips Hyperion2. Reapply once with the new allowlist
    # after the service restarts, even if VERSION already matches the manifest.
    capability_path = app_dir / "log" / "updater_targeted_modules_v2.json"
    capability_pending = not capability_path.exists()
    interval = option_int(config, "UPDATER", "check_interval_seconds", DEFAULT_CHECK_INTERVAL_SECONDS)
    now = time.time()
    if not force and not capability_pending and state_path.exists() and interval > 0:
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
            last_checked = float(state.get("last_checked_at", 0))
            if now - last_checked < interval:
                raise UpdateSkipped("check interval has not elapsed")
        except json.JSONDecodeError:
            pass

    base_url = normalize_update_url(option(config, "UPDATER", "base_url", DEFAULT_BASE_URL) or DEFAULT_BASE_URL)
    manifest_url = normalize_update_url(
        option(config, "UPDATER", "manifest_url", DEFAULT_MANIFEST_URL) or DEFAULT_MANIFEST_URL,
        "updates/export_csv_tomail/manifest.json",
    )
    api_key = option(config, "UPDATER", "api_key", "")
    timeout = option_int(config, "UPDATER", "timeout_seconds", DEFAULT_TIMEOUT)
    client_id = read_client_id(config, app_dir)
    headers = {}
    if api_key:
        headers["X-API-Key"] = api_key

    logger.info("Checking update manifest: %s", manifest_url)
    manifest = request_json(manifest_url, timeout, headers)
    current = local_version(app_dir)
    remote = str(manifest.get("version", "")).strip()
    if not remote:
        raise UpdateSkipped("manifest does not contain version")
    if not force and not is_newer(remote, current) and not (capability_pending and remote == current):
        state_path.write_text(
            json.dumps({"last_checked_at": now, "current_version": current, "remote_version": remote}, indent=2),
            encoding="utf-8",
        )
        raise UpdateSkipped(f"already up to date: {current}")

    package_url = ensure_url(base_url, manifest.get("url") or manifest.get("download_url") or manifest.get("archive"))
    temp_root = app_dir / "temp" / "updates"
    temp_root.mkdir(parents=True, exist_ok=True)
    package_path = temp_root / f"export_csv_tomail_{remote}.zip"
    logger.info("Downloading update package: %s", package_url)
    download_file(package_url, package_path, timeout, headers)

    expected_sha256 = str(manifest.get("sha256", "")).strip().lower()
    if expected_sha256:
        actual_sha256 = file_sha256(package_path)
        if actual_sha256.lower() != expected_sha256:
            raise RuntimeError(f"sha256 mismatch: expected {expected_sha256}, got {actual_sha256}")

    copied, skipped, policy_skipped = apply_update(app_dir, manifest, package_path, logger, client_id=client_id)
    capability_path.write_text(json.dumps({"version": remote, "client_id": client_id}), encoding="utf-8")
    state_path.write_text(
        json.dumps(
            {
                "last_checked_at": now,
                "previous_version": current,
                "current_version": remote,
                "client_id": client_id,
                "copied": copied,
                "skipped": skipped,
                "policy_skipped": policy_skipped,
                "package": str(package_path),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return {
        "updated": True,
        "previous_version": current,
        "current_version": remote,
        "copied": copied,
        "policy_skipped": policy_skipped,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--app-dir", default=str(Path(__file__).resolve().parent.parent))
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        result = check_for_update(args.app_dir, force=args.force)
        print(json.dumps(result, ensure_ascii=False))
        return 2 if result.get("updated") else 0
    except UpdateSkipped as exc:
        print(f"Update skipped: {exc}")
        return 0
    except Exception as exc:
        print(f"Update failed: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
