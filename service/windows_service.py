# -*- coding: utf-8 -*-
import configparser
import datetime
import json
import logging
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import fdb
import requests

from remote_control import (
    RemoteControlDisabled,
    ack_command,
    apply_config_updates,
    build_headers,
    poll_command,
    poll_interval_seconds,
    read_config as read_remote_config,
    send_config_snapshot,
    send_heartbeat,
)
from updater import UpdateSkipped, check_for_update
from native.log_files import fetch_export_logs

try:
    import servicemanager
    import win32event
    import win32service
    import win32serviceutil
except ImportError as exc:
    raise SystemExit(
        "Windows service support requires pywin32. "
        "Install it with: pip install pywin32"
    ) from exc


SERVICE_DIR = Path(__file__).resolve().parent
DEFAULT_APP_DIR = SERVICE_DIR.parent
CONFIG_PATH = DEFAULT_APP_DIR / "config.ini"
DEFAULT_RUN_MINUTE = 0
DEFAULT_CATCH_UP_HOURS = 24
DEFAULT_RETRY_INTERVAL_SECONDS = 15 * 60
DEFAULT_RETRY_MAX_ATTEMPTS = 0
DEFAULT_RESTART_AFTER_UPDATE = True
DEFAULT_UPDATER_CONFIG = {
    "enabled": "1",
    "base_url": "http://service.st-n.ru:9000/",
    "manifest_url": "http://service.st-n.ru:9000/updates/export_csv_tomail/manifest.json",
    "api_key": "",
    "check_interval_seconds": "21600",
    "timeout_seconds": "30",
    "restart_after_update": "1",
}
DEFAULT_REMOTE_CONTROL_CONFIG = {
    "enabled": "1",
    "point_id": "",
    "command_url": "http://service.st-n.ru:9000/api/export-script/command",
    "ack_url": "http://service.st-n.ru:9000/api/export-script/command/ack",
    "heartbeat_url": "http://service.st-n.ru:9000/api/export-script/heartbeat",
    "config_url": "http://service.st-n.ru:9000/api/export-script/config",
    "config_pull_url": "http://service.st-n.ru:9000/api/export-script/config/pull",
    "config_ack_url": "http://service.st-n.ru:9000/api/export-script/config/ack",
    "api_key": "",
    "poll_interval_seconds": "60",
    "timeout_seconds": "15",
}


class ExportCsvToMailService(win32serviceutil.ServiceFramework):
    _svc_name_ = "StandartExportScript"
    _svc_display_name_ = "Standart Export Script"
    _svc_description_ = "Runs Standart export script once per configured interval."

    def __init__(self, args):
        super().__init__(args)
        self.stop_event = win32event.CreateEvent(None, 0, 0, None)
        self.running = True
        self.last_remote_command_id = None
        self.logger = self._create_logger()

    @staticmethod
    def _read_config():
        config = configparser.ConfigParser()
        for encoding in ("utf-8", "cp1251"):
            try:
                config.read(CONFIG_PATH, encoding=encoding)
                return config
            except UnicodeDecodeError:
                continue
        config.read(CONFIG_PATH)
        return config

    @staticmethod
    def _read_config_for_write(path):
        config = configparser.ConfigParser()
        encoding_used = "utf-8"
        for encoding in ("utf-8", "cp1251"):
            try:
                config.read(path, encoding=encoding)
                encoding_used = encoding
                break
            except UnicodeDecodeError:
                continue
        return config, encoding_used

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
    def _ensure_section_options(config, section, defaults, force=None):
        changed = False
        force = force or {}
        if not config.has_section(section):
            config.add_section(section)
            changed = True

        for key, value in defaults.items():
            if not config.has_option(section, key):
                config.set(section, key, value)
                changed = True

        for key, value in force.items():
            if not config.has_option(section, key) or config.get(section, key).strip() != value:
                config.set(section, key, value)
                changed = True

        return changed

    def _ensure_service_config(self):
        config_path = self._read_app_dir() / "config.ini"
        if not config_path.exists():
            self.logger.warning("Config file not found, cannot ensure service sections: %s", config_path)
            return False

        config, encoding = self._read_config_for_write(config_path)
        changed = False
        changed |= self._ensure_section_options(
            config,
            "UPDATER",
            DEFAULT_UPDATER_CONFIG,
        )
        changed |= self._ensure_section_options(
            config,
            "REMOTE_CONTROL",
            DEFAULT_REMOTE_CONTROL_CONFIG,
        )

        if not changed:
            return False

        with config_path.open("w", encoding=encoding, newline="") as handle:
            config.write(handle)
        self.logger.info("Config service sections ensured in %s", config_path)
        return True

    def _create_logger(self):
        log_dir = self._read_app_dir() / "log"
        log_dir.mkdir(parents=True, exist_ok=True)
        logger = logging.getLogger(self._svc_name_)
        logger.setLevel(logging.INFO)
        logger.handlers.clear()

        handler = logging.FileHandler(
            log_dir / "windows_service.log",
            encoding="utf-8",
            delay=True,
        )
        handler.setFormatter(
            logging.Formatter(
                "%(asctime)s - [%(levelname)s] - %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
        )
        logger.addHandler(handler)

        error_handler = logging.FileHandler(
            log_dir / "windows_service_errors.log",
            encoding="utf-8",
            delay=True,
        )
        error_handler.setLevel(logging.WARNING)
        error_handler.setFormatter(handler.formatter)
        logger.addHandler(error_handler)
        return logger

    def _read_app_dir(self):
        config = self._read_config()
        try:
            configured = config.get("SERVICE", "app_dir").strip()
        except configparser.Error:
            configured = ""

        if configured:
            app_dir = Path(configured).expanduser().resolve()
            if (app_dir / "main.py").exists():
                return app_dir

        return DEFAULT_APP_DIR

    def _read_run_minute(self):
        config = self._read_config()
        try:
            minute = config.getint("SERVICE", "run_minute")
        except (configparser.Error, ValueError):
            minute = DEFAULT_RUN_MINUTE

        if minute < 0 or minute > 59:
            return DEFAULT_RUN_MINUTE

        return minute

    def _read_catch_up_hours(self):
        config = self._read_config()
        try:
            hours = config.getint("SERVICE", "catch_up_hours")
        except (configparser.Error, ValueError):
            hours = DEFAULT_CATCH_UP_HOURS

        if hours < 0:
            return 0
        return min(hours, 24 * 31)

    def _read_retry_interval_seconds(self):
        config = self._read_config()
        try:
            seconds = config.getint("SERVICE", "retry_interval_seconds")
        except (configparser.Error, ValueError):
            seconds = DEFAULT_RETRY_INTERVAL_SECONDS
        return max(60, min(seconds, 24 * 60 * 60))

    def _read_retry_max_attempts(self):
        config = self._read_config()
        try:
            attempts = config.getint("SERVICE", "retry_max_attempts")
        except (configparser.Error, ValueError):
            attempts = DEFAULT_RETRY_MAX_ATTEMPTS
        return max(0, attempts)

    def _read_restart_after_update(self):
        config = self._read_config()
        try:
            raw = config.get("UPDATER", "restart_after_update").strip()
        except configparser.Error:
            return DEFAULT_RESTART_AFTER_UPDATE
        if raw == "":
            return DEFAULT_RESTART_AFTER_UPDATE
        return raw.lower() in {"1", "true", "yes", "y", "on"}

    def _read_schedule_path(self):
        config = self._read_config()
        app_dir = self._read_app_dir()
        try:
            configured = config.get("SERVICE", "schedule_file").strip()
        except configparser.Error:
            configured = ""

        if configured:
            schedule_path = Path(configured).expanduser()
            if not schedule_path.is_absolute():
                schedule_path = app_dir / schedule_path
            return schedule_path.resolve()

        return app_dir / "service" / "export_schedule.txt"

    def _state_path(self):
        return self._read_app_dir() / "log" / "windows_service_state.json"

    def _read_python_executable(self):
        config = self._read_config()
        app_dir = self._read_app_dir()

        configured = ""
        try:
            configured = config.get("SERVICE", "python_executable").strip()
        except configparser.Error:
            pass

        candidates = [
            configured,
            str(app_dir / "python" / "python.exe"),
            str(app_dir / "python" / "Scripts" / "python.exe"),
            str(app_dir / "venv" / "Scripts" / "python.exe"),
            str(Path(sys.prefix) / "python.exe"),
            str(Path(getattr(sys, "base_prefix", sys.prefix)) / "python.exe"),
            sys.executable,
            "python",
        ]

        for candidate in candidates:
            candidate = str(candidate or "").strip()
            if not candidate:
                continue

            candidate_name = Path(candidate).name.lower()
            if candidate_name in {"pythonservice.exe", "pythonservice_d.exe"}:
                continue

            if Path(candidate).is_absolute():
                if Path(candidate).exists():
                    return candidate
                continue

            resolved = shutil.which(candidate)
            if resolved:
                return resolved

        raise FileNotFoundError(
            "Python executable not found. Set [SERVICE] python_executable "
            "or put Python into .\\python."
        )

    def SvcStop(self):
        self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
        self.running = False
        win32event.SetEvent(self.stop_event)
        self.logger.info("Stop requested")

    def SvcDoRun(self):
        servicemanager.LogInfoMsg(f"{self._svc_name_} started")
        self.logger.info("Service started")
        self._ensure_service_config()
        if send_heartbeat(self._read_app_dir(), status="started"):
            self.logger.info("Service heartbeat sent")
        if send_config_snapshot(self._read_app_dir()):
            self.logger.info("Service config snapshot sent")
        applied_configs = apply_config_updates(self._read_app_dir(), logger=self.logger)
        if applied_configs:
            self.logger.info("Applied %s config update(s) on startup", len(applied_configs))
        self.main()

    @staticmethod
    def _tail_text(value, max_chars=1500):
        value = (value or "").strip()
        if len(value) <= max_chars:
            return value
        return "..." + value[-max_chars:]

    @classmethod
    def _export_diagnostic_text(cls, stdout, stderr):
        combined = f"{stderr or ''}\n{stdout or ''}".replace("\r", "\n")
        lines = [line.strip() for line in combined.splitlines() if line.strip()]
        noise_markers = (
            "Uploading......:",
            "blocks/s",
            "?blocks/s",
            "it/s]",
            "%|",
        )
        error_markers = (
            "Traceback",
            "Exception",
            "Error",
            "ERROR",
            "failed",
            "Failed",
            "Critical",
            "Ошибка",
            "ошибка",
        )

        useful_errors = [
            line
            for line in lines
            if any(marker in line for marker in error_markers)
            and not any(marker in line for marker in noise_markers)
        ]
        if useful_errors:
            return cls._tail_text("\n".join(useful_errors[-20:]), 3000)

        useful_tail = [
            line
            for line in lines
            if not any(marker in line for marker in noise_markers)
        ]
        return cls._tail_text("\n".join(useful_tail[-20:]) or "no output", 3000)

    def _run_export(self, force=False, firm=""):
        app_dir = self._read_app_dir()
        command = [self._read_python_executable(), str(app_dir / "main.py")]
        if force:
            command.append("--force")
        if firm:
            command.append(str(firm))
        self.logger.info("Starting export: %s", " ".join(command))
        started = time.monotonic()
        env = os.environ.copy()
        env["PYTHONNOUSERSITE"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"

        result = subprocess.run(
            command,
            cwd=str(app_dir),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )

        elapsed = time.monotonic() - started
        if result.stdout:
            self.logger.info("Export stdout:\n%s", result.stdout.strip())
        if result.stderr:
            self.logger.warning("Export stderr:\n%s", result.stderr.strip())

        if result.returncode == 0:
            self.logger.info("Export finished successfully in %.1f seconds", elapsed)
            return {
                "success": True,
                "returncode": result.returncode,
                "elapsed": elapsed,
                "stdout": result.stdout or "",
                "stderr": result.stderr or "",
            }
        else:
            self.logger.error(
                "Export finished with code %s in %.1f seconds",
                result.returncode,
                elapsed,
            )
            details = self._export_diagnostic_text(result.stdout, result.stderr)
            return {
                "success": False,
                "returncode": result.returncode,
                "elapsed": elapsed,
                "stdout": result.stdout or "",
                "stderr": result.stderr or "",
                "message": f"Export failed with code {result.returncode} in {elapsed:.1f}s: {details}",
            }

    def _check_for_updates(self):
        app_dir = self._read_app_dir()
        try:
            result = check_for_update(app_dir, logger=self.logger)
        except UpdateSkipped as exc:
            self.logger.info("Update skipped: %s", exc)
            return False
        except Exception as exc:
            self.logger.exception("Update check failed: %s", exc)
            return False

        if result.get("updated"):
            self.logger.info(
                "Application updated from %s to %s",
                result.get("previous_version"),
                result.get("current_version"),
            )
            return True
        return False

    def _request_restart_after_update(self):
        if not self._read_restart_after_update():
            self.logger.info("Service restart after update is disabled")
            return

        service_name = self._svc_name_
        powershell = shutil.which("powershell.exe") or shutil.which("powershell")
        if not powershell:
            self.logger.warning("PowerShell not found, cannot restart service after update")
            return

        command = (
            "$serviceName = '"
            + service_name.replace("'", "''")
            + "'; "
            "Start-Sleep -Seconds 5; "
            "$service = Get-Service -Name $serviceName -ErrorAction SilentlyContinue; "
            "if ($null -eq $service) { exit 1 }; "
            "if ($service.Status -ne 'Stopped') { "
            "  Stop-Service -Name $serviceName -Force -ErrorAction SilentlyContinue; "
            "  $service.WaitForStatus('Stopped', [TimeSpan]::FromSeconds(30)); "
            "} "
            "Start-Service -Name $serviceName"
        )

        try:
            subprocess.Popen(
                [
                    powershell,
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-WindowStyle",
                    "Hidden",
                    "-Command",
                    command,
                ],
                close_fds=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception as exc:
            self.logger.exception("Could not start service restart helper: %s", exc)
            return

        self.logger.info("Service restart helper started after update")
        self.running = False
        win32event.SetEvent(self.stop_event)

    def _check_remote_command(self):
        app_dir = self._read_app_dir()
        try:
            command = poll_command(app_dir, self.last_remote_command_id)
        except RemoteControlDisabled as exc:
            self.logger.info("Remote control skipped: %s", exc)
            return False
        except Exception as exc:
            self.logger.exception("Remote command check failed: %s", exc)
            return False

        if not command:
            return False

        command_id = command["id"]
        self.last_remote_command_id = command_id
        self.logger.info("Remote command received: %s (%s)", command["command"], command_id)
        command_name = command["command"]
        ack_command(app_dir, command_id, "started", f"{command_name} started by remote command")
        if command_name == "fetch_export_logs":
            try:
                result = fetch_export_logs(app_dir, command_id, command.get("payload") or {})
            except Exception as exc:
                self.logger.exception("Fetch export logs command failed")
                ack_command(app_dir, command_id, "error", str(exc))
                return True
            ack_command(app_dir, command_id, "done", result)
            return True
        if self._check_for_updates():
            ack_command(
                app_dir,
                command_id,
                "done",
                "Update applied before export; service restart requested",
            )
            self._request_restart_after_update()
            return True

        payload = command.get("payload") or {}
        if command_name in {"run_sql_script", "execute_sql_script"}:
            try:
                result = self._run_sql_script_command(app_dir, payload)
            except Exception as exc:
                self.logger.exception("SQL script command failed")
                ack_command(app_dir, command_id, "error", str(exc))
                return True
            ack_command(app_dir, command_id, "done", result)
            return True

        if command_name in {"fetch_export_files", "fetch_files"}:
            try:
                result = self._fetch_export_files_command(app_dir, command_id, payload)
            except Exception as exc:
                self.logger.exception("Fetch export files command failed")
                ack_command(app_dir, command_id, "error", str(exc))
                return True
            ack_command(app_dir, command_id, "done", result)
            return True

        firm = payload.get("firm") or payload.get("module") or payload.get("export") or ""
        force = command_name in {"force_run", "force_start"}
        try:
            result = self._run_export(force=force, firm=firm)
        except Exception as exc:
            ack_command(app_dir, command_id, "error", str(exc))
            raise
        if result["success"]:
            ack_command(app_dir, command_id, "done", "Export finished")
        else:
            ack_command(app_dir, command_id, "error", result.get("message") or "Export process finished with error")
        return True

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

    @staticmethod
    def _parse_cron_field(value, min_value, max_value):
        value = value.strip()
        if value == "*":
            return set(range(min_value, max_value + 1))

        result = set()
        for part in value.split(","):
            part = part.strip()
            if not part:
                continue

            step = 1
            if "/" in part:
                part, raw_step = part.split("/", 1)
                step = int(raw_step)
                if step <= 0:
                    raise ValueError("step must be greater than zero")

            if part == "*":
                start = min_value
                end = max_value
            elif "-" in part:
                raw_start, raw_end = part.split("-", 1)
                start = int(raw_start)
                end = int(raw_end)
            else:
                start = int(part)
                end = int(part)

            if start < min_value or end > max_value or start > end:
                raise ValueError(f"value out of range: {value}")

            result.update(range(start, end + 1, step))

        return result

    def _read_schedule(self):
        schedule_path = self._read_schedule_path()
        if not schedule_path.exists():
            self.logger.warning("Schedule file not found: %s", schedule_path)
            return []

        schedules = []
        for line_number, raw_line in enumerate(
            schedule_path.read_text(encoding="utf-8-sig").splitlines(),
            start=1,
        ):
            line = raw_line.split("#", 1)[0].strip()
            if not line:
                continue

            parts = line.split()
            if len(parts) != 5:
                self.logger.warning(
                    "Skip schedule line %s: expected 5 fields, got %s",
                    line_number,
                    len(parts),
                )
                continue

            try:
                schedules.append(
                    {
                        "line": line,
                        "minutes": self._parse_cron_field(parts[0], 0, 59),
                        "hours": self._parse_cron_field(parts[1], 0, 23),
                        "days": self._parse_cron_field(parts[2], 1, 31),
                        "months": self._parse_cron_field(parts[3], 1, 12),
                        "weekdays": self._parse_cron_field(parts[4], 0, 6),
                    }
                )
            except ValueError as exc:
                self.logger.warning(
                    "Skip schedule line %s (%s): %s",
                    line_number,
                    line,
                    exc,
                )

        return schedules

    @staticmethod
    def _matches_schedule(moment, schedule):
        return (
            moment.minute in schedule["minutes"]
            and moment.hour in schedule["hours"]
            and moment.day in schedule["days"]
            and moment.month in schedule["months"]
            and moment.weekday() in schedule["weekdays"]
        )

    def _iter_due_runs(self, since_time, until_time, schedules):
        current = since_time.replace(second=0, microsecond=0) + datetime.timedelta(minutes=1)
        until_time = until_time.replace(second=0, microsecond=0)
        due = []

        while current <= until_time:
            for schedule in schedules:
                if self._matches_schedule(current, schedule):
                    due.append((current, schedule["line"]))
                    break
            current += datetime.timedelta(minutes=1)

        return due

    def _load_state(self):
        state_path = self._state_path()
        if not state_path.exists():
            return {}

        try:
            return json.loads(state_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            self.logger.warning("Could not read service state: %s", exc)
            return {}

    def _save_state(self, state):
        state_path = self._state_path()
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(
            json.dumps(state, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    @staticmethod
    def _parse_state_datetime(value):
        if not value:
            return None
        try:
            return datetime.datetime.fromisoformat(value)
        except ValueError:
            return None

    def _schedule_retry(self, state, run_time, schedule_line, retry_count):
        next_retry = datetime.datetime.now() + datetime.timedelta(
            seconds=self._read_retry_interval_seconds()
        )
        state["failed_run_at"] = run_time.isoformat(timespec="seconds")
        state["failed_schedule"] = schedule_line
        state["retry_count"] = retry_count
        state["next_retry_at"] = next_retry.isoformat(timespec="seconds")
        self.logger.warning(
            "Scheduled export failed; retry attempt %s planned at %s",
            retry_count + 1,
            next_retry,
        )

    def _clear_retry_state(self, state):
        for key in ("failed_run_at", "failed_schedule", "retry_count", "next_retry_at"):
            state.pop(key, None)

    def _run_scheduled_export_attempt(self, state, run_time, schedule_line, retrying=False):
        retry_count = int(state.get("retry_count") or 0)
        if retrying:
            retry_count += 1
            max_attempts = self._read_retry_max_attempts()
            if max_attempts and retry_count > max_attempts:
                self.logger.error(
                    "Scheduled export retry limit reached for %s by '%s'",
                    run_time,
                    schedule_line,
                )
                self._clear_retry_state(state)
                return False

        try:
            updated = self._check_for_updates()
            if updated:
                self.logger.info("Update was applied; scheduled export will retry after service restart")
                self._schedule_retry(state, run_time, schedule_line, retry_count)
                self._request_restart_after_update()
                return False

            applied_configs = apply_config_updates(self._read_app_dir(), logger=self.logger)
            if applied_configs:
                self.logger.info("Config update was applied; scheduled export will retry after service restart")
                self._schedule_retry(state, run_time, schedule_line, retry_count)
                self._request_restart_after_update()
                return False

            result = self._run_export()
            if result["success"]:
                state["last_run_at"] = run_time.isoformat(timespec="seconds")
                state["last_schedule"] = schedule_line
                self._clear_retry_state(state)
                return True
        except Exception:
            self.logger.exception("Scheduled export attempt failed; keeping it pending for retry")

        self._schedule_retry(state, run_time, schedule_line, retry_count)
        return False

    def _run_due_exports(self):
        now = datetime.datetime.now()
        schedules = self._read_schedule()
        if not schedules:
            self.logger.info("No enabled schedule lines, export skipped")
            return

        state = self._load_state()
        failed_run_at = self._parse_state_datetime(state.get("failed_run_at"))
        failed_schedule = state.get("failed_schedule")
        next_retry_at = self._parse_state_datetime(state.get("next_retry_at"))
        if failed_run_at and failed_schedule:
            if next_retry_at and now < next_retry_at:
                self.logger.info(
                    "Scheduled export retry for %s by '%s' is planned at %s",
                    failed_run_at,
                    failed_schedule,
                    next_retry_at,
                )
                state["last_checked_at"] = now.isoformat(timespec="seconds")
                self._save_state(state)
                return

            self.logger.info(
                "Retrying failed scheduled export from %s by '%s'",
                failed_run_at,
                failed_schedule,
            )
            try:
                self._run_scheduled_export_attempt(
                    state,
                    failed_run_at,
                    failed_schedule,
                    retrying=True,
                )
            finally:
                state["last_checked_at"] = datetime.datetime.now().isoformat(timespec="seconds")
                self._save_state(state)
            return

        last_checked = self._parse_state_datetime(state.get("last_checked_at"))
        catch_up_start = now - datetime.timedelta(hours=self._read_catch_up_hours())
        if last_checked and last_checked > now:
            self.logger.warning("Service checkpoint is in the future; checking the catch-up window")
            last_checked = None
        since_time = max(last_checked, catch_up_start) if last_checked else catch_up_start
        due_runs = self._iter_due_runs(since_time, now, schedules)

        state["last_checked_at"] = now.isoformat(timespec="seconds")
        if not due_runs:
            self.logger.info("No scheduled exports due between %s and %s", since_time, now)
            self._save_state(state)
            return

        run_time, schedule_line = due_runs[-1]
        self.logger.info(
            "Scheduled export due at %s by '%s' (%s due slot(s), running once)",
            run_time,
            schedule_line,
            len(due_runs),
        )

        try:
            self._run_scheduled_export_attempt(
                state,
                run_time,
                schedule_line,
                retrying=False,
            )
        finally:
            state["last_checked_at"] = datetime.datetime.now().isoformat(timespec="seconds")
            self._save_state(state)

    def main(self):
        while self.running:
            try:
                remote_ran = self._check_remote_command()
                if remote_ran:
                    continue
                self._run_due_exports()
            except Exception as exc:
                self.logger.exception("Service activation failed: %s", exc)

            run_minute = self._read_run_minute()
            wait_seconds = self._seconds_until_next_activation(run_minute)
            remote_interval = poll_interval_seconds(self._read_app_dir())
            if remote_interval:
                wait_seconds = min(wait_seconds, remote_interval)
            self.logger.info(
                "Next check at minute %02d, waiting %s seconds",
                run_minute,
                wait_seconds,
            )

            wait_result = win32event.WaitForSingleObject(
                self.stop_event,
                wait_seconds * 1000,
            )
            if wait_result == win32event.WAIT_OBJECT_0:
                break

        self.logger.info("Service stopped")
        servicemanager.LogInfoMsg(f"{self._svc_name_} stopped")

    def _seconds_until_next_activation(self, run_minute):
        now = datetime.datetime.now()
        next_run = now.replace(minute=run_minute, second=0, microsecond=0)
        if next_run <= now:
            next_run = next_run + datetime.timedelta(hours=1)

        return max(1, int((next_run - now).total_seconds()))


if __name__ == "__main__":
    win32serviceutil.HandleCommandLine(ExportCsvToMailService)
