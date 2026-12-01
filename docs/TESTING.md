# Testing Guide - K8s DevOps Platform

This guide demonstrates how to test all five key features of the platform and verify failure recovery behaviors.

## Prerequisites

- Local Kubernetes cluster (Minikube, Kind, or Docker Desktop)
- kubectl configured
- Docker
- Python 3.11+
- Git

## Table of Contents

1. [Unit and Integration Tests](#unit-and-integration-tests)
2. [Manual Testing Scenarios](#manual-testing-scenarios)
3. [Failure Recovery Testing](#failure-recovery-testing)
4. [Load Testing](#load-testing)
5. [Monitoring and Verification](#monitoring-and-verification)

---

## Unit and Integration Tests

### Running Local Tests

The application includes comprehensive integration tests using pytest.

```bash
# Install dependencies
pip install -r requirements.txt

# Run all tests
pytest test_app.py -v

# Run specific test class
pytest test_app.py::TestHealthChecks -v

# Run with coverage
pytest test_app.py --cov=app --cov-report=html
```

### Test Coverage

- **Health Checks**: Liveness/readiness probe behavior
- **Metrics**: Prometheus metrics collection and exposition
- **API Operations**: User CRUD operations
- **Database Connectivity**: Connection pooling and error handling
- **Error Tracking**: Application error counters
- **Load Handling**: Concurrent request handling
- **Probe Simulation**: Kubernetes probe independence

---

## Manual Testing Scenarios

### Scenario 1: Normal Application Operation

```bash
# 1. Deploy the application
kubectl apply -f k8s/00-namespace-and-secrets.yaml
kubectl apply -f k8s/01-postgres.yaml
sleep 30

# Wait for database to be ready
kubectl wait --for=condition=ready pod -l app=postgres \
  -n devops-platform --timeout=300s

# 2. Deploy application
kubectl apply -f k8s/02-app-deployment.yaml

# Wait for app to be ready
kubectl wait --for=condition=ready pod -l app=k8s-devops-platform \
  -n devops-platform --timeout=300s

# 3. Port forward to application
kubectl port-forward -n devops-platform svc/app 8000:8000 &

# 4. Test health endpoints
curl http://localhost:8000/health/live
curl http://localhost:8000/health/ready

# 5. Create a user
curl -X POST http://localhost:8000/users \
  -H "Content-Type: application/json" \
  -d '{"name": "John Doe", "email": "john@example.com"}'

# 6. List users
curl http://localhost:8000/users

# 7. Get metrics
curl http://localhost:8000/metrics

# Kill port-forward
kill %1
```

### Scenario 2: Zero-Downtime Deployment

Demonstrates rolling updates with no service interruption.

```bash
# 1. Start continuous load test
while true; do 
  curl -s http://localhost:8000/health/ready > /dev/null && echo "(verified) Ready" || echo "(failed) Not Ready"
  sleep 1
done &
LOAD_PID=$!

# 2. Update deployment to new version (simulated)
kubectl set image deployment/app \
  app=k8s-devops-platform:latest \
  -n devops-platform

# 3. Monitor rollout in another terminal
kubectl rollout status deployment/app -n devops-platform --watch

# 4. Check that:
# - No requests failed during rollout
# - Old pods gradually terminated
# - New pods gradually started
# - Minimum availability was maintained (minAvailable=2 in PDB)

# Stop load test
kill $LOAD_PID
```

**Expected Behavior:**
- Rolling update status shows pods being replaced
- Load test shows "(verified) Ready" continuously with no "(failed) Not Ready" gaps
- Logs show graceful pod terminations
- Deployment finishes in ~2-3 minutes

### Scenario 3: Pod Crash Recovery

Demonstrates automatic pod restart on failure.

```bash
# 1. Get pod name
POD=$(kubectl get pod -n devops-platform \
  -l app=k8s-devops-platform -o name | head -1)

# 2. Watch pod status
kubectl get pods -n devops-platform -w &

# 3. Force delete a pod (simulates crash)
kubectl delete $POD --grace-period=0 --force -n devops-platform

# 4. Observe:
# - Pod disappears
# - New pod immediately created
# - Pod reaches "Running" state within seconds
# - Ready column goes 1/1 almost immediately

# 5. Check pod events
kubectl describe $POD -n devops-platform | grep -A 20 "Events:"
```

**Expected Behavior:**
- Kubernetes immediately creates a replacement pod
- Pod is ready to serve traffic within 10-30 seconds
- Application continues serving requests (may have brief delay)

### Scenario 4: Database Failure and Recovery

Tests application behavior when database becomes unavailable.

```bash
# 1. Monitor application metrics
kubectl port-forward -n devops-platform svc/prometheus 9090:9090 &

# 2. Make a request to establish baseline
curl http://localhost:8000/users

# 3. Scale database down (simulate failure)
kubectl scale statefulset postgres --replicas=0 -n devops-platform

# 4. Try to make requests - observe failures
for i in {1..5}; do 
  echo "Request $i:"
  curl -s http://localhost:8000/users | jq . || echo "FAILED"
  sleep 2
done

# 5. Check pod status
kubectl get pods -n devops-platform

# Note: Readiness probe will fail and app pods will be removed from load balancer
# But liveness probe will pass, so pods won't restart

# 6. Scale database back up
kubectl scale statefulset postgres --replicas=1 -n devops-platform

# 7. Wait for database pod to be ready
kubectl wait --for=condition=ready pod -l app=postgres \
  -n devops-platform --timeout=300s

# 8. Try requests again - observe recovery
for i in {1..5}; do 
  echo "Request $i:"
  curl -s http://localhost:8000/users | jq .
  sleep 2
done

# Check metrics for error tracking
curl http://localhost:9090/api/v1/query?query=app_errors_total
```

**Expected Behavior:**
- Requests fail with 503 Service Unavailable during database downtime
- Readiness probe fails (app removed from LB)
- Liveness probe passes (pod not restarted)
- Metrics show error counter increasing
- Once database recovers, readiness probe passes
- App returns to normal operation
- Error count stabilizes

---

## Failure Recovery Testing

### Test 1: Liveness Probe Failure (Pod Restart)

Demonstrates that liveness probe failures cause pod restarts.

```bash
# Note: The application's liveness probe checks only the app process itself,
# not database connectivity. To test a true liveness failure, you would need to:
# - Create a scenario that hangs the application process
# - Or add a specific test endpoint that simulates a hung process

# For now, verify the probe configuration
kubectl get pod -n devops-platform -o jsonpath='{.items[0].spec.containers[0].livenessProbe}'
```

### Test 2: Readiness Probe Failure (Traffic Removal)

Demonstrates that readiness probe failures remove traffic without restarting.

```bash
# 1. Establish connection to metrics
kubectl port-forward -n devops-platform svc/prometheus 9090:9090 &

# 2. Scale down database
kubectl scale statefulset postgres --replicas=0 -n devops-platform

# 3. Monitor readiness status
kubectl get pods -n devops-platform -o wide

# 4. Observe:
# - Ready column shows 0/1 for app pods
# - Pod is "Running" but not "Ready"
# - Ingress removes traffic to pod

# 5. Check pod events
kubectl describe pod -n devops-platform \
  -l app=k8s-devops-platform | grep -A 30 "Events:" | grep Readiness

# 6. Scale database back up
kubectl scale statefulset postgres --replicas=1 -n devops-platform

# 7. Verify recovery
kubectl wait --for=condition=ready pod -l app=postgres \
  -n devops-platform --timeout=300s

kubectl get pods -n devops-platform -o wide
```

### Test 3: Multiple Pod Failures

Tests Pod Disruption Budget enforcement.

```bash
# 1. Check PDB configuration
kubectl get pdb -n devops-platform

# 2. Try to delete multiple pods at once (should respect minAvailable=2)
kubectl delete pods -n devops-platform \
  -l app=k8s-devops-platform \
  --grace-period=0 --force

# 3. Observe:
# - Only 1 pod can be deleted at a time (respects minAvailable: 2 of 3)
# - Others are recreated quickly
# - Service remains available
```

### Test 4: Resource Exhaustion

Tests behavior under resource constraints.

```bash
# 1. Check resource limits
kubectl get deployment app -n devops-platform \
  -o jsonpath='{.spec.template.spec.containers[0].resources}'

# 2. Create load that approaches limits
kubectl run -it --rm debug --image=alpine --restart=Never -- \
  sh -c 'while true; do wget -q -O- http://app:8000/users; done' \
  -n devops-platform

# 3. Monitor resource usage
kubectl top pods -n devops-platform

# 4. Observe:
# - Pods respect CPU/memory limits
# - No pod exceeds limits (gets killed if it does)
# - Application degrades gracefully under load
```

---

## Load Testing

### Simple Load Test with Apache Bench

```bash
# Install Apache Bench (if not installed)
# macOS: brew install httpd
# Ubuntu: sudo apt-get install apache2-utils

# Run load test
ab -n 1000 -c 10 http://localhost:8000/health/ready

# Results show:
# - Requests per second (throughput)
# - Request latency
# - Failed requests (should be 0)
```

### Load Test with hey

```bash
# Install hey
# go install github.com/rakyll/hey@latest

# Run load test
hey -n 1000 -c 50 http://localhost:8000/health/ready

# Monitor metrics during test
kubectl port-forward -n devops-platform svc/prometheus 9090:9090

# View metrics:
# http://localhost:9090/graph
# Query: rate(app_requests_total[1m])
```

---

## Monitoring and Verification

### Access Prometheus

```bash
kubectl port-forward -n devops-platform svc/prometheus 9090:9090

# Visit: http://localhost:9090
# Query examples:
# - app_requests_total[5m]
# - rate(app_requests_total[1m])
# - app_errors_total
# - histogram_quantile(0.95, app_request_duration_seconds_bucket)
```

### Access Grafana

```bash
kubectl port-forward -n devops-platform svc/grafana 3000:3000

# Visit: http://localhost:3000
# Login: admin / admin
# Add Prometheus as datasource: http://prometheus:9090
# Create dashboards using the metrics available
```

### View Application Logs

```bash
# Tail logs from app pods
kubectl logs -f deployment/app -n devops-platform

# View logs from multiple pods
kubectl logs -f -l app=k8s-devops-platform -n devops-platform

# View database logs
kubectl logs -f statefulset/postgres -n devops-platform

# View with timestamps
kubectl logs deployment/app -n devops-platform --timestamps=true
```

### Check Pod Events

```bash
# View all events in namespace
kubectl get events -n devops-platform --sort-by='.lastTimestamp'

# Watch events in real-time
kubectl get events -n devops-platform -w

# View specific pod events
kubectl describe pod <pod-name> -n devops-platform
```

### Verify Rolling Update Behavior

```bash
# View rollout history
kubectl rollout history deployment/app -n devops-platform

# View detailed rollout status
kubectl rollout status deployment/app -n devops-platform --verbose

# Rollback if needed
kubectl rollout undo deployment/app -n devops-platform

# Rollback to specific revision
kubectl rollout undo deployment/app --to-revision=2 -n devops-platform
```

---

## Checklist for Demonstrating All 5 Features

###  Feature 1: Zero-Downtime Deployments
- [ ] Rolling update completes successfully
- [ ] No requests fail during deployment
- [ ] Old pods terminate gracefully
- [ ] New pods start and become ready
- [ ] Minimum availability (2 of 3 pods) maintained
- [ ] PDB prevents simultaneous pod disruptions

###  Feature 2: Infrastructure as Code
- [ ] Terraform plan shows infrastructure changes
- [ ] Configuration is version controlled
- [ ] Can recreate infrastructure from code
- [ ] Manifests are generated from Terraform

###  Feature 3: GitOps Deployment
- [ ] Argo CD watches Git repository
- [ ] Changes in Git synced to cluster automatically
- [ ] Argo CD shows "Synced" status
- [ ] Manual edits are overridden by Git state
- [ ] Self-healing reverses manual changes

###  Feature 4: Observability
- [ ] Prometheus scrapes all metrics
- [ ] Grafana displays dashboards
- [ ] Request rate/latency visible
- [ ] Error rate tracked
- [ ] Database connection count visible
- [ ] Alert rules defined

###  Feature 5: Failure Recovery
- [ ] Pod crash: pod restarts within seconds
- [ ] Readiness failure: pod removed from LB, not restarted
- [ ] Database failure: app handles gracefully, recovers
- [ ] Rolling update failure: automatic rollback
- [ ] Resource exhaustion: pods respect limits

---

## Troubleshooting

### Pods Not Becoming Ready

```bash
# Check pod logs
kubectl logs <pod-name> -n devops-platform

# Check probe status
kubectl describe pod <pod-name> -n devops-platform | grep -A 5 "Readiness"

# Common causes:
# - Database not ready: wait longer or check postgres pod
# - Application not running: check logs
# - Probe timeout: may need to adjust initialDelaySeconds
```

### Database Connection Issues

```bash
# Test database connectivity from app pod
kubectl exec -it <app-pod> -n devops-platform -- \
  python -c "import psycopg2; psycopg2.connect('postgresql://...')"

# Check database pod
kubectl logs statefulset/postgres -n devops-platform

# Verify secrets
kubectl get secret postgres-credentials -n devops-platform -o yaml
```

### Metrics Not Appearing

```bash
# Check if Prometheus can scrape the app
kubectl port-forward -n devops-platform svc/prometheus 9090:9090
# Visit http://localhost:9090/targets
# Check if "app" target is "UP"

# If down, check app pod logs for errors
kubectl logs -l app=k8s-devops-platform -n devops-platform
```

---

## Performance Expectations

Based on typical hardware (4 CPU, 8GB RAM):

- **Throughput**: ~100-500 requests/sec (depending on payload)
- **Latency**: p50: ~50ms, p95: ~200ms, p99: ~1s (read operations)
- **Pod startup time**: 10-30 seconds
- **Rolling update duration**: 2-5 minutes (3 replicas)
- **Database recovery time**: <1 minute
- **Metrics latency**: 15-30 seconds (Prometheus scrape interval)



