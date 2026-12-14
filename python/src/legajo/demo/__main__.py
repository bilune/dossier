"""`make demo`: starts the services on a fresh demo database, runs four narrated cases through the
public API against the source simulator, prints where to look and stops everything it started."""

import contextlib
import json
import os
import signal
import socket
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx
import psycopg
from psycopg.conninfo import conninfo_to_dict

from legajo.common.settings import database_url_from_pg_env

ROOT = Path(__file__).resolve().parents[4]
FIXTURES = ROOT / "fixtures" / "synthetic"
OUT = ROOT / "tmp" / "demo"
WEB_PID = OUT / "web.pid"
DATABASE = "legajo_demo"
WEB_PORT = 3010
WEB = f"http://localhost:{WEB_PORT}"
SIM = "http://localhost:8090"
DOCPIPE = "http://localhost:8091"
GRAFANA = "http://localhost:3001"
COLLECTOR = "http://localhost:4318"
# The first re-check after a source outage comes this many seconds later instead of 15 minutes.
RECHECK_SECONDS = "3"
CASE_TIMEOUT = 120.0
STARTUP_TIMEOUT = 120.0
STOP_TIMEOUT = 15.0
POLL_SECONDS = 0.5
AUTO_APPROVE = "pol_ar_auto_approve"
SETTLED = ("approved", "rejected", "needs_review", "pending_rfi")
UV = ["uv", "run", "--quiet", "--locked"]


class DemoError(Exception):
    pass


@dataclass(frozen=True)
class Case:
    """A company of the synthetic dataset with its applicant, declared owners and documents."""

    company: str
    applicant: dict[str, str]
    owners: list[dict[str, str]]
    documents: list[str]
    inject: list[dict[str, Any]]


def label(document: str) -> dict[str, Any]:
    return json.loads((FIXTURES / "labels" / f"{document}.json").read_text())


def load_case(scenario: str) -> Case:
    manifest = json.loads((FIXTURES / "manifest.json").read_text())
    found = next(s for s in manifest["scenarios"] if s["name"] == scenario)
    dni = label(f"dni-{found['applicant_dni']}")
    holders = label(f"{found['company']}-registro")["holders"]
    return Case(
        company=found["company"],
        applicant={"dni": dni["document_number"], "name": f"{dni['first_name']} {dni['last_name']}"},
        owners=[{"name": h["name"], "dni": h["id"]} for h in holders if h["id_type"] == "dni"],
        documents=found["documents"],
        inject=found["inject"],
    )


def say(text: str = "") -> None:
    print(text, flush=True)


def environment() -> dict[str, str]:
    url = database_url_from_pg_env(DATABASE)
    pg = conninfo_to_dict(url)
    # Active Record prefers PRIMARY_DATABASE_URL to DATABASE_URL: an inherited one would point the
    # drop at another database.
    inherited = {k: v for k, v in os.environ.items() if k != "PRIMARY_DATABASE_URL"}
    return {
        **inherited,
        "RAILS_ENV": "development",
        "DATABASE_URL": f"postgres://{pg['user']}:{pg['password']}@{pg['host']}:{pg['port']}/{DATABASE}",
        # With DATABASE_URL set Rails leaves the test database alone; this makes it explicit.
        "SKIP_TEST_DATABASE": "true",
        "LEGAJO_DATABASE_URL": url,
        "LEGAJO_ARCA_CREDENTIALS_DIR": str(ROOT / ".local" / "arca"),
        "LEGAJO_RECHECK_BASE_SECONDS": RECHECK_SECONDS,
        # The synthetic documents are valid on the dataset's date, not on any day the demo runs.
        "LEGAJO_REFERENCE_DATE": json.loads((FIXTURES / "manifest.json").read_text())["as_of"],
        "LEGAJO_SIM_URL": SIM,
        "LEGAJO_DOCPIPE_URL": DOCPIPE,
        "LEGAJO_LLM_MODE": "fake",
        "OTEL_EXPORTER_OTLP_ENDPOINT": os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT") or COLLECTOR,
    }


def listening(port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(0.5)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def preflight() -> None:
    stack = {int(os.environ.get("PGPORT", "5433")): "Postgres", 4318: "the collector", 3001: "Grafana"}
    for port, what in stack.items():
        if not listening(port):
            raise DemoError(f"{what} is not answering on :{port}; start the local stack with `make up`")
    for port in (8090, 8091, WEB_PORT):
        if listening(port):
            raise DemoError(f"port {port} is busy; stop the simulator, pipeline or web app running there")


def run(command: list[str], cwd: Path, env: dict[str, str]) -> str:
    # Commands are fixed in this module; nothing comes from outside.
    done = subprocess.run(command, cwd=cwd, env=env, capture_output=True, text=True, check=False)  # noqa: S603
    if done.returncode != 0:
        raise DemoError(f"`{' '.join(command)}` failed:\n{done.stdout}{done.stderr}")
    return done.stdout


def wait_until(condition: Callable[[], bool], seconds: float, message: str) -> None:
    deadline = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > deadline:
            raise DemoError(message)
        time.sleep(POLL_SECONDS)


def answers(url: str) -> bool:
    try:
        return httpx.get(url, timeout=1).status_code == 200
    except httpx.HTTPError:
        return False


@contextmanager
def services(env: dict[str, str]) -> Generator[None]:
    """Starts each service in its own process group, logging to tmp/demo, and stops them all on the
    way out, whatever happened."""
    web, python = ROOT / "apps" / "web", ROOT / "python"
    commands: dict[str, tuple[list[str], Path, str | None]] = {
        "simulator": ([*UV, "legajo-sim"], python, f"{SIM}/openapi.json"),
        "pipeline": ([*UV, "legajo-docpipe"], python, f"{DOCPIPE}/health"),
        "worker": ([*UV, "legajo-worker"], python, None),
        "jobs": (["bin/jobs"], web, None),
        "web": (["bin/rails", "server", "-p", str(WEB_PORT), "-P", str(WEB_PID)], web, f"{WEB}/up"),
    }
    # A run killed before cleanup leaves the pid file behind, and Rails refuses to start over it.
    WEB_PID.unlink(missing_ok=True)
    started: list[subprocess.Popen[bytes]] = []
    try:
        for name, (command, cwd, _) in commands.items():
            with (OUT / f"{name}.log").open("wb") as log:
                started.append(
                    subprocess.Popen(  # noqa: S603
                        command,
                        cwd=cwd,
                        env=env,
                        stdout=log,
                        stderr=subprocess.STDOUT,
                        start_new_session=True,
                    )
                )
        for name, (_, _, ready) in commands.items():
            if ready:
                wait_until(
                    lambda url=ready: answers(url),
                    STARTUP_TIMEOUT,
                    f"{name} did not start; see tmp/demo/{name}.log",
                )
        yield
    finally:
        for process in reversed(started):
            stop(process)


def stop(process: subprocess.Popen[bytes]) -> None:
    """Stops the whole process group, which outlives its leader when a `uv run` wrapper exits before
    the service it started."""
    signal_group(process.pid, signal.SIGTERM)
    deadline = time.monotonic() + STOP_TIMEOUT
    while group_alive(process.pid) and time.monotonic() < deadline:
        process.poll()
        time.sleep(0.1)
    signal_group(process.pid, signal.SIGKILL)
    process.wait()


# macOS answers EPERM for a group left with zombies only.
GONE = (ProcessLookupError, PermissionError)


def signal_group(group: int, signum: signal.Signals) -> None:
    with contextlib.suppress(*GONE):
        os.killpg(group, signum)


def group_alive(group: int) -> bool:
    try:
        os.killpg(group, 0)
    except GONE:
        return False
    return True


class Api:
    def __init__(self, key: str) -> None:
        self.http = httpx.Client(base_url=f"{WEB}/v1", headers={"apiKey": key}, timeout=30)

    def call(self, method: str, path: str, **kwargs: Any) -> Any:
        response = self.http.request(method, path, **kwargs)
        if response.status_code >= 400:
            raise DemoError(f"{method} {path} answered {response.status_code}: {response.text}")
        return response.json() if "json" in response.headers.get("content-type", "") else response.text

    def create(self, case: Case, policy_id: str | None) -> str:
        body: dict[str, Any] = {
            "country_code": "ar",
            "tax_id": case.company,
            "applicant": case.applicant,
            "identity_verification": {"result": "match", "dni": case.applicant["dni"]},
            "bank_account": {"titular_cuit": case.company, "result": "match"},
            "declared_beneficial_owners": case.owners,
            "policy_id": policy_id,
        }
        return self.call("POST", "/submissions", json=body)["id"]

    def upload(self, submission: str, document: str) -> str:
        return self.call(
            "POST",
            f"/submissions/{submission}/documents",
            params={"document_type": label(document)["document_type"]},
            content=(FIXTURES / "documents" / f"{document}.pdf").read_bytes(),
            headers={"Content-Type": "application/pdf"},
        )["id"]

    def submission(self, submission: str) -> dict[str, Any]:
        return self.call("GET", f"/submissions/{submission}")

    def checks(self, submission: str) -> list[dict[str, Any]]:
        return self.call("GET", f"/submissions/{submission}/checks")["data"]

    def check(self, submission: str, code: str) -> dict[str, Any]:
        return next(c for c in self.checks(submission) if c["code"] == code)

    def history(self, submission: str) -> list[dict[str, Any]]:
        return self.call("GET", f"/submissions/{submission}/history")["data"]

    def wait_for(self, submission: str, statuses: tuple[str, ...]) -> str:
        deadline = time.monotonic() + CASE_TIMEOUT
        while (status := self.submission(submission)["status"]) not in statuses:
            if time.monotonic() > deadline:
                raise DemoError(f"{submission} stayed {status}; expected {' or '.join(statuses)}")
            time.sleep(POLL_SECONDS)
        return status


@dataclass(frozen=True)
class Outcome:
    title: str
    expected: str
    submission: str
    status: str
    trace: str | None


class Demo:
    def __init__(self, api: Api, env: dict[str, str]) -> None:
        self.api, self.env = api, env
        self.outcomes: list[Outcome] = []

    def begin(self, title: str, story: str) -> float:
        say()
        say(f"{len(self.outcomes) + 1}. {title}")
        say(f"   {story}")
        return time.monotonic()

    def step(self, text: str) -> None:
        say(f"   - {text}")

    def submit(self, case: Case, documents: list[str], policy_id: str | None = AUTO_APPROVE) -> str:
        submission = self.api.create(case, policy_id)
        for document in documents:
            self.api.upload(submission, document)
        self.api.call("POST", f"/submissions/{submission}/run")
        self.step(
            f"{submission}: {len(documents)} documents, run started under {policy_id or 'the default policy'}"
        )
        return submission

    def finish(self, title: str, expected: str, started: float, submission: str) -> None:
        status = self.api.submission(submission)["status"]
        changes = [e["status"] for e in self.api.history(submission) if e["type"] == "status_changed"]
        outcomes = Counter(c.get("outcome") or "running" for c in self.api.checks(submission))
        self.step("statuses: " + " -> ".join(["pending", *changes]))
        self.step("checks: " + ", ".join(f"{n} {outcome}" for outcome, n in sorted(outcomes.items())))
        verdict = "as expected" if status == expected else f"EXPECTED {expected.upper()}"
        say(f"   Result: {status.upper()} in {time.monotonic() - started:.0f} s ({verdict})")
        self.outcomes.append(Outcome(title, expected, submission, status, trace_id(self.env, submission)))

    def happy_path(self, case: Case) -> None:
        title = "Happy path with auto-approve on"
        started = self.begin(
            title, f"A complete SRL case under {AUTO_APPROVE}: every check passes, no reviewer needed."
        )
        submission = self.submit(case, case.documents)
        self.api.wait_for(submission, SETTLED)
        self.finish(title, "approved", started, submission)

    def outage(self, case: Case) -> None:
        title = "ARCA constancia outage that recovers"
        started = self.begin(
            title,
            "The simulator fails ARCA's constancia service; the check turns unverified, a timer re-checks it "
            "and the case moves on once ARCA answers.",
        )
        # Down until the check has failed, so the worker's health probes cannot use up the outage.
        outages = [{"service": i["service"], "failure": i["failure"]} for i in case.inject]
        for outage in outages:
            httpx.post(f"{SIM}/_control/inject", json=outage).raise_for_status()
            self.step(f"simulator: {outage['service']} {outage['failure']}")
        submission = self.submit(case, case.documents)
        wait_until(
            lambda: self.api.check(submission, "business_existence").get("outcome") == "unverified",
            CASE_TIMEOUT,
            "business_existence never turned unverified",
        )
        check = self.api.check(submission, "business_existence")
        self.step(f"business_existence unverified ({check.get('reason_code')}), re-check scheduled")
        self.step(f"the case waits in {self.api.wait_for(submission, SETTLED)} while ARCA is down")
        for outage in outages:
            httpx.post(f"{SIM}/_control/clear", json={"service": outage["service"]}).raise_for_status()
        self.step("simulator: ARCA answers again")
        self.api.wait_for(submission, ("approved", "rejected"))
        check = self.api.check(submission, "business_existence")
        self.step(f"attempt {check['attempt']} reached ARCA: business_existence {check['outcome']}")
        self.finish(title, "approved", started, submission)

    def human_review(self, case: Case) -> None:
        title = "Routed to human review, decided by an analyst"
        started = self.begin(title, "The same company under the default policy, where auto-approve is off.")
        submission = self.submit(case, case.documents, policy_id=None)
        self.api.wait_for(submission, SETTLED)
        decision = next(e for e in reversed(self.api.history(submission)) if e["type"] == "decision")
        self.step(f"{decision['outcome']}: {', '.join(decision.get('blockers') or ['auto-approve is off'])}")
        reason = "Registry entries and powers checked against the documents"
        self.api.call(
            "PUT",
            f"/submissions/{submission}/status",
            json={"status": "approved", "reason": reason, "reviewer": "Demo analyst"},
        )
        self.step(f'Demo analyst approved it: "{reason}"')
        self.finish(title, "approved", started, submission)

    def rfi_loop(self, case: Case) -> None:
        title = "Request for information answered by the applicant"
        missing = next(d for d in case.documents if d.endswith("-acta"))
        started = self.begin(
            title, "The acta naming the officers is missing, so the rules ask the applicant for it."
        )
        submission = self.submit(case, [d for d in case.documents if d != missing])
        self.api.wait_for(submission, SETTLED)
        rfi = self.api.submission(submission)["rfi"]
        if rfi is None:
            raise DemoError(f"{submission} settled without a request for information")
        self.step(f"pending_rfi: {', '.join(item['code'] for item in rfi['items'])}")
        document = self.api.upload(submission, missing)
        self.api.call("POST", f"/submissions/{submission}/rfi_responses", json={"document_ids": [document]})
        self.step("the applicant uploaded the acta and answered; the case resumed")
        self.api.wait_for(submission, ("approved", "rejected", "needs_review"))
        self.finish(title, "approved", started, submission)


def trace_id(env: dict[str, str], submission: str) -> str | None:
    with psycopg.connect(env["LEGAJO_DATABASE_URL"]) as conn:
        row = conn.execute(
            "SELECT trace_context->>'traceparent' FROM submissions WHERE id = %s::uuid",
            (submission.removeprefix("sub_"),),
        ).fetchone()
    return row[0].split("-")[1] if row and row[0] else None


def trace_url(trace: str) -> str:
    query = {
        "refId": "A",
        "datasource": {"type": "tempo", "uid": "tempo"},
        "queryType": "traceql",
        "query": trace,
    }
    left = {"datasource": "tempo", "queries": [query], "range": {"from": "now-1h", "to": "now"}}
    return f"{GRAFANA}/explore?left={quote(json.dumps(left, separators=(',', ':')))}"


def prepare(env: dict[str, str]) -> str:
    """A fresh demo database and a new API key, so every run starts from the same state."""
    web = ROOT / "apps" / "web"
    run(["bin/rails", "db:drop", "db:create", "db:schema:load"], web, env)
    run([*UV, "python", "-m", "legajo.connectors.ar_arca"], ROOT / "python", env)
    return run(["bin/rails", "demo:api_key"], web, env).strip().splitlines()[-1]


def summary(api: Api, outcomes: list[Outcome], key: str, seconds: float) -> None:
    say()
    say(f"Summary ({seconds:.0f} s)")
    for number, outcome in enumerate(outcomes, 1):
        mark = "ok" if outcome.status == outcome.expected else "UNEXPECTED"
        say(f"  {number}. {outcome.title}: {outcome.status} [{mark}]")
    say()
    say("Where to look")
    say(f"  Review console  {WEB}/console (sign in with the API key {key} and any name)")
    say(f"  Dashboards      {GRAFANA}/dashboards/f/legajo/")
    for number, outcome in enumerate(outcomes, 1):
        report = OUT / f"report-{number}.html"
        report.write_text(api.call("GET", f"/submissions/{outcome.submission}/report"))
        say(f"  {number}. report    {report.relative_to(ROOT)}")
        if outcome.trace:
            say(f"     trace     {trace_url(outcome.trace)}")


def interrupt(_signum: int, _frame: object) -> None:
    raise KeyboardInterrupt


def main() -> None:
    # A terminated run cleans up like an interrupted one.
    signal.signal(signal.SIGTERM, interrupt)
    outcomes = demo()
    say("Services stopped.")
    if any(o.status != o.expected for o in outcomes):
        sys.exit(1)


def demo() -> list[Outcome]:
    OUT.mkdir(parents=True, exist_ok=True)
    env = environment()
    began = time.monotonic()
    try:
        preflight()
        say("legajo demo: four cases against the simulated sources")
        say(f"Preparing a fresh {DATABASE} database and starting the services (logs in tmp/demo/)")
        key = prepare(env)
        with services(env):
            run([*UV, "legajo-mirrors"], ROOT / "python", env)
            httpx.post(f"{SIM}/_control/reset").raise_for_status()
            say(f"Ready after {time.monotonic() - began:.0f} s: mirrors loaded, web app on {WEB}")
            api = Api(key)
            cases = Demo(api, env)
            complete = load_case("pampa_sur_complete")
            # ARCA answers are reused for 24 hours, so the outage runs before anything looks the
            # company up; afterwards every case reuses that answer.
            cases.outage(load_case("arca_outage_recovers"))
            cases.happy_path(complete)
            cases.human_review(complete)
            cases.rfi_loop(complete)
            summary(api, cases.outcomes, key, time.monotonic() - began)
            if sys.stdin.isatty():
                input("\nThe services stay up while you look around; press Enter to stop them. ")
            return cases.outcomes
    except DemoError as error:
        say(f"\nDemo failed: {error}")
        sys.exit(1)
    except KeyboardInterrupt:
        say("\nInterrupted.")
        sys.exit(130)


if __name__ == "__main__":
    main()
