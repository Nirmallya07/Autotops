# AutoTops — Member 3 contribution (starter files)

This contribution adds the first observability foundation to the existing V0 Flask + Kubernetes application:

- `/metrics` endpoint with request count and latency metrics
- Prometheus deployment/configuration/service
- Grafana deployment/service with Prometheus datasource provisioning
- ML training scaffold that requires a real labelled dataset
- Safe local HTTP 500 and Pod-restart test instructions

## Important status note

The team's `current_status.md` identifies observability and ML prediction as planned work, not completed functionality. These files are a starter implementation and have not been validated against your local Minikube cluster. The Loki + Promtail starter log pipeline is included. Production-grade dashboards/alerts, durable storage, RBAC hardening and environment-specific log path validation still need team testing.

## Integration steps

1. Review the changes with your teammates before replacing `app/app.py`, `requirements.txt`, `k8s/deployment.yaml` or `k8s/service.yaml`.
2. Install the updated Python dependencies and rebuild the Docker image.
3. Load the rebuilt image into the same Kind/Minikube cluster used by the team.
4. Apply the updated application Deployment and Service.
5. Apply Prometheus resources, then Grafana resources:

```bash
kubectl apply -f observability/prometheus/
kubectl apply -f observability/loki/\nkubectl apply -f observability/grafana/
```

The YAML files in each directory are applied in filename order; apply the ConfigMaps before their Deployments if applying individually.

## Access

```bash
kubectl port-forward service/prometheus 9090:9090
kubectl port-forward service/grafana 3000:3000
```

Prometheus: http://localhost:9090  
Grafana: http://localhost:3000

Grafana starter credentials are `admin` / `admin` for local development only. Change them before any shared or production deployment. Loki uses `emptyDir` storage in this starter configuration, so its logs are not durable across Pod replacement.

## Suggested first commit

`feat(member3): add Prometheus metrics and monitoring foundation`
