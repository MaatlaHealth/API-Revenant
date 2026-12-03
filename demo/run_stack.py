"""Keep the demonstration services running on this machine, for work on the frontend.

GravePay and NovaPay are FICTIONAL services created for this demonstration.

Starts the NovaPay simulator and the API Revenant backend on fixed local ports
with a temporary SQLite database, and leaves them running until interrupted.
With ``--seed`` it also sets the demonstration project up through the public
management API and runs the unchanged GravePay client once through the runtime,
so that every screen has real data to show.

    python demo/run_stack.py --seed

The admin token is taken from REVENANT_ADMIN_TOKEN if it is set; otherwise one
is generated for this run and printed once. Nothing here is for production.
"""

from __future__ import annotations

import argparse
import base64
import os
import secrets
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

from revenant.demo_setup import set_up

ROOT = Path(__file__).resolve().parent.parent
CLIENT = ROOT / "demo" / "legacy-client" / "gravepay_client.py"
LEGACY_KEY = "legacy-demo-key"            # fictional
NOVAPAY_TOKEN = "replacement-demo-token"  # fictional  # noqa: S105


def wait_for(url: str, process: subprocess.Popen[bytes], seconds: float = 90) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise SystemExit(f"a service stopped while starting (exit {process.returncode})")
        try:
            if httpx.get(url, timeout=2).status_code < 500:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.2)
    raise SystemExit(f"timed out waiting for {url}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seed", action="store_true",
                        help="set the demonstration project up and run the client once")
    parser.add_argument("--backend-port", type=int, default=8000)
    parser.add_argument("--simulator-port", type=int, default=8101)
    parser.add_argument("--frontend-origin", default="http://localhost:3000")
    args = parser.parse_args()

    work = Path(tempfile.mkdtemp(prefix="revenant-stack-"))
    upstream = f"http://127.0.0.1:{args.simulator_port}"
    backend = f"http://127.0.0.1:{args.backend_port}"
    given = os.environ.get("REVENANT_ADMIN_TOKEN")
    admin_token = given or secrets.token_urlsafe(32)
    env = {
        **os.environ,
        "REVENANT_ENV": "demo",
        "DATABASE_URL": f"sqlite:///{(work / 'stack.db').as_posix()}",
        "REVENANT_SECRET_KEY": base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(),
        "REVENANT_ADMIN_TOKEN": admin_token,
        "REVENANT_ALLOW_PRIVATE_UPSTREAMS": "true",
        "REVENANT_UPSTREAM_ALLOWED_PORTS": str(args.simulator_port),
        "REVENANT_PUBLIC_HOSTS": "127.0.0.1,localhost",
        "REVENANT_CORS_ORIGINS": args.frontend_origin,
        "REVENANT_LOG_LEVEL": "WARNING",
        "NOVAPAY_TOKEN": NOVAPAY_TOKEN,
        "NO_PROXY": "127.0.0.1,localhost",
    }
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"],  # noqa: S603
                   cwd=ROOT / "backend", env=env, check=True, capture_output=True)
    services = [
        subprocess.Popen([sys.executable, "-m", "uvicorn", "app:app", "--host", "127.0.0.1",  # noqa: S603
                          "--port", str(args.simulator_port), "--log-level", "warning"],
                         cwd=ROOT / "demo" / "novapay" / "simulator", env=env),
        subprocess.Popen([sys.executable, "-m", "uvicorn", "revenant.main:app", "--host",  # noqa: S603
                          "127.0.0.1", "--port", str(args.backend_port), "--workers", "1",
                          "--no-access-log", "--log-level", "warning"],
                         cwd=ROOT / "backend", env=env),
    ]
    try:
        wait_for(f"{upstream}/__sandbox/default/state", services[0])
        wait_for(f"{backend}/readyz", services[1])
        if args.seed:
            with httpx.Client(base_url=backend, timeout=120,
                              headers={"Authorization": f"Bearer {admin_token}"}) as api:
                runtime = set_up(api, upstream=upstream, legacy_key=LEGACY_KEY,
                                 replacement_token=NOVAPAY_TOKEN, legacy_hosts=[],
                                 say=lambda line: print(f"  {line}", flush=True))
            client_env = {**os.environ, "GRAVEPAY_API_KEY": LEGACY_KEY,
                          "GRAVEPAY_BASE_URL": f"{backend}{runtime['path_entry'].rstrip('/')}",
                          "NO_PROXY": "127.0.0.1,localhost"}
            status = subprocess.run([sys.executable, str(CLIENT)], env=client_env,  # noqa: S603
                                    capture_output=True, timeout=120).returncode
            print(f"  unchanged legacy client through the runtime: exit status {status}",
                  flush=True)
        print(f"backend    {backend}  (API documentation at /api/v1/docs)")
        print(f"simulator  {upstream}  (fictional NovaPay)")
        if not given:
            # Generated for this run only, on this machine, for a temporary database.
            print(f"admin token for this run: {admin_token}")
        print("ready - press Ctrl+C to stop", flush=True)
        while all(process.poll() is None for process in services):
            time.sleep(0.5)
        return 1
    except KeyboardInterrupt:
        return 0
    finally:
        for process in services:
            process.terminate()
        for process in services:
            try:
                process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                process.kill()


if __name__ == "__main__":
    sys.exit(main())
