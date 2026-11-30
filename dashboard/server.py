#!/usr/bin/env python3
import json, os, re, subprocess, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parent.parent
INCIDENT_DIR = ROOT / "scripts" / "member2_incidents"
RUNTIME_DIR = ROOT / "dashboard" / "runtime"
RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
STATUS_FILE = RUNTIME_DIR / "demo_status.json"
LOG_FILE = RUNTIME_DIR / "demo.log"
SERVICE = os.environ.get("SERVICE", "autotops-demo")
NAMESPACE = os.environ.get("NAMESPACE", "default")
DEMO_LOCK = threading.Lock()

def run_cmd(args, timeout=10):
    try:
        p = subprocess.run(args, cwd=ROOT, text=True, capture_output=True, timeout=timeout)
        return {"ok": p.returncode == 0, "stdout": p.stdout.strip(), "stderr": p.stderr.strip(), "code": p.returncode}
    except Exception as e:
        return {"ok": False, "stdout": "", "stderr": str(e), "code": -1}

def set_status(state, demo="", message=""):
    STATUS_FILE.write_text(json.dumps({"state": state, "demo": demo, "message": message,
                                       "updated_at": time.strftime("%Y-%m-%d %H:%M:%S")}, indent=2))

def get_status():
    if STATUS_FILE.exists():
        try: return json.loads(STATUS_FILE.read_text())
        except Exception: pass
    return {"state": "idle", "demo": "", "message": "Ready"}

def run_demo(kind):
    # Atomically reserve the single demo slot before starting the worker.
    with DEMO_LOCK:
        if get_status().get("state") == "running":
            return False
        set_status("running", kind, "Running " + kind + " failure demo...")

    def worker():
        with LOG_FILE.open("w") as log:
            try:
                p = subprocess.Popen(["bash", "scripts/member2_demo.sh", kind], cwd=ROOT,
                                     stdout=log, stderr=subprocess.STDOUT, text=True)
                code = p.wait()
                set_status("success" if code == 0 else "error", kind,
                           "Demo completed successfully." if code == 0 else "Demo exited with code " + str(code) + ".")
            except Exception as e:
                log.write("\nDashboard error: " + str(e) + "\n")
                set_status("error", kind, str(e))
    threading.Thread(target=worker, daemon=True).start()
    return True

def kubectl_json(args):
    r = run_cmd(["kubectl", "-n", NAMESPACE] + args)
    if not r["ok"]: return None, r["stderr"] or "kubectl failed"
    try: return json.loads(r["stdout"]), ""
    except Exception as e: return None, str(e)

def cluster_status():
    pods, err = kubectl_json(["get", "pods", "-l", "app=" + SERVICE, "-o", "json"])
    if pods is None: return {"available": False, "error": err, "pods": [], "trigger_available": False}
    result = []
    trigger_available = False
    for p in pods.get("items", []):
        metadata = p.get("metadata", {})
        pod_status = p.get("status", {})
        statuses = pod_status.get("containerStatuses") or [{}]
        cs = statuses[0]
        waiting = cs.get("state", {}).get("waiting") or {}
        terminated = cs.get("state", {}).get("terminated") or {}
        last = cs.get("lastState", {}).get("terminated") or {}
        terminating = bool(metadata.get("deletionTimestamp"))
        # Require every application container to be running and ready.
        containers_ready = bool(statuses) and all(
            item.get("ready", False) and bool(item.get("state", {}).get("running"))
            for item in statuses
        )
        eligible = (
            not terminating
            and pod_status.get("phase") == "Running"
            and containers_ready
        )
        trigger_available = trigger_available or eligible
        result.append({"name": metadata.get("name", ""), "phase": pod_status.get("phase", "Unknown"),
                       "ready": cs.get("ready", False), "restarts": cs.get("restartCount", 0),
                       "waiting_reason": waiting.get("reason", ""), "terminated_reason": terminated.get("reason", ""),
                       "last_reason": last.get("reason", ""), "last_exit": last.get("exitCode"),
                       "terminating": terminating, "trigger_available": eligible})
    dep, _ = kubectl_json(["get", "deployment", SERVICE, "-o", "json"])
    return {"available": True, "pods": result, "trigger_available": trigger_available,
            "deployment": {"ready": (dep or {}).get("status", {}).get("readyReplicas", 0),
                           "desired": (dep or {}).get("spec", {}).get("replicas", 0)}}


def demo_preflight():
    cluster = cluster_status()
    if not cluster.get("available"):
        return False, "Kubernetes is unavailable. Connect to the cluster before triggering an incident."
    if not cluster.get("pods"):
        return False, "No pods available for this application. Start or restore the application before triggering an incident."
    if not cluster.get("trigger_available"):
        return False, "No running pods available to trigger an incident. Wait for a pod to become Running, then try again."
    return True, ""

def read_json_file(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def incident_analysis(incident_id):
    # Incident IDs are generated by the Watcher (for example, INC-055).
    # Validate before constructing paths to prevent path traversal.
    if not re.fullmatch(r"INC-[A-Za-z0-9_-]+", incident_id or ""):
        return None

    analysis = read_json_file(INCIDENT_DIR / "analysis" / (incident_id + ".json"))
    lifecycle = read_json_file(INCIDENT_DIR / "lifecycle" / (incident_id + ".json"))
    if analysis is None and lifecycle is None:
        return None
    return {"incident_id": incident_id, "analysis": analysis, "lifecycle": lifecycle}


def incidents():
    items = []
    INCIDENT_DIR.mkdir(parents=True, exist_ok=True)
    for path in sorted(INCIDENT_DIR.glob("INC-*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:10]:
        try:
            x = json.loads(path.read_text()); e = x.get("evidence", {}); pod = e.get("pod_status", {})
            ctr = (pod.get("containers") or [{}])[0]
            incident_id = x.get("incident_id")
            saved = incident_analysis(incident_id)
            analysis = (saved or {}).get("analysis") or {}
            lifecycle = (saved or {}).get("lifecycle") or {}
            items.append({"incident_id": incident_id, "failure_type": x.get("failure_type"),
                          "severity": x.get("severity"), "status": x.get("status"), "detected_at": x.get("detected_at"),
                          "pod": pod.get("name"), "restarts": ctr.get("restart_count"),
                          "reason": ctr.get("waiting_reason") or ctr.get("last_terminated_reason"),
                          "exit_code": ctr.get("last_exit_code"),
                          "ai_status": analysis.get("status"),
                          "lifecycle_status": lifecycle.get("current_status"),
                          "analysis_available": (saved or {}).get("analysis") is not None})
        except Exception: pass
    return items

def log_tail():
    if not LOG_FILE.exists(): return ""
    return "\n".join(LOG_FILE.read_text(errors="replace").splitlines()[-80:])

class Handler(BaseHTTPRequestHandler):
    def proxy_local(self, method, path):
        backend = os.environ.get("AUTOTOPS_LOCAL_BACKEND_URL", "").rstrip("/")
        token = os.environ.get("AUTOTOPS_LOCAL_BACKEND_TOKEN", "")

        if not backend or len(token) < 32:
            return self.send_json({"ok": False, "message": "Local backend is not configured."}, 503)

        if method == "GET":
            allowed = (
                path in ("/api/status", "/api/health")
                or re.fullmatch(r"/api/incidents/INC-[A-Za-z0-9_-]+", path)
            )
        else:
            allowed = path in ("/api/demo/crash", "/api/demo/oom")

        if not allowed:
            return self.send_json({"ok": False, "message": "Route not allowed."}, 404)

        body = b""
        if method == "POST":
            length = int(self.headers.get("Content-Length", "0"))
            if length > 1024 * 1024:
                return self.send_json({"ok": False, "message": "Request too large."}, 413)
            body = self.rfile.read(length) if length else b""

        request = Request(
            backend + path,
            data=body if method == "POST" else None,
            headers={
                "Authorization": "Bearer " + token,
                "Content-Type": "application/json",
            },
            method=method,
        )

        try:
            with urlopen(request, timeout=150) as response:
                result = response.read()
                self.send_response(response.status)
                self.send_header("Content-Type", response.headers.get("Content-Type", "application/json"))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(result)))
                self.end_headers()
                self.wfile.write(result)
        except HTTPError as error:
            result = error.read()
            self.send_response(error.code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(result)))
            self.end_headers()
            self.wfile.write(result)
        except (URLError, TimeoutError) as error:
            return self.send_json({
                "ok": False,
                "message": "Local AutoTops backend is unreachable.",
                "detail": str(error),
            }, 502)

    def send_json(self, data, code=200):
        body = json.dumps(data).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def serve_file(self, path, content_type):
        if not path.exists(): self.send_error(404); return
        body = path.read_bytes(); self.send_response(200); self.send_header("Content-Type", content_type)
        # Prevent browsers from serving stale dashboard JavaScript after an update.
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Pragma", "no-cache")
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        path = urlparse(self.path).path
        if path.startswith("/api/") and os.environ.get("AUTOTOPS_LOCAL_BACKEND_URL"):
            return self.proxy_local("GET", path)
        if path == "/": return self.serve_file(ROOT/"dashboard"/"index.html", "text/html; charset=utf-8")
        if path == "/dashboard.css": return self.serve_file(ROOT/"dashboard"/"dashboard.css", "text/css; charset=utf-8")
        if path == "/dashboard.js": return self.serve_file(ROOT/"dashboard"/"dashboard.js", "application/javascript; charset=utf-8")
        if path == "/api/status":
            return self.send_json({"service": SERVICE, "namespace": NAMESPACE, "cluster": cluster_status(),
                                   "incidents": incidents(), "demo": get_status(), "log": log_tail()})
        if path.startswith("/api/incidents/"):
            incident_id = path.rsplit("/", 1)[-1]
            result = incident_analysis(incident_id)
            if result is None:
                return self.send_json({"ok": False, "message": "No AI analysis or lifecycle record found for this incident."}, 404)
            return self.send_json(result)
        if path == "/api/health": return self.send_json({"ok": True, "service": SERVICE})
        self.send_error(404)
    def do_POST(self):
        path = urlparse(self.path).path
        if path.startswith("/api/") and os.environ.get("AUTOTOPS_LOCAL_BACKEND_URL"):
            return self.proxy_local("POST", path)
        if path in ("/api/demo/crash", "/api/demo/oom"):
            kind = "crash" if path.endswith("crash") else "oom"
            allowed, message = demo_preflight()
            if not allowed:
                return self.send_json({"ok": False, "message": message}, 409)
            if not run_demo(kind):
                return self.send_json({"ok": False, "message": "A demo is already running."}, 409)
            return self.send_json({"ok": True, "message": kind.upper() + " demo started."})
        self.send_error(404)
    def log_message(self, fmt, *args): return

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    host = "0.0.0.0"
    set_status("idle", "", "Ready")
    print(f"AutoTops dashboard listening on {host}:{port}")
    ThreadingHTTPServer((host, port), Handler).serve_forever()
