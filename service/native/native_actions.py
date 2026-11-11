# -*- coding: utf-8 -*-
"""File/SQL actions shared with the Python service, without importing pywin32."""
import json
import sys
import zipfile
import configparser
from pathlib import Path
import fdb
import requests
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from remote_control import build_headers, read_config as read_remote_config

class Actions:
    @staticmethod
    def _read_config_path(path):
        config = configparser.ConfigParser()
        for encoding in ("utf-8", "cp1251"):
            try:
                config.read(path, encoding=encoding)
                return config
            except UnicodeDecodeError:
                continue
        config.read(path)
        return config


    @staticmethod
    def _safe_archive_member_name(path, index):
        file_path = Path(path)
        name = file_path.name or f"file_{index}"
        safe = "".join(ch if ch.isalnum() or ch in "._- " else "_" for ch in name).strip()
        return safe or f"file_{index}"


    @staticmethod
    def _resolve_requested_file_path(app_dir, raw_path):
        raw_path = str(raw_path or "").strip().strip('"')
        if not raw_path:
            return None

        path = Path(raw_path)
        candidates = [path]
        if not path.is_absolute():
            normalized = raw_path.replace("\\", "/").lstrip("./")
            candidates = [
                Path(app_dir) / raw_path,
                Path(app_dir) / normalized,
                Path.cwd() / raw_path,
                path,
            ]

        for candidate in candidates:
            try:
                if candidate.exists() and candidate.is_file():
                    return candidate
            except OSError:
                continue
        return None


    def _fetch_export_files_command(self, app_dir, command_id, payload):
        files = payload.get("files") or []
        if not isinstance(files, list) or not files:
            raise ValueError("files list is empty")

        upload_url = str(payload.get("upload_url") or "").strip()
        if not upload_url:
            raise ValueError("upload_url is empty")

        archives_dir = Path(app_dir) / "service" / "file_archives"
        archives_dir.mkdir(parents=True, exist_ok=True)
        archive_path = archives_dir / f"export_files_{command_id}.zip"
        added = []
        missing = []
        used_names = set()

        with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for index, item in enumerate(files, start=1):
                if isinstance(item, dict):
                    raw_path = item.get("path") or item.get("file_path") or ""
                else:
                    raw_path = str(item or "")
                raw_path = str(raw_path).strip()
                if not raw_path:
                    continue
                file_path = self._resolve_requested_file_path(app_dir, raw_path)
                if file_path is None:
                    missing.append(raw_path)
                    continue
                arcname = self._safe_archive_member_name(file_path, index)
                if arcname in used_names:
                    stem = Path(arcname).stem
                    suffix = Path(arcname).suffix
                    arcname = f"{stem}_{index}{suffix}"
                used_names.add(arcname)
                archive.write(str(file_path), arcname=arcname)
                added.append(str(file_path))

        if not added:
            try:
                archive_path.unlink()
            except OSError:
                pass
            examples = "; ".join(missing[:5])
            suffix = f". Missing examples: {examples}" if examples else ""
            raise FileNotFoundError(f"No requested files were found on client{suffix}")

        headers = build_headers(read_remote_config(app_dir), app_dir)

        data = {
            "id": command_id,
            "point_id": payload.get("point_id") or payload.get("client") or "",
            "analytics_id": payload.get("analytics_id") or "",
            "missing": json.dumps(missing, ensure_ascii=False),
        }
        with archive_path.open("rb") as handle:
            response = requests.post(
                upload_url,
                data=data,
                files={"archive": (archive_path.name, handle, "application/zip")},
                headers=headers,
                timeout=120,
            )
        response.raise_for_status()
        try:
            response_data = response.json()
        except ValueError:
            response_data = {}
        archive_url = response_data.get("archive_url") or response_data.get("url") or ""
        message = f"Archive uploaded: {len(added)} file(s), {archive_path.stat().st_size} bytes"
        if missing:
            message += f"; missing: {len(missing)}"
        if archive_url:
            message += f"; {archive_url}"
        return message


    @staticmethod
    def _safe_sql_script_path(app_dir, module, script):
        module = str(module or "").strip()
        script = str(script or "").strip()
        if not module or not script:
            raise ValueError("module and script are required")
        if not all(ch.isalnum() or ch in {"_", "-"} for ch in module):
            raise ValueError(f"unsafe module name: {module}")
        if not all(ch.isalnum() or ch in {"_", "-", "."} for ch in script):
            raise ValueError(f"unsafe script name: {script}")

        path = Path(app_dir) / "modules" / module / "sql" / script
        resolved = path.resolve()
        sql_root = (Path(app_dir) / "modules" / module / "sql").resolve()
        if sql_root not in resolved.parents:
            raise ValueError(f"script path leaves module sql directory: {script}")
        if not resolved.exists() or not resolved.is_file():
            raise FileNotFoundError(f"SQL script not found: {resolved}")
        return resolved


    @staticmethod
    def _split_firebird_script(script_text):
        statements = []
        terminator = ";"
        buffer = []

        for raw_line in script_text.splitlines():
            line = raw_line.strip()
            upper = line.upper()
            if upper.startswith("SET TERM"):
                parts = line.split()
                if len(parts) >= 3:
                    terminator = parts[2]
                continue
            if not line or line.startswith("--"):
                continue

            buffer.append(raw_line)
            if line.endswith(terminator):
                statement = "\n".join(buffer).rstrip()
                statement = statement[: -len(terminator)].strip()
                if statement:
                    statements.append(statement)
                buffer = []

        tail = "\n".join(buffer).strip()
        if tail:
            statements.append(tail)
        return statements


    def _run_sql_script_command(self, app_dir, payload):
        module = payload.get("module") or payload.get("firm") or ""
        script = payload.get("script") or payload.get("sql_file") or payload.get("file") or ""
        script_path = self._safe_sql_script_path(app_dir, module, script)
        script_text = script_path.read_text(encoding="utf-8", errors="replace")
        statements = self._split_firebird_script(script_text)
        if not statements:
            raise ValueError(f"SQL script is empty: {script_path}")

        app_config = self._read_config_path(Path(app_dir) / "config.ini")
        host = app_config.get("BASE_CONF", "HOST", fallback="").strip() or None
        database = app_config.get("BASE_CONF", "PATH", fallback="").strip()
        if not database:
            raise ValueError("BASE_CONF.PATH is empty")

        conn = fdb.connect(host=host, database=database, user="sysdba", password="masterkey")
        try:
            cursor = conn.cursor()
            for statement in statements:
                cursor.execute(statement)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

        return f"SQL script executed: {module}/sql/{script}, statements={len(statements)}"
