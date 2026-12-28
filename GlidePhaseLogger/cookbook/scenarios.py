"""Run reproducible operator recipes against the local logger (stdlib only).

Use from GlidePhaseLogger: python -m cookbook.scenarios all --json
Every scenario owns a temporary directory; injected failures are test fixtures,
not deployment settings. Never point these recipes at a live log directory.
"""
import argparse
import contextlib
import io
import json
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
from unittest.mock import patch

from glidephase_logger import ApplicationBoundary, Event, GlidePhaseLogger, LoggerConfiguration, Metric
from glidephase_logger.config import SafeArgumentParser, add_logging_arguments
from glidephase_logger.handlers import LineRotatingFileHandler

EVENTS = {"RECIPE-100": Event("Synthetic sample processed.", (Metric("count", "int", 0, 1000),)),
          "RECIPE-500": Event("Synthetic failure.")}
SECRET = "COOKBOOK_SYNTHETIC_PRIVATE_VALUE"
SCENARIOS = {}


def expect(condition, description):
    if not condition:
        raise AssertionError(description)


def scenario(name):
    def register(function):
        SCENARIOS[name] = function
        return function
    return register


def configure(directory, *options):
    parser = SafeArgumentParser(add_help=False)
    add_logging_arguments(parser)
    config = LoggerConfiguration.from_namespace(
        parser.parse_args(["--log-dir", str(directory), *options]))
    log = config.create(lambda **kw: GlidePhaseLogger("Recipe", events=EVENTS, **kw))
    return log, config


def normal_files(directory):
    return sorted(p for p in directory.glob("*.log") if not p.name.endswith("_recovery.log"))


def read_files(directory):
    return "".join(p.read_text(encoding="utf-8") for p in normal_files(directory))


def reject(function, description):
    try:
        function()
    except ValueError:
        return
    raise AssertionError(description)


class ZeroWriter(io.StringIO):
    def write(self, text):
        return 0


@scenario("development")
def development(root):
    directory = root / "logs"
    with contextlib.redirect_stderr(io.StringIO()) as output:
        log, config = configure(directory, "--log-profile", "DEVELOPMENT")
        with log:
            result = log.log_result("DEBUG", "RECIPE-100", count=7, exc=ValueError(SECRET))
            expect(result.primary_file and result.console, "DEBUG must reach both sinks")
        text = output.getvalue()
    expect(text == read_files(directory), "Both sinks must contain the same record")
    expect("DEBUG" in text and "count=7" in text and "exception=ValueError" in text,
           "Development shows allowed metrics and exception class")
    expect(SECRET not in text, "Raw exception text must not appear")
    return {"debug_delivered": True, "normal_files": len(normal_files(directory)),
            "safe_metric_and_exception_class": True, "raw_exception_present": False}


@scenario("standard")
def standard(root):
    directory = root / "logs"
    with contextlib.redirect_stderr(io.StringIO()) as output:
        log, _ = configure(directory, "--log-profile", "STANDARD")
        with log:
            expect(log.log_result("DEBUG", "RECIPE-100").disposition == "SUPPRESSED", "DEBUG must be suppressed")
            expect(log.info("RECIPE-100", count=7, exc=ValueError(SECRET)), "INFO must reach stderr")
        text = output.getvalue()
    expect(len(text.splitlines()) == 1 and "INFO" in text and "count=7" in text, "Standard INFO and numeric detail")
    expect("exception=" not in text and SECRET not in text, "No exception detail in STANDARD")
    expect(not directory.exists(), "Successful console-only run creates no log directory")
    return {"debug_suppressed": True, "stderr_records": 1, "log_directory_created": False}


@scenario("production")
def production(root):
    directory = root / "logs"
    with contextlib.redirect_stderr(io.StringIO()) as output:
        quiet, _ = configure(directory, "--log-profile", "PRODUCTION")
        expect(quiet.run(lambda: 0) == 0, "Quiet production exit")
        expect(directory.is_dir() and not normal_files(directory), "Quiet run must create no normal file")
        log, _ = configure(directory, "--log-profile", "PRODUCTION")
        expect(log.durability == "SYNC" and log.require_critical_persistence, "Required persistence defaults")
        with log:
            expect(log.log_result("ERROR", "RECIPE-500").disposition == "SUPPRESSED", "ERROR suppressed")
            result = log.log_result("CRITICAL", "RECIPE-100", count=7)
            expect(result.primary_file and result.console, "Critical delivered to both sinks")
            expect(log.get_health()["persistence_available"], "Primary file open before close")
        text = output.getvalue()
    expect(len(text.splitlines()) == 1 and "CRITICAL" in text and "count=" not in text, "Minimal critical only")
    expect(text == read_files(directory), "Critical record persisted")
    return {"quiet_normal_files": 0, "critical_files": len(normal_files(directory)),
            "durability": "SYNC", "critical_persistence_required": True}


@scenario("diskless")
def diskless(root):
    directory = root / "unused"
    with patch("glidephase_logger.logger.SecureDirectory") as storage, \
            patch("glidephase_logger.logger.RecoveryJournal") as journal:
        with contextlib.redirect_stderr(io.StringIO()) as output:
            log, _ = configure(directory, "--log-profile", "FATAL_ONLY")
            with log:
                for level in ("DEBUG", "INFO", "WARNING", "ERROR"):
                    expect(log.log_result(level, "RECIPE-100").disposition == "SUPPRESSED", "Lower level suppressed")
                expect(log.fatal("RECIPE-100", count=7), "Critical delivered")
                expect(log.recover() is None and not log.rotate(), "No recovery or rotation")
            expect(len(output.getvalue().splitlines()) == 1 and "count=" not in output.getvalue(),
                   "One MINIMAL record")
        with contextlib.redirect_stderr(ZeroWriter()), patch("glidephase_logger.logger.last_resort") as emergency:
            failed, _ = configure(directory, "--log-profile", "FATAL_ONLY")
            status = failed.run(lambda: (failed.fatal("RECIPE-500"), 0)[1])
            expect(status == 2 and failed.get_health()["critical_persistence_failed"], "Terminal failure surfaced")
            expect(failed.get_health()["dropped_records"] == 1, "Failed critical counted")
            emergency.assert_called_once()
        storage.assert_not_called()
        journal.assert_not_called()
    expect(not directory.exists(), "No storage even when stderr fails")
    return {"successful_critical_records": 1, "failed_run_exit": status,
            "storage_objects_constructed": 0, "log_directory_created": False}


@scenario("off")
def off(root):
    directory = root / "unused"
    with contextlib.redirect_stderr(io.StringIO()) as output:
        log, _ = configure(directory, "--log-profile", "STANDARD", "--log-level", "OFF")
        with log:
            expect(log.log_result("CRITICAL", "RECIPE-500").disposition == "SUPPRESSED", "OFF suppresses critical")
        expect(not output.getvalue() and not directory.exists(), "No configured diagnostic output or files")
    return {"critical_suppressed": True, "stderr_records": 0, "log_directory_created": False}


@scenario("temporary-verbosity")
def temporary_verbosity(root):
    with contextlib.redirect_stderr(io.StringIO()) as output:
        log, _ = configure(root / "logs", "--log-profile", "STANDARD")
        with log:
            expect(not log.debug("RECIPE-100"), "Initially suppressed")
            previous = (log.level, log.detail)
            try:
                log.set_level("DEBUG")
                log.set_detail("VERBOSE")
                expect(log.debug("RECIPE-100", count=7, exc=ValueError(SECRET)), "Temporary DEBUG event")
            finally:
                log.set_level(previous[0])
                log.set_detail(previous[1])
            expect(not log.debug("RECIPE-100"), "DEBUG suppressed after restoration")
            expect(log.info("RECIPE-100", count=8), "INFO still enabled")
        lines = output.getvalue().splitlines()
    expect(len(lines) == 2 and "exception=ValueError" in lines[0] and "exception=" not in lines[1],
           "Verbose window followed by standard detail")
    expect(SECRET not in "\n".join(lines), "Exception content sanitized")
    return {"temporary_debug_records": 1, "restored_level": log.level, "restored_detail": log.detail}


@scenario("rotation-retention")
def rotation(root):
    directory = root / "logs"
    prior, _ = configure(directory, "--log-destination", "FILE")
    with prior:
        expect(prior.info("RECIPE-100"), "Prior session written")
    prior_files = set(normal_files(directory))
    log, _ = configure(directory, "--log-destination", "FILE", "--log-max-lines", "2",
                       "--log-max-files", "2", "--log-max-bytes", "4096")
    with log:
        for i in range(7):
            expect(log.info("RECIPE-100", count=i), "Synthetic record written")
    paths = set(normal_files(directory))
    new = sorted(paths - prior_files)
    expect(prior_files <= paths and len(new) == 2, "Two new retained files; prior session untouched")
    expect(all(p.stat().st_size <= 4096 and len(p.read_text().splitlines()) <= 2 for p in new),
           "Retained files within configured limits")
    lines = [line for p in new for line in p.read_text().splitlines()]
    expect(len(lines) == 3 and all(f"count={i}" in lines[i-4] for i in range(4, 7)), "Newest three records retained")
    # Exercise the byte threshold independently with high max_lines.
    byte_dir = root / "bytes"
    log, _ = configure(byte_dir, "--log-destination", "FILE", "--log-max-lines", "10000",
                       "--log-max-files", "10", "--log-max-bytes", "4096")
    with log:
        for i in range(100):
            expect(log.info("RECIPE-100", count=i), "Byte rotation record written")
    files = normal_files(byte_dir)
    expect(1 < len(files) <= 10 and all(p.stat().st_size <= 4096 for p in files), "Byte cap drives rotation")
    expect(sum(len(p.read_text().splitlines()) for p in files) == 100, "All byte-threshold records retained")
    return {"line_rotation_retained_files": len(new), "line_rotation_retained_records": len(lines),
            "prior_session_preserved": True, "byte_rotation_files": len(files),
            "byte_rotation_records": 100, "byte_limit": 4096}


@scenario("destination-failure")
def destination_failure(root):
    directory = root / "unused"
    with contextlib.redirect_stdout(ZeroWriter()), contextlib.redirect_stderr(io.StringIO()) as err:
        log, _ = configure(directory, "--log-destination", "STDOUT")
        with log:
            result = log.log_result("INFO", "RECIPE-100")
            expect(result.accepted and result.fallback_console and result.disposition == "RECOVERED",
                   "Failed stdout recovered on stderr")
        health = log.get_health()
    expect("RECIPE-100" in err.getvalue() and not directory.exists(), "Safe fallback no storage")
    expect(health["delivery_failures"] == 1 and health["status"] == "DEGRADED", "Fallback alerted")
    # Separately exercise actual invalid file destination (not mock permissions).
    invalid = root / "not-a-directory"
    invalid.write_text("synthetic", encoding="utf-8")
    with contextlib.redirect_stderr(io.StringIO()), patch("glidephase_logger.logger.last_resort"):
        production_log, _ = configure(invalid, "--log-profile", "PRODUCTION")
        status = production_log.run(lambda: 0)
    expect(status == 2 and production_log.get_health()["critical_persistence_failed"],
           "Required file initialization failure changes successful exit")
    return {"stdout_disposition": result.disposition, "fallback_console": True,
            "delivery_failures": health["delivery_failures"], "invalid_file_destination_exit": status}


@scenario("recovery-after-failure")
def recovery(root):
    directory = root / "logs"
    with contextlib.redirect_stderr(io.StringIO()) as output:
        log, config = configure(directory, "--log-profile", "PRODUCTION")
        def application():
            raise RuntimeError(SECRET)
        with patch.object(LineRotatingFileHandler, "emit", side_effect=OSError(SECRET)):
            status = ApplicationBoundary(log, timestamp=config.timestamp).run(application)
        journal = log.recover()
        expect(journal is not None and journal.is_file(), "Recovered journal available after close")
        text = journal.read_text(encoding="utf-8")
        expect(status == 2 and "GP-5001" in text and "CRITICAL" in text, "Sanitized fatal persisted")
        expect(SECRET not in text + output.getvalue(), "No original exception/sink error")
    health = log.get_health()
    expect(health["recovered_records"] == 1 and health["recovery_available"], "Recovery health")
    return {"application_exit": status, "recovery_records": health["recovered_records"],
            "recovery_file_present": True, "raw_exception_present": False}


@scenario("monitor-health")
def monitor_health(root):
    with contextlib.redirect_stderr(io.StringIO()), patch("glidephase_logger.logger.last_resort"):
        log, _ = configure(root / "logs", "--log-profile", "PRODUCTION", "--log-destination", "FILE")
        log.open()
        with patch.object(LineRotatingFileHandler, "emit", side_effect=OSError(SECRET)), \
                patch("glidephase_logger.recovery.RecoveryJournal.store", return_value=(None, 0, 0, 0)):
            result = log.log_result("CRITICAL", "RECIPE-500")
            expect(not result.accepted and result.pending, "Required persistence unavailable")
            expect(log.get_health()["pending_records"] == 1, "Pending reported before close")
            clean = log.close()
        health = log.get_health()
        expect(not clean and health["shutdown_failed"] and health["critical_persistence_failed"], "Final failure reported")
        expect(health["pending_records"] == 0 and health["dropped_records"] == 1
               and health["shutdown_dropped_records"] == 1, "Exactly one final loss")
        log.close()
        expect(log.get_health()["dropped_records"] == 1, "Close does not count loss twice")
    return {"disposition": result.disposition, "close_ok": clean, "status": health["status"],
            "pending_records": health["pending_records"], "dropped_records": health["dropped_records"],
            "shutdown_dropped_records": health["shutdown_dropped_records"],
            "shutdown_failed": health["shutdown_failed"], "critical_persistence_failed": health["critical_persistence_failed"]}


@scenario("cli-configuration")
def cli_configuration(root):
    directory = root / "logs"
    reject(lambda: configure(directory, "--log-profile", "FATAL_ONLY", "--log-level", "DEBUG"),
           "FATAL_ONLY must reject conflicting level")
    reject(lambda: configure(directory, "--log-profile", "PRODUCTION", "--log-destination", "STDERR"),
           "Required persistence cannot use console only")
    reject(lambda: configure(directory, "--log-max-bytes", "100"), "Invalid byte limit must be rejected")
    with contextlib.redirect_stderr(io.StringIO()) as output:
        log, _ = configure(directory, "--log-profile", "PRODUCTION", "--log-destination", "STDERR",
                           "--no-log-require-critical-persistence")
        status = log.run(lambda: (log.fatal("RECIPE-500"), 7)[1])
        expect(status == 7 and "CRITICAL" in output.getvalue(), "Explicit opt-out preserves nonzero exit")
        expect(log.get_health()["disk_logging_allowed"] and not directory.exists(),
               "Console-only is not FATAL_ONLY; successful run creates no storage")
    return {"invalid_configurations_rejected": 3, "explicit_opt_out_exit": status,
            "disk_fallback_allowed": True}


@scenario("supervisor")
def supervisor(root):
    # A controlled sleeping child; not the deployed logger or a blocked filesystem.
    try:
        subprocess.run([sys.executable, "-c", "import time; time.sleep(5)"],
                       capture_output=True, timeout=0.25, check=True)
    except subprocess.TimeoutExpired:
        return {"child_timeout_detected": True, "fixture_timeout_seconds": 0.25}
    raise AssertionError("External supervisor must interrupt the controlled child")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=["all", "list", *SCENARIOS])
    parser.add_argument("--json", action="store_true", help="Machine-readable observed results")
    args = parser.parse_args()
    if args.scenario == "list":
        print("\n".join(SCENARIOS))
        return 0
    results = {}
    names = list(SCENARIOS) if args.scenario == "all" else [args.scenario]
    for name in names:
        try:
            with tempfile.TemporaryDirectory(prefix="logger-cookbook-") as directory:
                evidence = SCENARIOS[name](Path(directory))
            results[name] = {"status": "PASS", "evidence": evidence}
        except Exception as exc:
            # Avoid exposing host paths or raw sink exceptions; assertions are trusted
            # fixture messages, and unexpected exceptions only report their class.
            explanation = str(exc) if type(exc) is AssertionError else type(exc).__name__
            results[name] = {"status": "FAIL", "reason": explanation}
    passed = sum(result["status"] == "PASS" for result in results.values())
    if args.json:
        print(json.dumps({"platform": platform.system(), "python": platform.python_version(),
                          "passed": passed, "total": len(results), "scenarios": results}, indent=2))
    else:
        for name, result in results.items():
            print(f"{result['status']:4}  {name}: {json.dumps(result.get('evidence', result.get('reason')))}")
        print(f"{passed}/{len(results)} scenarios passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
