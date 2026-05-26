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
from pathlib import Path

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


class ExportCsvToMailService(win32serviceutil.ServiceFramework):
    _svc_name_ = "StandartExportScript"
    _svc_display_name_ = "Standart Export Script"
    _svc_description_ = "Runs Standart export script once per configured interval."

    def __init__(self, args):
        super().__init__(args)
        self.stop_event = win32event.CreateEvent(None, 0, 0, None)
        self.running = True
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

    def _create_logger(self):
        log_dir = self._read_app_dir() / "log"
        log_dir.mkdir(parents=True, exist_ok=True)
        logger = logging.getLogger(self._svc_name_)
        logger.setLevel(logging.INFO)
        logger.handlers.clear()

        handler = logging.FileHandler(log_dir / "windows_service.log", encoding="utf-8")
        handler.setFormatter(
            logging.Formatter(
                "%(asctime)s - [%(levelname)s] - %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
        )
        logger.addHandler(handler)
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
        self.main()

    def _run_export(self):
        app_dir = self._read_app_dir()
        command = [self._read_python_executable(), str(app_dir / "main.py")]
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
        else:
            self.logger.error(
                "Export finished with code %s in %.1f seconds",
                result.returncode,
                elapsed,
            )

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

    def _run_due_exports(self):
        now = datetime.datetime.now()
        schedules = self._read_schedule()
        if not schedules:
            self.logger.info("No enabled schedule lines, export skipped")
            return

        state = self._load_state()
        last_checked = self._parse_state_datetime(state.get("last_checked_at"))
        catch_up_start = now - datetime.timedelta(hours=self._read_catch_up_hours())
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
            self._run_export()
            state["last_run_at"] = run_time.isoformat(timespec="seconds")
            state["last_schedule"] = schedule_line
        finally:
            state["last_checked_at"] = datetime.datetime.now().isoformat(timespec="seconds")
            self._save_state(state)

    def main(self):
        while self.running:
            run_minute = self._read_run_minute()
            wait_seconds = self._seconds_until_next_activation(run_minute)
            self.logger.info(
                "Next schedule check at minute %02d, waiting %s seconds",
                run_minute,
                wait_seconds,
            )

            wait_result = win32event.WaitForSingleObject(
                self.stop_event,
                wait_seconds * 1000,
            )
            if wait_result == win32event.WAIT_OBJECT_0:
                break

            try:
                self._run_due_exports()
            except Exception as exc:
                self.logger.exception("Export run failed: %s", exc)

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
