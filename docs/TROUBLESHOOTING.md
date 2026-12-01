# Troubleshooting Guide

Common issues and solutions when deploying and running the Kubernetes DevOps Platform.

## Pod Issues

### Pods Stuck in CrashLoopBackOff

**Symptoms**: Pod repeatedly crashes and restarts

**Root Causes & Solutions**:

```bash
# Check pod logs
kubectl logs -n devops-platform <pod-name>

# Check previous logs (before crash)
kubectl logs -n devops-platform <pod-name> --previous

# Describe pod for detailed events
kubectl describe pod -n devops-platform <pod-name>

# Common causes:
# 1. Database connection failed
#    Solution: Verify database pod is running
kubectl get pods -n devops-platform -l app=postgres

# 2. Missing environment variables
#    Solution: Check ConfigMap and Secrets
kubectl get configmap app-config -n devops-platform -o yaml
kubectl get secret postgres-credentials -n devops-platform -o yaml

# 3. Invalid image
#    Solution: Verify image exists and is accessible
kubectl describe deployment app -n devops-platform | grep -A 2 Image
docker images | grep k8s-devops-platform
```

### Pods Stuck in Pending

**Symptoms**: Pod never transitions to Running state

**Root Causes & Solutions**:

```bash
# Check pod status and events
kubectl describe pod -n devops-platform <pod-name>

# Common causes:
# 1. Insufficient resources
kubectl describe node

# 2. Persistent volume claim not binding
kubectl describe pvc -n devops-platform postgres-pvc

# 3. Pod anti-affinity can't be satisfied
#    Solution: Reduce replicas or add more nodes
kubectl scale deployment app --replicas=2 -n devops-platform
```

### Pods Not Ready (0/1)

**Symptoms**: Pod status shows 0/1 Ready

**Root Causes & Solutions**:

```bash
# Check readiness probe failures
kubectl get pods -n devops-platform -o wide

# Check specific pod
kubectl describe pod -n devops-platform <pod-name>

# Common causes:
# 1. Readiness probe failing (usually database issue)
#    Solution: Check database connectivity
kubectl exec -it -n devops-platform <pod-name> -- \
  curl http://localhost:8000/health/ready

# 2. Application startup timeout
#    Solution: Increase initialDelaySeconds in manifest
#    Edit k8s/02-app-deployment.yaml and increase:
#    startupProbe:
#      initialDelaySeconds: 10

# 3. Port not ready
kubectl port-forward -n devops-platform <pod-name> 8000:8000
curl http://localhost:8000/health/ready
```

## Database Issues

### PostgreSQL Pod Won't Start

**Symptoms**: postgres-0 pod stuck in CrashLoopBackOff

**Solutions**:

```bash
# Check logs
kubectl logs -n devops-platform postgres-0

# Check if data directory is corrupted
# Option 1: Delete PVC (WARNING: data loss)
kubectl delete pvc postgres-storage-postgres-0 -n devops-platform
# Recreate the pod
kubectl delete pod postgres-0 -n devops-platform

# Option 2: Check disk space
kubectl describe node

# Option 3: Verify Secret
kubectl get secret postgres-credentials -n devops-platform -o yaml
```

### Cannot Connect to Database

**Symptoms**: Application shows database connection errors

**Solutions**:

```bash
# Check if database pod is running
kubectl get pods -n devops-platform -l app=postgres

# Check database service
kubectl get svc -n devops-platform postgres

# Test connection from application pod
kubectl exec -it -n devops-platform <app-pod> -- \
  psql -h postgres -U k8sdevops -d k8sdevops -c "SELECT 1;"

# Check if service is accessible
kubectl run -it --rm debug --image=busybox --restart=Never -- \
  nslookup postgres.devops-platform.svc.cluster.local

# Check firewall/network policies
kubectl get networkpolicies -n devops-platform
```

### Database Persistent Volume Issues

**Symptoms**: Data lost after pod restart

**Solutions**:

```bash
# Check PVC status
kubectl get pvc -n devops-platform

# Check PVC description
kubectl describe pvc -n devops-platform postgres-pvc

# Check storage class
kubectl get storageclass

# If using local storage, verify volume exists
# For Minikube: minikube ssh "ls -la /mnt/data/"

# Recreate PVC if corrupted (WARNING: data loss)
kubectl delete pvc postgres-pvc -n devops-platform
# PVC will be recreated when StatefulSet reconciles
kubectl rollout restart statefulset postgres -n devops-platform
```

## Networking Issues

### Services Not Accessible

**Symptoms**: Cannot reach service via ClusterIP

**Solutions**:

```bash
# Check service exists
kubectl get svc -n devops-platform

# Check service endpoints
kubectl get endpoints -n devops-platform app

# Test DNS resolution
kubectl run -it --rm debug --image=busybox --restart=Never -- \
  nslookup app.devops-platform.svc.cluster.local

# Test connectivity
kubectl exec -it -n devops-platform <pod-name> -- \
  curl http://app:8000

# Check network policies
kubectl get networkpolicies -n devops-platform
```

### Port-Forward Not Working

**Symptoms**: Cannot access service via port-forward

**Solutions**:

```bash
# Kill existing port-forward
pkill -f "kubectl port-forward"

# Try again with verbose output
kubectl port-forward -n devops-platform svc/app 8000:8000 -v 10

# If using WSL/Windows, ensure port is not in use
netstat -tuln | grep 8000

# Try different port
kubectl port-forward -n devops-platform svc/app 8001:8000

# Check pod is actually serving on port
kubectl exec -it -n devops-platform <pod-name> -- \
  netstat -tuln | grep 8000
```

### Ingress Not Working

**Symptoms**: External access to application fails

**Solutions**:

```bash
# Check ingress exists
kubectl get ingress -n devops-platform

# Describe ingress
kubectl describe ingress -n devops-platform app-ingress

# Check ingress controller running
kubectl get pods -n ingress-nginx

# For Minikube, enable ingress addon
minikube addons enable ingress
minikube addons enable ingress-dns

# Get Minikube IP
minikube ip

# Update /etc/hosts (Linux/Mac) or hosts file (Windows)
# <minikube-ip> app.local

# Test access
curl http://app.local
```

## Monitoring Issues

### Prometheus Scraping Issues

**Symptoms**: Targets showing DOWN in Prometheus

**Solutions**:

```bash
# Access Prometheus
kubectl port-forward -n devops-platform svc/prometheus 9090:9090

# Check Status > Targets
# - Look for RED targets
# - Check error messages

# Common issues:
# 1. Pod not exposing metrics on correct port/path
#    Check deployment has: prometheus.io/scrape: "true" annotations
#    Check application is serving /metrics endpoint

# 2. Network connectivity
kubectl exec -it -n devops-platform prometheus-<id> -- \
  curl http://app:8000/metrics

# 3. Authentication required
#    Check if endpoint requires auth headers

# Restart Prometheus to reload config
kubectl rollout restart deployment prometheus -n devops-platform
```

### Grafana Datasource Issues

**Symptoms**: Datasource connection failing in Grafana

**Solutions**:

```bash
# Access Grafana
kubectl port-forward -n devops-platform svc/grafana 3000:3000

# Configuration > Data Sources > Prometheus
# Check URL is correct: http://prometheus:9090

# Test connection from Grafana pod
kubectl exec -it -n devops-platform grafana-<id> -- \
  curl http://prometheus:9090/-/healthy

# Restart Grafana
kubectl rollout restart deployment grafana -n devops-platform

# Check Grafana logs
kubectl logs -n devops-platform -l app=grafana
```

## Deployment Issues

### Rollout Stuck

**Symptoms**: Deployment update not progressing

**Solutions**:

```bash
# Check rollout status
kubectl rollout status deployment/app -n devops-platform

# Describe deployment to see events
kubectl describe deployment app -n devops-platform

# Common causes:
# 1. Pod quota exceeded
#    Solution: Check resource availability
kubectl describe nodes

# 2. Readiness probe failing
#    Solution: Check pod logs
kubectl logs -n devops-platform -l app=k8s-devops-platform

# 3. Stuck on maxUnavailable=0
#    Solution: Manually delete stuck pod
kubectl delete pod -n devops-platform <pod-name>

# 4. Image pull failure
#    Solution: Verify image exists and credentials
kubectl describe pod -n devops-platform <pod-name> | grep -A 5 Events
```

### Rollback Not Working

**Symptoms**: Rollback command fails or doesn't take effect

**Solutions**:

```bash
# Check rollout history
kubectl rollout history deployment/app -n devops-platform

# Check rollout history details
kubectl rollout history deployment/app -n devops-platform --revision=2

# Rollback to specific revision
kubectl rollout undo deployment/app \
  --to-revision=2 \
  -n devops-platform

# Monitor rollback
kubectl rollout status deployment/app -n devops-platform
```

## Resource Issues

### Out of Memory (OOM)

**Symptoms**: Pod killed with OOMKilled

**Solutions**:

```bash
# Check events
kubectl describe pod -n devops-platform <pod-name>

# Check memory usage
kubectl top pod -n devops-platform

# Increase memory limit
kubectl patch deployment app --type='json' \
  -p='[{"op": "replace", "path": "/spec/template/spec/containers/0/resources/limits/memory", "value":"1Gi"}]' \
  -n devops-platform

# Or edit deployment directly
kubectl edit deployment app -n devops-platform
# Find: resources.limits.memory, increase value
```

### CPU Throttling

**Symptoms**: Application slow, CPU limit reached

**Solutions**:

```bash
# Check CPU usage
kubectl top pod -n devops-platform

# View CPU requests/limits
kubectl get pods -n devops-platform -o=custom-columns=NAME:.metadata.name,CPU_LIMIT:.spec.containers[0].resources.limits.cpu

# Increase CPU limit
kubectl patch deployment app --type='json' \
  -p='[{"op": "replace", "path": "/spec/template/spec/containers/0/resources/limits/cpu", "value":"1000m"}]' \
  -n devops-platform

# Monitor improvement
kubectl top pod -n devops-platform -w
```

## Minikube Specific Issues

### Minikube Slow/Unresponsive

**Solutions**:

```bash
# Check Minikube status
minikube status

# Stop and restart Minikube
minikube stop
minikube start

# Increase resources
minikube delete
minikube start --cpus 8 --memory 16384

# Check Docker daemon health
minikube ssh "docker ps"
```

### Cannot Build Images

**Solutions**:

```bash
# Configure Docker to use Minikube's Docker daemon
eval $(minikube docker-env)

# Or add to ~/.bashrc / ~/.zshrc
# eval $(minikube docker-env)

# Verify Docker context
docker context ls

# If still issues, use Minikube's registry
# Build with: docker build -t localhost:5000/app:latest .
# Push: docker push localhost:5000/app:latest
```

## Terraform Issues

### Terraform State Corruption

**Solutions**:

```bash
# Check state
terraform -chdir=terraform show

# Backup state
cp terraform/terraform.tfstate terraform/terraform.tfstate.backup

# Reinitialize
cd terraform
terraform init -reconfigure
terraform plan
terraform apply
```

## General Debugging

### Get Comprehensive Cluster Information

```bash
# Export cluster info
kubectl cluster-info dump --all-namespaces > cluster-info.txt

# Get all events
kubectl get events -A --sort-by='.lastTimestamp'

# Get all pod descriptions
kubectl describe pods -A

# Export deployment
kubectl get deployment app -n devops-platform -o yaml > deployment-export.yaml
```

### Enable Debug Logging

```bash
# Enable kubelet logging
kubectl patch -n devops-platform statefulset postgres \
  --type='json' -p='[{"op": "replace", "path": "/spec/template/spec/containers/0/args", "value":["--log-level=debug"]}]'

# Enable application debug logging
kubectl set env deployment/app LOG_LEVEL=DEBUG -n devops-platform
```

## Support Commands Reference

```bash
# Namespace info
kubectl get all -n devops-platform
kubectl describe namespace devops-platform

# Pod diagnostics
kubectl logs <pod> -n devops-platform
kubectl logs <pod> -n devops-platform --previous
kubectl describe pod <pod> -n devops-platform
kubectl get pod <pod> -n devops-platform -o yaml

# Exec into pod
kubectl exec -it <pod> -n devops-platform -- /bin/sh

# Port forward
kubectl port-forward <pod/svc> <local>:<remote> -n devops-platform

# Delete resource
kubectl delete <resource> <name> -n devops-platform

# Restart deployment
kubectl rollout restart deployment/app -n devops-platform

# View events
kubectl get events -n devops-platform -w
```

## Still Having Issues?

1. Check pod logs: `kubectl logs -n devops-platform <pod-name>`
2. Describe resource: `kubectl describe pod -n devops-platform <pod-name>`
3. Check events: `kubectl get events -n devops-platform`
4. Review manifests: `kubectl get <resource> -n devops-platform -o yaml`
5. Check cluster health: `kubectl get nodes`, `kubectl get componentstatuses`

For persistent issues, capture diagnostic data:
```bash
kubectl cluster-info dump --all-namespaces > diagnose.tar.gz
```
