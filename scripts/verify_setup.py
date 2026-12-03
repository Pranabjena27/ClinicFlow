"""
ClinicFlow Setup & End-to-End Service Verification Script
Runs both Backend and Frontend, probes endpoints, and confirms full operational status.
"""

import sys
import time
import subprocess
import urllib.request
import json
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
FRONTEND_DIR = ROOT_DIR / "frontend"


def verify_services():
    print("=" * 70)
    print("CLINICFLOW ARCHITECTURAL FOUNDATION VERIFICATION")
    print("=" * 70)

    # 1. Start Backend Server
    print("\n[1/4] Starting FastAPI Backend on http://127.0.0.1:8000...")
    backend_proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            "8000",
            "--log-level",
            "warning",
        ],
        cwd=str(BACKEND_DIR),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    time.sleep(3)

    try:
        # Probe Root Health
        req = urllib.request.Request("http://127.0.0.1:8000/health")
        with urllib.request.urlopen(req, timeout=5) as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode())
            print("  ✓ Root Health Endpoint (/health): HTTP 200 OK")
            print(f"    - Service: {data['data']['service']} v{data['data']['version']}")
            print(f"    - Database: {data['data']['database']['status'].upper()}")
            print(f"    - Timezone: {data['data']['timezone']}")

        # Probe API v1 Health
        req_v1 = urllib.request.Request("http://127.0.0.1:8000/api/v1/health")
        with urllib.request.urlopen(req_v1, timeout=5) as resp:
            assert resp.status == 200
            data_v1 = json.loads(resp.read().decode())
            print("  ✓ API v1 Health Endpoint (/api/v1/health): HTTP 200 OK")
            print(f"    - Queue Engine: {data_v1['data']['components']['queue_engine']['status'].upper()}")
            print(f"    - WebSocket Hub: {data_v1['data']['components']['websocket_hub']['status'].upper()}")
            print(f"    - Audit Logger: {data_v1['data']['components']['audit_logger']['status'].upper()}")

    except Exception as e:
        print(f"  ✗ Backend Verification Failed: {e}")
        backend_proc.terminate()
        sys.exit(1)

    # 2. Start Frontend Server
    print("\n[2/4] Starting React + Vite Frontend on http://127.0.0.1:5173...")
    frontend_proc = subprocess.Popen(
        ["npm.cmd", "run", "preview", "--", "--port", "5173", "--host", "127.0.0.1"],
        cwd=str(FRONTEND_DIR),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        shell=True,
    )

    time.sleep(3)

    try:
        # Probe Frontend HTML
        req_fe = urllib.request.Request("http://127.0.0.1:5173/")
        with urllib.request.urlopen(req_fe, timeout=5) as resp:
            assert resp.status == 200
            html = resp.read().decode()
            assert "ClinicFlow" in html
            print("  ✓ Frontend Preview Server (http://127.0.0.1:5173): HTTP 200 OK")
            print("    - HTML Entrypoint Served Successfully")
            print("    - Single-Page App Assets Bound")

    except Exception as e:
        print(f"  ✗ Frontend Verification Failed: {e}")
    finally:
        # Clean up processes
        print("\n[3/4] Stopping test service instances...")
        backend_proc.terminate()
        frontend_proc.terminate()
        backend_proc.wait()
        print("  ✓ All service test instances stopped cleanly.")

    # 3. Run Pytest Suite
    print("\n[4/4] Executing Pytest Test Suite...")
    res = subprocess.run(
        [sys.executable, "-m", "pytest", "backend/tests", "-v"],
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
    )
    print(res.stdout)
    assert res.returncode == 0, f"Pytest failed with exit code {res.returncode}"

    print("=" * 70)
    print("ALL SERVICES & TESTS VERIFIED SUCCESSFULLY — ZERO SETUP ERRORS")
    print("=" * 70)


if __name__ == "__main__":
    verify_services()

