# FollowUpFinder Deployment (Helm + Argo CD)

All three microservices (`followupfinder-ai`, `followupfinder-backend`, `followupfinder-frontend`) include complete Helm charts under `deployment/helm/` with:
1. `ConfigMap` (including `APP_BUILD_VERSION` from `image.tag`)
2. `Role`
3. `RoleBinding`
4. `Secret` (safe template placeholder; never store real DB/JWT credentials in Git)
5. `ServiceAccount`
6. `Deployment` (with `livenessProbe`, `readinessProbe`, CPU/memory requests for HPA, and `app.kubernetes.io/version` label)
7. `PodDisruptionBudget` (`maxUnavailable`)
8. `HorizontalPodAutoscaler` (`autoscaling/v2`)
9. `Ingress` (`traefik`)
10. `Service` (with Prometheus scrape annotations)
11. `ServiceMonitor` (`monitoring.coreos.com/v1`, auto-enabled when the CRD is present in the cluster)

## Provisioning Runtime Secrets Safely (Out of Band)

Never commit `.env`, `MONGODB_URI`, or `JWT_SECRET` to Git. Create the backend runtime secret directly in the `followupfinder` namespace:

```bash
kubectl create namespace followupfinder --dry-run=client -o yaml | kubectl apply -f -
kubectl create secret generic followupfinder-backend-runtime-secret \
  --from-env-file=.env \
  -n followupfinder \
  --dry-run=client -o yaml | kubectl apply -f -
```

## Registering Argo CD Applications

```bash
kubectl apply -f deployment/argocd/applications/followupfinder-ai.yaml
kubectl apply -f deployment/argocd/applications/followupfinder-backend.yaml
kubectl apply -f deployment/argocd/applications/followupfinder-frontend.yaml
```
