# -*- coding: utf-8 -*-
import argparse
import hashlib
import json
import os
import zipfile
from pathlib import Path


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


def read_version(root):
    version_path = root / "VERSION"
    if not version_path.exists():
        raise SystemExit("VERSION file not found")
    return version_path.read_text(encoding="utf-8").strip()


def should_skip(path, root):
    rel = path.relative_to(root)
    rel_key = rel.as_posix()
    parts = rel.parts
    if not parts:
        return True
    if rel_key == "service/export_schedule.txt":
        return True
    if "__pycache__" in parts:
        return True
    if parts[0] not in SERVICE_UPDATE_DIRS and rel_key not in SERVICE_UPDATE_FILES:
        return True
    if parts[0] not in SERVICE_UPDATE_DIRS and rel_key in SERVICE_UPDATE_FILES:
        return False
    if parts[0] in SERVICE_UPDATE_DIRS and rel_key in SERVICE_UPDATE_FILES:
        return False
    if parts[0] not in SERVICE_UPDATE_DIRS:
        return True
    if path.suffix.lower() in {".pyc", ".pyo", ".log", ".bak"}:
        return True
    return False


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_update_policy(root):
    policy_path = Path(root) / "update_policy.json"
    if not policy_path.exists():
        return {}
    with policy_path.open("r", encoding="utf-8") as handle:
        policy = json.load(handle)
    if not isinstance(policy, dict):
        raise SystemExit("update_policy.json must contain a JSON object")
    return policy


def build_package(root, output_dir, base_url_path):
    root = Path(root).resolve()
    output_dir = Path(output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    version = read_version(root)
    archive_name = f"export_csv_tomail_{version}.zip"
    archive_path = output_dir / archive_name
    manifest_path = output_dir / "manifest.json"

    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for current_root, dirnames, filenames in os.walk(root):
            current_root = Path(current_root)
            relative_root = current_root.relative_to(root)
            if str(relative_root) == ".":
                dirnames[:] = [
                    dirname
                    for dirname in dirnames
                    if dirname in SERVICE_UPDATE_DIRS
                    or any(item.startswith(f"{dirname}/") for item in SERVICE_UPDATE_FILES)
                ]
            for filename in filenames:
                path = current_root / filename
                if should_skip(path, root):
                    continue
                if archive_path in path.parents or path == archive_path:
                    continue
                if path == manifest_path:
                    continue
                archive.write(path, path.relative_to(root).as_posix())

    digest = sha256(archive_path)
    url = f"{base_url_path.rstrip('/')}/{archive_name}"
    manifest = {
        "version": version,
        "url": url,
        "sha256": digest,
        "filename": archive_name,
    }
    policy = read_update_policy(root)
    if policy:
        manifest["update_policy"] = policy
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return archive_path, manifest_path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    parser.add_argument("--output-dir", default="dist/update")
    parser.add_argument("--base-url-path", default="/updates/export_csv_tomail")
    args = parser.parse_args()
    archive_path, manifest_path = build_package(args.root, args.output_dir, args.base_url_path)
    print(archive_path)
    print(manifest_path)


if __name__ == "__main__":
    main()
