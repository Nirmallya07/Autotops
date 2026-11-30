# Member 3 — Controlled failure testing

Run these only against the local AutoTops demo environment.

## HTTP 500 test

Port-forward the application service:

```bash
kubectl port-forward service/autotops-demo 5000:80
```

In another terminal, generate several controlled failures:

```bash
for i in {1..10}; do curl -i http://localhost:5000/failure; done
```

Then inspect the application metrics:

```bash
curl http://localhost:5000/metrics
```

Look for `autotops_http_requests_total` with the `/failure` endpoint and HTTP status `500`.

## Pod restart test

```bash
kubectl delete pod -l app=autotops-demo
kubectl get pods -w
```

Kubernetes should create a replacement Pod because the Deployment maintains the desired replica count.

Do not run resource-exhaustion or destructive tests on shared or production clusters.
