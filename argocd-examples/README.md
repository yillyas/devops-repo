# helm-webapp

A lightweight Helm chart for deploying a static NGINX web application backed by a `ConfigMap`, designed for local Kubernetes testing (Minikube) and GitOps CI/CD demonstrations with Argo CD.

## Directory Structure

```text
helm-webapp/
├── Chart.yaml
├── values.yaml
└── templates/
    ├── _helpers.tpl
    ├── configmap.yaml
    ├── deployment.yaml
    ├── namespace.yaml
    └── service.yaml
```

## Prerequisites

- Kubernetes cluster (e.g., Minikube)
- `kubectl` configured for your target cluster
- `helm` v3+
- Optional: Argo CD installed on the cluster for GitOps reconciliation

## Quick Start (Local Helm)

### 1. Lint and Render Templates
Verify syntax and inspect rendered manifests before deploying:
```bash
helm lint ./helm-webapp
helm template web-demo ./helm-webapp
```

### 2. Install or Upgrade the Release
```bash
helm upgrade --install web-demo ./helm-webapp \
  --namespace dev \
  --create-namespace
```

### 3. Verify the Service Locally
```bash
kubectl port-forward svc/frontend -n dev 8080:80
curl -I http://localhost:8080
```

## Argo CD GitOps Deployment

Point an Argo CD `Application` at `argocd-examples/helm-webapp` in your repository:

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: helm-webapp-dev
  namespace: argocd
spec:
  project: default
  source:
    repoURL: https://github.com/yillyas/devops-repo.git
    targetRevision: main
    path: argocd-examples/helm-webapp
  destination:
    server: https://kubernetes.default.svc
    namespace: dev
  syncPolicy:
    automated:
      prune: true
      selfHeal: true
    syncOptions:
      - CreateNamespace=true
```

## Configuration Parameters (`values.yaml`)

| Parameter | Description | Default |
| :--- | :--- | :--- |
| `namespace` | Target Kubernetes namespace | `dev` |
| `replicaCount` | Number of NGINX pod replicas | `1` |
| `image.repository` | Container image repository | `nginx` |
| `image.tag` | Container image tag | `alpine` |
| `image.pullPolicy` | Image pull policy | `IfNotPresent` |
| `service.type` | Kubernetes Service type (`ClusterIP` or `NodePort`) | `ClusterIP` |
| `service.port` | Exposed Service port | `80` |
| `service.targetPort` | Container target port | `80` |
| `htmlContent` | HTML content mounted into `/usr/share/nginx/html/index.html` | Default HTML snippet |

## Uninstall

```bash
helm uninstall web-demo -n dev
```