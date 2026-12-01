# End-to-End Kubernetes DevOps Platform

A production-grade Kubernetes DevOps platform demonstrating enterprise patterns for container orchestration, deployment automation, monitoring, and failure recovery. This project provides a comprehensive reference implementation for building resilient, observable, and maintainable Kubernetes workloads.

## Project Overview

This project showcases five core capabilities essential to modern DevOps:

- **Zero-Downtime Deployments**: Rolling updates with readiness and liveness probes ensuring seamless application updates
- **Infrastructure as Code**: Terraform-managed infrastructure for reproducible and version-controlled deployments
- **GitOps Deployment**: Argo CD integration for declarative application management with Git as the single source of truth
- **Observability**: Prometheus metrics collection and Grafana visualization for comprehensive platform visibility
- **Failure Recovery**: Automated health checks and self-healing mechanisms enabling resilience without manual intervention
- **Production Patterns**: Security controls, resource management, networking policies, and security best practices

## Architecture Overview

The platform employs a layered architecture designed for reliability, security, and observability:

```
Kubernetes Cluster Architecture
-------------------------------------------------------------

    Ingress Layer
    |- NGINX Ingress Controller
    |- TLS/SSL Termination
    |- HTTP to HTTPS Redirect
    +- Rate Limiting

            v

    Application Layer
    |- 3 Application Replicas (High Availability)
    |- Rolling Update Strategy (Zero Downtime)
    |- Health Probes (Readiness/Liveness)
    |- Resource Limits and Requests
    +- Prometheus Metrics Export

            v

    Data Layer
    |- PostgreSQL StatefulSet
    |- Persistent Volume Storage
    |- Health Probes
    +- Secure Credential Management

            v

    Observability Stack
    |- Prometheus (Metrics Collection)
    |- Grafana (Visualization)
    +- AlertManager (Alert Routing)
```

## Core Components

### Application Layer (FastAPI)

**Location**: `app.py`

The application implements a comprehensive REST API with integrated health checking and observability:

**REST API Endpoints**:
- `GET /` - Home page with developer credit and photo
- `POST /users` - Create a new user record
- `GET /users` - Retrieve all users
- `GET /users/{id}` - Retrieve a specific user by identifier
- `GET /health/live` - Liveness probe endpoint (application process health)
- `GET /health/ready` - Readiness probe endpoint (application and database connectivity)
- `GET /info` - Application metadata and version information
- `GET /database/check` - Database connectivity diagnostics
- `GET /metrics` - Prometheus metrics in OpenMetrics format

**Key Features**:
- PostgreSQL database integration using SQLAlchemy ORM
- Prometheus metrics export for all endpoints
- Comprehensive health check endpoints for Kubernetes integration
- Structured error handling and logging

### Render deployment

The `render.yaml` Blueprint provisions a free Docker web service. To deploy:

1. Create a free PostgreSQL project on [Neon](https://neon.com/) and copy its
   pooled connection string from the **Connect** dialog.
2. Push the Blueprint and application changes to GitHub, sign in to Render,
   and create a Blueprint from this repository.
3. When prompted, enter the Neon connection string as `DATABASE_URL` in Render.
   It contains a password; do not commit it or share it publicly.

Render assigns the web service a public `onrender.com` address. This deploys
the application, not the Kubernetes, Argo CD, or monitoring infrastructure,
and does not migrate data from the existing database.

The user API has no authentication: anyone with the public URL can create and
read user records, including email addresses. Do not store sensitive data in it.
Free Render services sleep after 15 minutes of inactivity. Neon's free database
has no fixed expiry, but pauses when idle and has storage and monthly usage
limits; reaching a compute or transfer limit suspends it until the next billing
period. Render may charge for usage beyond included bandwidth or build limits
when a payment method is present. See [Render's free tier limits](https://render.com/docs/free)
and [Neon's free plan limits](https://neon.com/faqs/free-plan-limits-and-quotas).
Existing AWS resources continue to incur charges until separately removed.

### Database Layer (PostgreSQL)

**Location**: `k8s/01-postgres-statefulset.yaml`

A stateful database deployment with production-grade reliability:

**Configuration**:
- StatefulSet for consistent pod identity and ordering
- Persistent Volume Claims for data durability
- Health probes for automatic failure detection and recovery
- Secure credential management using Kubernetes Secrets
- Connection pooling and statement caching

### Kubernetes Manifests

**Location**: `k8s/`

The platform configuration is split across five modular manifest files:

1. **00-namespace-and-secrets.yaml**: Namespace creation, ConfigMaps, and Secrets
2. **01-postgres-statefulset.yaml**: PostgreSQL database deployment
3. **02-app-deployment.yaml**: Application deployment with zero-downtime patterns
4. **03-ingress.yaml**: Ingress controller configuration with TLS
5. **04-monitoring.yaml**: Prometheus and Grafana monitoring stack

### Infrastructure as Code (Terraform)

**Location**: `terraform/main.tf`

Terraform configuration providing:
- Infrastructure resource generation
- Configuration management and templating
- Deployment automation and orchestration
- Multi-environment support

### GitOps Configuration (Argo CD)

**Location**: `argocd/application.yaml`

Argo CD application definition enabling:
- Declarative application deployment
- Automatic synchronization from Git repository
- Multi-environment support with environment-specific overrides
- Self-healing cluster state management

### Container Image (Dockerfile)

**Location**: `Dockerfile`

Multi-stage build optimized for:
- Minimal image size and attack surface
- Security best practices including non-root user execution
- Fast build times and layer caching optimization

## Five Core Features

### Feature 1: Zero-Downtime Deployments

**Implementation**: `k8s/02-app-deployment.yaml`

This feature ensures that application updates proceed without service interruption through several coordinated mechanisms:

**Rolling Update Strategy**:
- Maximum surge of 1 pod allows gradual replacement of old pods
- Zero unavailable pods ensures at least one pod serves traffic at all times
- Smooth transition between application versions

**Health Probes**:
- **Readiness Probe**: Determines if a pod should receive traffic from the service. Failed probes trigger immediate removal from load balancer without pod restart.
- **Liveness Probe**: Detects if a pod is unresponsive or deadlocked. Failed probes trigger automatic pod restart.
- **Startup Probe**: Provides additional initialization time for slow-starting applications

**Pod Disruption Budget**:
- Maintains minimum of 1 available pod at all times
- Prevents simultaneous eviction of multiple pods during maintenance
- Guarantees service availability during cluster operations

**Graceful Shutdown**:
- 30-second termination grace period allows in-flight requests to complete
- SIGTERM signal gives application time to close connections cleanly
- Pods are removed from service before receiving termination signal

**How It Works**:
```
1. New pod starts with startup probe grace period for initialization
2. Once application is ready, pod joins load balancer (readiness probe passes)
3. Old pod receives SIGTERM, drains remaining connections, shuts down gracefully
4. If readiness probe fails, pod is immediately removed from load balancer
5. If liveness probe fails, pod is automatically restarted
6. Load continues to be served throughout the entire process
```

### Feature 2: Infrastructure as Code

**Implementation**: `terraform/main.tf`

This feature ensures infrastructure is defined declaratively, version-controlled, and reproducible:

**Declarative Infrastructure**:
- All infrastructure defined in Terraform files
- Changes made through code commits rather than manual configuration
- Same infrastructure deployed consistently across environments

**Resource Generation**:
- Automated creation of Kubernetes manifests
- Configuration templates for environment-specific values
- Validation of configuration before deployment

**Configuration Management**:
- Centralized settings for all infrastructure components
- Version-controlled configuration history
- Easy rollback to previous configurations

**Reproducibility**:
- Identical infrastructure deployments across different environments
- Elimination of configuration drift over time
- Disaster recovery through infrastructure reproduction

**Scalability**:
- Simple addition of new resources through Terraform modules
- Easy modification of resource counts and sizes
- Support for multiple environments with consistent patterns

### Feature 3: GitOps Deployment

**Implementation**: `argocd/application.yaml`

This feature establishes Git as the single source of truth for application state:

**Single Source of Truth**:
- Git repository defines desired application state
- Kubernetes cluster maintains actual application state
- Argo CD continuously reconciles desired state with actual state

**Automatic Synchronization**:
- Argo CD monitors Git repository for changes
- Changes detected automatically trigger cluster updates
- No manual deployment commands required

**Self-Healing**:
- Cluster drift detection identifies deviations from Git state
- Automatic reconciliation corrects deviations
- Manual cluster changes are automatically reverted

**Audit Trail**:
- All changes tracked in Git commit history
- Complete accountability for all infrastructure modifications
- Easy identification of when and why changes were made

**Rollback Capability**:
- Simple rollback by reverting commits in Git
- Automatic cluster state correction to previous version
- No manual kubectl commands needed for rollback

**GitOps Workflow**:
```
Developer -> Commits to Git -> Webhook Notification -> Argo CD -> 
kubectl apply -> Kubernetes Cluster Update
```

### Feature 4: Observability

**Implementation**: `k8s/04-monitoring.yaml`

This feature provides comprehensive visibility into platform health and performance:

**Metrics Collection**:
- Prometheus scrapes metrics from all services
- Automatic target discovery and health checking
- Metric collection at regular intervals

**Custom Metrics**:
- Application exports business-relevant metrics
- Custom metrics for application-specific events
- Integration with Prometheus for unified collection

**Visualization Dashboards**:
- Grafana provides comprehensive dashboard visualization
- Pre-built dashboards for common patterns
- Custom dashboard creation for specific requirements

**Service Discovery**:
- Automatic detection of Prometheus scrape targets
- Dynamic target management without configuration changes
- Health checking of discovered targets

**Alerting Foundation**:
- Alert rules configured in Prometheus
- AlertManager handles alert routing and notification
- Extensible alert rules for custom conditions

**Collected Metrics**:
- Request volume by endpoint, method, and status code
- Request latency histogram (p50, p95, p99)
- Error rates and error type distribution
- Database connection count and pool utilization
- System metrics including CPU and memory consumption
- Pod resource usage and limits

### Feature 5: Failure Recovery

**Implementation**: Throughout all manifests

This feature ensures the platform automatically responds to failures and recovers without manual intervention:

**Pod Crash Recovery**:
- Kubernetes detects pod failure through health probes
- Automatic restart of crashed pods with exponential backoff
- Service restored within seconds

**Health Check Failure Recovery**:
- Failed readiness probes trigger immediate removal from load balancer
- Failed liveness probes trigger automatic pod restart
- Application recovers automatically without manual intervention

**Database Unavailability Handling**:
- Application readiness probe reflects database state
- Failed database connectivity removes pod from load balancer
- Automatic recovery when database becomes available again
- No data loss or connection corruption

**Deployment Failure Handling**:
- Failed image pulls prevent pod launch (ImagePullBackOff)
- Kubernetes stops rolling update automatically
- Previous version continues serving traffic
- Automatic rollback available to restore service

**Resource Exhaustion Prevention**:
- Configured resource limits prevent runaway consumption
- Pods exceeding memory limits are killed and restarted
- Pods exceeding CPU limits are throttled
- Node drain prevents cascading failures across cluster

## Getting Started

### System Prerequisites

Ensure the following software is installed and configured on your system:

- Docker or Podman for container management
- Kubernetes cluster (Minikube, Kind, or managed cloud service)
- kubectl configured with appropriate cluster context
- Git for version control
- Terraform for infrastructure provisioning (optional for manual deployment)

### Quick Start: Local Deployment with Minikube

This section provides step-by-step instructions for deploying the platform locally:

```bash
# Step 1: Clone the repository
git clone <repository-url>
cd k8s-devops-platform

# Step 2: Start Minikube with appropriate resources
minikube start --cpus 4 --memory 8192
minikube addons enable ingress
minikube addons enable metrics-server

# Step 3: Build the Docker image using Minikube's Docker daemon
eval $(minikube docker-env)
docker build -t k8s-devops-platform:latest .

# Step 4: Initialize and apply Terraform configuration
terraform init terraform/
terraform apply terraform/

# Step 5: Deploy Kubernetes manifests in correct order
kubectl apply -f k8s/00-namespace-and-secrets.yaml
kubectl apply -f k8s/01-postgres-statefulset.yaml
sleep 30  # Allow time for database initialization

kubectl apply -f k8s/02-app-deployment.yaml
kubectl apply -f k8s/04-monitoring.yaml

# Step 6: Access the application
kubectl port-forward -n devops-platform svc/app 8000:8000
# Application available at http://localhost:8000

# Step 7: Access monitoring tools
kubectl port-forward -n devops-platform svc/prometheus 9090:9090
# Prometheus available at http://localhost:9090

kubectl port-forward -n devops-platform svc/grafana 3000:3000
# Grafana available at http://localhost:3000 (admin/admin)
```

## Deployment Scenarios and Testing

### Scenario 1: Normal Application Update (Zero-Downtime Verification)

This scenario demonstrates the zero-downtime deployment feature:

```bash
# Build a new application version
docker build -t k8s-devops-platform:v1.1 .
eval $(minikube docker-env)
docker build -t k8s-devops-platform:v1.1 .

# Update the deployment to use the new image
kubectl set image deployment/app \
  app=k8s-devops-platform:v1.1 \
  -n devops-platform

# Monitor the rollout progress
kubectl rollout status deployment/app -n devops-platform

# Expected Result
# - Old pods are gradually replaced by new pods
# - Service remains available throughout the update
# - No requests are dropped or failed
# - The deployment completes successfully with zero downtime
```

### Scenario 2: Failed Deployment Recovery (Automatic Rollback)

This scenario demonstrates automatic recovery from deployment failures:

```bash
# Attempt to deploy a broken version with invalid image
kubectl set image deployment/app \
  app=k8s-devops-platform:broken-invalid-tag \
  -n devops-platform

# Monitor the deployment status and pod events
kubectl get pods -n devops-platform
kubectl describe pod -n devops-platform -l app=k8s-devops-platform

# Expected Result
# - Pods enter ImagePullBackOff state due to missing image
# - Kubernetes stops the rolling update automatically
# - Old pods continue serving traffic without interruption
# - Service remains available during the failed deployment
# - Automatic rollback can be triggered if needed

# Manual Rollback
kubectl rollout undo deployment/app -n devops-platform

# Monitor the recovery
kubectl rollout status deployment/app -n devops-platform

# Expected Result
# - Deployment rolls back to previous version
# - Service restored to working state
# - No manual intervention required beyond initiating rollback
```

### Scenario 3: Pod Crash and Recovery

This scenario demonstrates automatic pod restart on failure:

```bash
# Identify a running application pod
kubectl get pods -n devops-platform -l app=k8s-devops-platform

# Delete the pod to simulate a crash
kubectl delete pod -n devops-platform \
  <pod-name> \
  --grace-period=0 --force

# Monitor pod recovery
kubectl get pods -n devops-platform --watch

# Expected Result
# - Pod is immediately deleted
# - Kubernetes automatically creates a replacement pod
# - New pod receives a different name
# - Service continues accepting traffic
# - Pod restart count increments
# - New pod reaches Running state within seconds
```

### Scenario 4: Database Failure and Recovery

This scenario demonstrates graceful handling of database unavailability:

```bash
# Terminal 1: Monitor application readiness
kubectl port-forward -n devops-platform svc/app 8000:8000 &
while true; do 
  curl -s http://localhost:8000/health/ready -w "Status: %{http_code}\n"
  sleep 2
done

# Terminal 2: Simulate database failure by removing database pods
kubectl delete pod -n devops-platform postgres-0 \
  --grace-period=0 --force

# Expected Result in Terminal 1
# - Readiness probes fail (HTTP 503 or 500 status)
# - Service automatically removes pods from load balancer
# - Application logs show database connection errors
# - No requests are routed to the application pods

# Terminal 2: Restore the database
kubectl apply -f k8s/01-postgres-statefulset.yaml

# Expected Result
# - Database pod is recreated
# - Readiness probes resume passing (HTTP 200 status)
# - Service automatically re-adds pod to load balancer
# - Application resumes normal operation
# - Data persistence ensured through persistent volumes
```

## Monitoring and Observability

### Prometheus Metrics Access

Access the Prometheus metrics database and query interface:

```bash
kubectl port-forward -n devops-platform svc/prometheus 9090:9090
# Access at http://localhost:9090
```

**Key Metrics Available**:

- `app_requests_total` - Total HTTP requests by method, endpoint, and status code
- `app_request_duration_seconds` - Request latency histogram with percentile buckets
- `app_errors_total` - Total errors categorized by error type
- `app_database_connections_active` - Number of currently active database connections
- `app_database_connection_errors_total` - Total database connection failures
- `container_memory_usage_bytes` - Pod memory consumption
- `container_cpu_usage_seconds_total` - Pod CPU time

### Grafana Dashboard Access

Access the Grafana visualization platform:

```bash
kubectl port-forward -n devops-platform svc/grafana 3000:3000
# Access at http://localhost:3000
# Login: admin / admin
```

**Available Dashboards**:

- **Application Metrics**: Request rate, latency, error rates, and status distribution
- **Database Performance**: Connection pool status, query latency, transaction count
- **Infrastructure**: Pod resource usage, CPU and memory consumption per pod
- **Deployment History**: Rollout timeline, pod creation/destruction events
- **Health Overview**: Application health status, probe success rates, pod restarts

## Security Implementation

The platform incorporates industry-standard security practices throughout the deployment:

**Container Security**:
- Application runs with non-root user (UID 1000) to minimize privilege escalation risk
- Read-only filesystem can be enabled for further hardening
- Container images built from minimal base images

**Resource Management**:
- CPU and memory limits prevent resource exhaustion attacks
- Resource requests ensure pod scheduling on appropriate nodes
- Prevents cascading failures due to resource consumption

**Network Security**:
- Network policies restrict traffic between components
- Default deny-all ingress policy with explicit allow rules
- Egress policies prevent unauthorized outbound connections

**Credential Management**:
- Database credentials stored in Kubernetes Secrets
- Credentials never hardcoded in manifests or container images
- Secrets can be integrated with external secret managers

**TLS/HTTPS**:
- Ingress configured for TLS/SSL encryption
- Automatic HTTP to HTTPS redirect
- Certificate management through cert-manager (optional)

**Access Control**:
- RBAC configured with least-privilege principles
- Service accounts restricted to minimum required permissions
- Role bindings explicitly grant necessary capabilities

## Failure Scenario Testing

The following test cases verify the platform's resilience to common failure modes:

### Test 1: Readiness Probe Failure Handling

This test verifies that the application gracefully handles database connectivity issues:

```bash
# Stop the database to trigger readiness probe failures
kubectl scale statefulset postgres --replicas=0 -n devops-platform

# Monitor pod status
kubectl get pods -n devops-platform

# Expected Observations
# - Application pods show 0/1 ready status
# - Service automatically stops routing traffic to pods
# - Requests to the application fail fast rather than hang
# - Metric: app_errors_total increments

# Restore the database
kubectl scale statefulset postgres --replicas=1 -n devops-platform

# Expected Recovery
# - Database pod recovers
# - Readiness probes resume passing
# - Pods return to 1/1 ready status
# - Service automatically resumes traffic routing
# - Application returns to normal operation
```

### Test 2: Liveness Probe Failure Handling

This test verifies that the application recovers from hung or unresponsive states:

```bash
# Generate load that may cause database issues
for i in {1..100}; do curl http://localhost:8000/users; done

# Monitor pod status during and after load
kubectl get pods -n devops-platform --watch

# Expected Behavior
# - If liveness probe fails after 3 consecutive failures
# - Pod is automatically restarted by Kubernetes
# - Demonstrates automatic recovery from hung processes
# - Service continues with other pod replicas
```

### Test 3: Rolling Update Without Service Interruption

This test verifies zero-downtime deployment capability:

```bash
# Terminal 1: Monitor continuous health
while true; do 
  curl -s http://localhost:8000/health/ready -w "Status: %{http_code}\n"
  sleep 1
done

# Terminal 2: Trigger a deployment update
kubectl set image deployment/app \
  app=k8s-devops-platform:latest \
  -n devops-platform

# Monitor deployment progress
kubectl rollout status deployment/app -n devops-platform --watch

# Expected Results
# - In Terminal 1: Health checks never fail (all HTTP 200 responses)
# - New pods gradually replace old pods
# - Service remains available throughout update
# - Deployment completes with zero dropped requests
```

## Project Directory Structure

```
k8s-devops-platform/
|
|-- app.py                              # FastAPI application implementation
|-- requirements.txt                    # Python package dependencies
|-- Dockerfile                          # Multi-stage container build
|-- wait-for-it.sh                      # Database initialization script
|
|-- k8s/                                # Kubernetes manifest files
|   |-- 00-namespace-and-secrets.yaml   # Namespace and secret configuration
|   |-- 01-postgres-statefulset.yaml    # PostgreSQL database deployment
|   |-- 02-app-deployment.yaml          # Application with zero-downtime patterns
|   |-- 03-ingress.yaml                 # Ingress controller and TLS config
|   +-- 04-monitoring.yaml              # Prometheus and Grafana stack
|
|-- terraform/                          # Infrastructure as Code
|   +-- main.tf                         # Terraform configuration
|
|-- argocd/                             # GitOps configuration
|   +-- application.yaml                # Argo CD application definition
|
|-- docs/                               # Documentation
|   |-- DEPLOYMENT.md                   # Step-by-step deployment guide
|   |-- TESTING.md                      # Testing scenarios and verification
|   +-- TROUBLESHOOTING.md              # Common issues and solutions
|
+-- README.md                           # This file
```

## Documentation

Comprehensive documentation is available for all aspects of the platform:

- **[DEPLOYMENT.md](docs/DEPLOYMENT.md)** - Complete step-by-step deployment guide for different environments
- **[TESTING.md](docs/TESTING.md)** - Detailed testing scenarios and verification procedures
- **[TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md)** - Common issues, error diagnosis, and solutions

## Extension and Customization

This platform provides a solid foundation that can be extended with:

**Monitoring Enhancements**:
- Additional Prometheus exporters for specialized metrics
- Custom alert rules for application-specific conditions
- Advanced Grafana dashboards with drill-down capabilities

**Deployment Improvements**:
- Multi-region deployment with load balancing
- Advanced autoscaling policies based on custom metrics
- Blue-green or canary deployment strategies

**Network Configuration**:
- Complex network policies for microsegmentation
- Service mesh implementation for advanced traffic management
- Advanced ingress configurations with request routing

**High Availability**:
- Multi-master Kubernetes cluster configuration
- Persistent volume replication across zones
- Database replication for read scaling

## Learning Objectives

This project demonstrates proficiency in several critical DevOps domains:

**Kubernetes Patterns and Best Practices**:
- Deployment patterns for high availability and rolling updates
- StatefulSet configuration for stateful applications
- Service discovery and DNS-based service access
- Ingress configuration for external access

**Production Readiness**:
- Comprehensive health checking with liveness and readiness probes
- Resource management through requests and limits
- Security implementation with RBAC and network policies
- Graceful shutdown and connection draining

**Observability and Monitoring**:
- Metrics collection using Prometheus
- Time-series data visualization with Grafana
- Application instrumentation for custom metrics
- Dashboard creation for operational visibility

**Infrastructure Automation**:
- Infrastructure definition using Terraform
- Version-controlled infrastructure changes
- Multi-environment support through variables
- Automated resource provisioning

**GitOps and Deployment Automation**:
- Declarative application state management with Argo CD
- Git-driven deployments and synchronization
- Automatic cluster state reconciliation
- Rollback capability through Git history

**Failure Scenario Handling**:
- Pod crash recovery and restart policies
- Graceful handling of dependency failures
- Rolling deployment failure prevention
- Resource exhaustion prevention and recovery


