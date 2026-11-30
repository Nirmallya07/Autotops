from flask import Flask, jsonify, Response
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from time import perf_counter

app = Flask(__name__)

REQUEST_COUNT = Counter(
    "autotops_http_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "http_status"]
)
REQUEST_LATENCY = Histogram(
    "autotops_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["endpoint"]
)

@app.before_request
def start_timer():
    from flask import g
    g.request_started_at = perf_counter()

@app.after_request
def record_metrics(response):
    from flask import request, g
    endpoint = request.endpoint or "unknown"
    REQUEST_COUNT.labels(request.method, endpoint, str(response.status_code)).inc()
    started = getattr(g, "request_started_at", None)
    if started is not None and endpoint != "metrics":
        REQUEST_LATENCY.labels(endpoint).observe(perf_counter() - started)
    return response

@app.route("/")
def home():
    return jsonify({
        "project": "AutoTops",
        "message": "Autonomous Troubleshooting and Operations Platform",
        "status": "running"
    })

@app.route("/health")
def health():
    return jsonify({"status": "healthy"}), 200

@app.route("/failure")
def failure():
    return jsonify({
        "status": "failure",
        "message": "Intentional test failure for AutoTops"
    }), 500

@app.route("/metrics")
def metrics():
    return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
