# Deployment Guide - K8s DevOps Platform

Complete step-by-step guide to deploy the K8s DevOps Platform to a local or cloud Kubernetes cluster.

## Table of Contents

1. [Prerequisites](#prerequisites)
2. [Local Setup (Minikube/Kind)](#local-setup-minikubukind)
3. [Cloud Deployment](#cloud-deployment)
4. [Deployment Steps](#deployment-steps)
5. [Verification](#verification)
6. [Argo CD GitOps Setup](#argo-cd-gitops-setup)
7. [Troubleshooting](#troubleshooting)
8. [Production Considerations](#production-considerations)

---

## Prerequisites

### Required Tools

- **kubectl** (v1.27+): Kubernetes command-line tool
  ```bash
  # Verify installation
  kubectl version --client
  ```

- **Docker** or **Podman**: Container runtime
  ```bash
  docker --version
  ```

- **Git**: Version control
  ```bash
  git --version
  ```

- **Terraform** (optional): Infrastructure as Code
  ```bash
  terraform version
  ```

### Required Knowledge

- Basic Kubernetes concepts (Pods, Services, Deployments)
- Understanding of StatefulSets and Persistent Volumes
- Familiarity with PostgreSQL basics
- Knowledge of Docker/container concepts



## Local Setup (Minikube/Kind)

### Option 1: Minikube Setup

```bash
# Install Minikube (macOS with Homebrew)
brew install minikube

# Or download from https://minikube.sigs.k8s.io/

# Start Minikube with sufficient resources
minikube start \
  --cpus 4 \
  --memory 8192 \
  --disk-size 20gb \
  --kubernetes-version v1.27.0

# Enable necessary addons
minikube addons enable ingress
minikube addons enable metrics-server
minikube addons enable storage-provisioner

# Verify cluster
kubectl cluster-info
kubectl get nodes
```

### Option 2: Kind (Kubernetes in Docker) Setup

```bash
# Install Kind
# macOS:
brew install kind

# Or download from https://kind.sigs.k8s.io/

# Create cluster with the provided configuration
kind create cluster --config=kind-config.yaml

# Install NGINX Ingress Controller
kubectl apply -f https://raw.githubusercontent.com/kubernetes/ingress-nginx/main/deploy/static/provider/kind/deploy.yaml

# Wait for ingress controller
kubectl wait --namespace ingress-nginx \
  --for=condition=ready pod \
  --selector=app.kubernetes.io/component=controller \
  --timeout=300s

# Verify cluster
kubectl cluster-info
kubectl get nodes
```

### Option 3: Docker Desktop Kubernetes

```bash
# In Docker Desktop Preferences:
# 1. Go to Kubernetes tab
# 2. Enable Kubernetes
# 3. Set resources (minimum 4 CPU, 8GB RAM)

# Verify
kubectl cluster-info
kubectl get nodes
```

---

## Cloud Deployment

### AWS (EKS) Setup

```bash
# Install AWS CLI and eksctl
brew install awscli eksctl

# Create EKS cluster
eksctl create cluster \
  --name k8s-devops-platform \
  --version 1.27 \
  --region us-east-1 \
  --nodegroup-name nodes \
  --node-type t3.medium \
  --nodes 3 \
  --nodes-min 1 \
  --nodes-max 5

# Update kubeconfig
aws eks update-kubeconfig \
  --name k8s-devops-platform \
  --region us-east-1

# Install NGINX Ingress Controller
helm repo add ingress-nginx https://kubernetes.github.io/ingress-nginx
helm repo update
helm install nginx-ingress ingress-nginx/ingress-nginx \
  --namespace ingress-nginx \
  --create-namespace

# Install cert-manager (for Let's Encrypt TLS)
kubectl apply -f https://github.com/cert-manager/cert-manager/releases/download/v1.13.0/cert-manager.yaml
```

### GCP (GKE) Setup

```bash
# Install Google Cloud SDK
brew install --cask google-cloud-sdk

# Authenticate
gcloud auth login

# Create GKE cluster
gcloud container clusters create k8s-devops-platform \
  --zone us-central1-a \
  --num-nodes 3 \
  --machine-type n1-standard-2

# Get credentials
gcloud container clusters get-credentials k8s-devops-platform \
  --zone us-central1-a

# Install NGINX Ingress
helm repo add ingress-nginx https://kubernetes.github.io/ingress-nginx
helm install nginx-ingress ingress-nginx/ingress-nginx \
  --namespace ingress-nginx \
  --create-namespace

# Install cert-manager
kubectl apply -f https://github.com/cert-manager/cert-manager/releases/download/v1.13.0/cert-manager.yaml
```

### Azure (AKS) Setup

```bash
# Install Azure CLI
brew install azure-cli

# Authenticate
az login

# Create resource group
az group create --name k8s-devops-rg --location eastus

# Create AKS cluster
az aks create \
  --resource-group k8s-devops-rg \
  --name k8s-devops-platform \
  --node-count 3 \
  --vm-set-type VirtualMachineScaleSets \
  --load-balancer-sku standard

# Get credentials
az aks get-credentials \
  --resource-group k8s-devops-rg \
  --name k8s-devops-platform

# Install NGINX Ingress
helm repo add ingress-nginx https://kubernetes.github.io/ingress-nginx
helm install nginx-ingress ingress-nginx/ingress-nginx \
  --namespace ingress-nginx \
  --create-namespace

# Install cert-manager
kubectl apply -f https://github.com/cert-manager/cert-manager/releases/download/v1.13.0/cert-manager.yaml
```

---

## Deployment Steps

### Step 1: Clone Repository

```bash
git clone https://github.com/your-org/k8s-devops-platform.git
cd k8s-devops-platform
```

### Step 2: Prepare Secrets

**IMPORTANT: Never commit secrets to Git!**

For production, use one of these approaches:

**Option A: External Secrets Operator (Recommended)**

```bash
# Install External Secrets Operator
helm repo add external-secrets https://charts.external-secrets.io
helm install external-secrets external-secrets/external-secrets \
  --namespace external-secrets-system \
  --create-namespace

# Configure SecretStore (example with Vault)
# See: https://external-secrets.io/latest/

# Apply manifest
kubectl apply -f k8s/00-namespace-and-secrets.yaml
```

**Option B: Sealed Secrets**

```bash
# Install Sealed Secrets controller
kubectl apply -f https://github.com/bitnami-labs/sealed-secrets/releases/download/v0.18.0/controller.yaml -n kube-system

# Encrypt secrets and commit to Git
kubeseal -f secret.yaml -w sealed-secret.yaml
```

**Option C: Manual Secret Creation (Development Only)**

```bash
# Create namespace first
kubectl apply -f k8s/00-namespace-and-secrets.yaml

# Update the Secret with your password
kubectl patch secret postgres-credentials -n devops-platform \
  -p '{"stringData":{"password":"your-secure-password-here"}}'

# Verify
kubectl get secret postgres-credentials -n devops-platform -o yaml
```

### Step 3: Deploy Infrastructure

```bash
# Apply Terraform configuration
terraform init terraform/
terraform plan terraform/
terraform apply terraform/

# Or manually apply Kubernetes manifests in order

# 1. Namespace and configuration
kubectl apply -f k8s/00-namespace-and-secrets.yaml

# 2. Database
kubectl apply -f k8s/01-postgres.yaml

# Wait for database to be ready
kubectl wait --for=condition=ready pod \
  -l app=postgres \
  -n devops-platform \
  --timeout=300s

# 3. Application
kubectl apply -f k8s/02-app-deployment.yaml

# Wait for application to be ready
kubectl wait --for=condition=ready pod \
  -l app=k8s-devops-platform \
  -n devops-platform \
  --timeout=300s

# 4. Networking (Ingress)
kubectl apply -f k8s/03-ingress.yaml

# 5. Network Policies
kubectl apply -f k8s/05-network-policies.yaml

# 6. Observability (Monitoring)
kubectl apply -f k8s/04-monitoring.yaml
kubectl apply -f k8s/06-observability-dashboards.yaml
```

### Step 4: Build and Push Container Image

```bash
# Build Docker image
docker build -t k8s-devops-platform:latest .

# Tag for registry
docker tag k8s-devops-platform:latest \
  your-registry/k8s-devops-platform:latest

# Push to registry
docker push your-registry/k8s-devops-platform:latest

# For Minikube (use local image)
eval $(minikube docker-env)
docker build -t k8s-devops-platform:latest .

# For Kind (load image into cluster)
kind load docker-image k8s-devops-platform:latest
```

### Step 5: Verify Deployment

```bash
# Check all pods are running
kubectl get pods -n devops-platform

# Check services
kubectl get svc -n devops-platform

# Check ingress
kubectl get ingress -n devops-platform

# Check persistent volumes
kubectl get pv,pvc -n devops-platform

# Check events
kubectl get events -n devops-platform --sort-by='.lastTimestamp'
```

---

## Verification

### Health Checks

```bash
# Port forward to application
kubectl port-forward -n devops-platform svc/app 8000:8000 &

# Test health endpoints
curl http://localhost:8000/health/live
curl http://localhost:8000/health/ready
curl http://localhost:8000/info

# Test API
curl -X POST http://localhost:8000/users \
  -H "Content-Type: application/json" \
  -d '{"name": "Test User", "email": "test@example.com"}'

curl http://localhost:8000/users

# Test metrics
curl http://localhost:8000/metrics | head -20

# Kill port-forward
kill %1
```

### Monitoring Access

```bash
# Prometheus
kubectl port-forward -n devops-platform svc/prometheus 9090:9090 &
# Visit: http://localhost:9090
# Check targets: http://localhost:9090/targets

# Grafana
kubectl port-forward -n devops-platform svc/grafana 3000:3000 &
# Visit: http://localhost:3000
# Login: admin / admin

# Kill port-forwards
kill %1 %2
```

### Application Logs

```bash
# View app logs
kubectl logs -f deployment/app -n devops-platform

# View database logs
kubectl logs -f statefulset/postgres -n devops-platform

# View all events
kubectl get events -n devops-platform -w
```

---

## Argo CD GitOps Setup

### Install Argo CD

```bash
# Create Argo CD namespace
kubectl create namespace argocd

# Install Argo CD
kubectl apply -n argocd -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml

# Wait for Argo CD to be ready
kubectl wait --for=condition=ready pod \
  -l app.kubernetes.io/name=argocd-server \
  -n argocd \
  --timeout=300s

# Access Argo CD UI
kubectl port-forward svc/argocd-server -n argocd 8080:443 &
# Visit: https://localhost:8080
# Login: admin / (get password from secret)

# Get initial password
kubectl get secret argocd-initial-admin-secret -n argocd \
  -o jsonpath="{.data.password}" | base64 -d

# Kill port-forward
kill %1
```

### Configure Git Repository

```bash
# Update the repository URL in argocd/application.yaml
# Change: https://github.com/your-org/k8s-devops-platform

# Apply Argo CD Application
kubectl apply -f argocd/application.yaml

# Check sync status
kubectl get application k8s-devops-platform -n argocd

# View detailed status
argocd app get k8s-devops-platform -n argocd

# If using Argo CD CLI:
argocd login localhost:8080  # Use the port-forward above
argocd app get k8s-devops-platform
```

### Enable Webhooks (Optional)

For automatic syncing on Git push:

```bash
# Get Argo CD webhook URL
kubectl get secret argocd-webhook-secret -n argocd

# Configure in GitHub/GitLab/Gitea repository settings:
# Settings > Webhooks > Add webhook
# URL: https://your-argocd-domain/api/webhook
# Events: Push events
```

---

## Troubleshooting

### Pods Not Starting

```bash
# Check pod status
kubectl describe pod <pod-name> -n devops-platform

# Check events
kubectl get events -n devops-platform

# Check logs
kubectl logs <pod-name> -n devops-platform

# Common issues:
# - Database not ready: wait longer for postgres pod
# - Image pull error: verify image exists and credentials
# - Resource constraints: check node resources with `kubectl top nodes`
```

### Database Connection Issues

```bash
# Test database connectivity
kubectl exec -it postgres-0 -n devops-platform -- \
  psql -U k8sdevops -d k8sdevops -c "SELECT 1"

# Check database credentials
kubectl get secret postgres-credentials -n devops-platform -o yaml

# Verify service DNS
kubectl exec -it deployment/app -n devops-platform -- \
  nslookup postgres.devops-platform.svc.cluster.local
```

### Persistent Volume Issues

```bash
# Check PVC status
kubectl get pvc -n devops-platform

# Describe PVC for details
kubectl describe pvc postgres-pvc -n devops-platform

# Check PV status
kubectl get pv

# Delete and recreate PVC if stuck:
kubectl delete pvc postgres-pvc -n devops-platform
kubectl apply -f k8s/00-namespace-and-secrets.yaml
```

### Ingress Not Working

```bash
# Check ingress status
kubectl get ingress -n devops-platform

# Check ingress controller
kubectl get pods -n ingress-nginx

# Check ingress controller logs
kubectl logs -f deployment/nginx-ingress-controller -n ingress-nginx

# Test DNS resolution (Minikube)
minikube ip  # Add this IP to /etc/hosts: 127.0.0.1 app.local
```

---

## Production Considerations

### Security

1. **Secrets Management**
   - Use External Secrets Operator or Sealed Secrets
   - Never commit credentials to Git
   - Rotate credentials regularly
   - Use different credentials per environment

2. **Network Security**
   - Enable Network Policies (included in `05-network-policies.yaml`)
   - Use TLS/HTTPS everywhere
   - Implement API rate limiting
   - Consider service mesh (Istio/Linkerd)

3. **Access Control**
   - Implement RBAC (Role-Based Access Control)
   - Use least-privilege service accounts
   - Enable pod security policies
   - Audit all API access

4. **Image Security**
   - Use private container registries
   - Sign and verify images
   - Scan images for vulnerabilities (Trivy, Clair)
   - Use specific tags, not `latest`

### Scaling

```bash
# Horizontal Pod Autoscaling (HPA)
kubectl apply -f - <<EOF
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: app-hpa
  namespace: devops-platform
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: app
  minReplicas: 3
  maxReplicas: 10
  metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 70
EOF

# Vertical Pod Autoscaling
# kubectl apply -f https://github.com/kubernetes/autoscaler/releases/tag/vertical-pod-autoscaler-0.14.0
```

### High Availability

1. **Database Replication**
   ```bash
   # PostgreSQL replication setup
   # (Beyond scope of this guide - see PostgreSQL docs)
   ```

2. **Multi-region Deployment**
   ```bash
   # Deploy to multiple regions
   # Use Argo CD with different apps per region
   ```

3. **Disaster Recovery**
   ```bash
   # Regular backups
   kubectl exec postgres-0 -n devops-platform -- \
     pg_dump -U k8sdevops k8sdevops > backup.sql
   ```

### Monitoring and Alerts

1. **Enable Alert Notifications**
   - Configure AlertManager receivers (email, Slack, PagerDuty)
   - See `06-observability-dashboards.yaml` for alert rules

2. **Persistent Storage for Monitoring**
   ```bash
   # Update emptyDir to PersistentVolumeClaim in:
   # - Prometheus (k8s/04-monitoring.yaml)
   # - Grafana (k8s/04-monitoring.yaml)
   ```

3. **Log Aggregation**
   ```bash
   # Install ELK Stack or Loki for log aggregation
   # kubectl apply -f https://github.com/grafana/loki/tree/main/production
   ```

### Cost Optimization

1. **Resource Requests/Limits**
   - Adjust based on actual usage
   - Use Vertical Pod Autoscaler to recommend values

2. **Spot/Preemptible Instances**
   - Use for non-critical workloads
   - AWS: Spot Instances
   - GCP: Preemptible VMs
   - Azure: Spot VMs

3. **Cluster Autoscaling**
   ```bash
   # EKS
   eksctl utils associate-iam-oidc-provider --cluster=k8s-devops-platform --approve
   eksctl create iamserviceaccount --cluster=k8s-devops-platform --name=cluster-autoscaler --attach-policy-arn=...

   # GKE
   gcloud container clusters update k8s-devops-platform --enable-autoscaling --min-nodes=1 --max-nodes=10

   # AKS
   az aks update --resource-group k8s-devops-rg --name k8s-devops-platform --enable-cluster-autoscaling --min-count=1 --max-count=10
   ```

### Compliance and Governance

1. **Network Policies**: Restrict traffic (included)
2. **Pod Security Standards**: Enforce security policies
3. **Resource Quotas**: Limit per-namespace resource usage
4. **Audit Logging**: Enable and monitor API audit logs
5. **Compliance Scanning**: Use tools like Kubesec, Polaris

---

## Deployment Checklist

- [ ] Prerequisites installed (kubectl, Docker, Git)
- [ ] Kubernetes cluster created and configured
- [ ] Cluster has sufficient resources (4 CPU, 8GB RAM minimum)
- [ ] Container registry access configured (if using cloud)
- [ ] Secrets configured (External Secrets Operator or manual)
- [ ] Database deployed and ready
- [ ] Application deployed and ready
- [ ] Ingress configured and accessible
- [ ] Monitoring stack deployed
- [ ] Application endpoints verified
- [ ] Metrics visible in Prometheus
- [ ] Grafana dashboards accessible
- [ ] Logs aggregated and searchable
- [ ] Network Policies applied
- [ ] Backups configured
- [ ] Alerting configured
- [ ] High availability verified

---

## Additional Resources

- [Kubernetes Documentation](https://kubernetes.io/docs/)
- [PostgreSQL on Kubernetes](https://www.postgresql.org/docs/current/sql-syntax.html)
- [Prometheus Documentation](https://prometheus.io/docs/)
- [Grafana Documentation](https://grafana.com/docs/)
- [Argo CD Documentation](https://argo-cd.readthedocs.io/)
- [cert-manager Documentation](https://cert-manager.io/docs/)
- [Kubernetes Best Practices](https://kubernetes.io/docs/concepts/configuration/overview/)
