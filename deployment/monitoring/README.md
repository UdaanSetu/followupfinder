# FollowUpFinder Production Monitoring & Logging Stack

## 1. What Is Already Built Into the Services
- **Backend (`followupfinder-backend`)**:
  - `GET /health`, `GET /info` (version, uptime, live CPU seconds, RSS memory MB, threads, FDs)
  - `GET /metrics` and `GET /prometheus` (Prometheus 0.0.4 text format: `process_cpu_seconds_total`, `process_resident_memory_bytes`, `followupfinder_http_requests_total`, `followupfinder_http_request_duration_seconds_bucket`)
  - Structured single-line JSON logs on `stdout` with `correlation_id` (`X-Correlation-ID`), `request_id` (`X-Request-ID`), `method`, `path`, `status`, and `duration_ms`
- **AI Service (`followupfinder-ai`)**:
  - `GET /health`, `GET /info`, `GET /metrics`, `GET /prometheus` (`process_cpu_seconds_total`, `process_resident_memory_bytes`, `followupfinder_ai_extract_requests_total`, `followupfinder_ai_extract_duration_seconds_sum`)
- **Kubernetes Helm Charts**:
  - Every chart includes `ServiceMonitor` (`monitoring.coreos.com/v1`), `HPA` (`metrics-server`), `PDB`, and `prometheus.io/scrape: "true"` annotations.

## 2. Quick Pod CPU/Memory Check (Works Right Now via metrics-server)
```bash
kubectl top nodes
kubectl top pods -n followupfinder
kubectl logs -n followupfinder -l app=followupfinder-backend --tail=50
```

## 3. Install Full Prometheus + Grafana + Loki Stack in `k3d`
```bash
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo add grafana https://grafana.github.io/helm-charts
helm repo update

helm upgrade --install monitoring prometheus-community/kube-prometheus-stack \
  --namespace monitoring --create-namespace \
  -f deployment/monitoring/prometheus-stack-values.yaml

helm upgrade --install loki grafana/loki-stack \
  --namespace monitoring \
  -f deployment/monitoring/loki-values.yaml

helm upgrade --install tempo grafana/tempo \
  --namespace monitoring \
  -f deployment/monitoring/tempo-values.yaml

kubectl apply -f deployment/monitoring/fluent-bit-loki.yaml
kubectl apply -f deployment/monitoring/tempo-datasource.yaml
kubectl apply -f deployment/monitoring/followupfinder-dashboard.yaml
```

Once installed:
1. All three `ServiceMonitor`s (`followupfinder-ai-monitor`, `followupfinder-backend-monitor`, `followupfinder-frontend-monitor`) activate automatically on Argo CD sync!
2. Read the auto-generated Grafana `admin` password locally:
   ```bash
   kubectl get secret --namespace monitoring -l app.kubernetes.io/component=admin-secret -o jsonpath="{.items[0].data.admin-password}" | base64 -d ; echo
   ```
3. Access Grafana UI locally:
   ```bash
   kubectl -n monitoring port-forward svc/monitoring-grafana 3001:80
   ```
   Open `http://localhost:3001` (both `Prometheus` and `Loki` datasources are auto-provisioned). Search correlated logs in **Explore -> Loki**, e.g.:
   `{kubernetes_namespace_name="followupfinder"} |= "correlation_id"`.
