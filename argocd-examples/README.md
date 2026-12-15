# Argo CD Examples

GitOps deployment examples managed by **Argo CD**, demonstrating both **Helm** chart packaging and **Kustomize** environment overlays (`dev` and `prod`).

## Directory Structure

```text
argocd-examples/
├── helm-webapp/
│   ├── Chart.yaml
│   ├── values.yaml
│   └── templates/
│       ├── _helpers.tpl
│       ├── configmap.yaml
│       ├── deployment.yaml
│       ├── namespace.yaml
│       └── service.yaml
├── kustomize-webapp/
│   ├── base/
│   │   ├── deployment.yaml
│   │   ├── index.html
│   │   ├── kustomization.yaml
│   │   └── service.yaml
│   └── overlays/
│       ├── dev/
│       │   ├── kustomization.yaml
│       │   └── namespace.yaml
│       └── prod/
│           ├── kustomization.yaml
│           └── namespace.yaml
└── README.md
```

## Prerequisites

- Kubernetes cluster (e.g., Minikube)
- `kubectl` configured for your target cluster (includes built-in `kubectl kustomize`)
- `helm` v3+
- Optional: Argo CD installed on the cluster for GitOps reconciliation

---

## 1. Helm Webapp (`helm-webapp`)

### Quick Start (Local Helm)

#### 1. Lint and Render Templates

Verify syntax and inspect rendered manifests before deploying:

```bash
helm lint ./helm-webapp
helm template web-demo ./helm-webapp
```

#### 2. Install or Upgrade the Release

```bash
helm upgrade --install web-demo ./helm-webapp \
  --namespace dev \
  --create-namespace
```

#### 3. Verify the Service Locally

```bash
kubectl port-forward svc/frontend -n dev 8080:80
curl -I http://localhost:8080
```

### Argo CD GitOps Deployment (Helm)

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

### Configuration Parameters (`values.yaml`)

| Parameter | Description | Default |
| :--- | :--- | :--- |
| `namespace.create` | Whether to create the target namespace | `true` |
| `namespace.name` | Target Kubernetes namespace | `webapp-dev` |
| `replicaCount` | Number of NGINX pod replicas | `1` |
| `image.repository` | Container image repository | `nginx` |
| `image.tag` | Container image tag | `alpine` |
| `image.pullPolicy` | Image pull policy | `IfNotPresent` |
| `service.type` | Kubernetes Service type (`ClusterIP` or `NodePort`) | `ClusterIP` |
| `service.port` | Exposed Service port | `80` |
| `service.targetPort` | Container target port | `80` |
| `htmlContent` | HTML content mounted into `/usr/share/nginx/html/index.html` | Default HTML snippet |

### Uninstall (Helm)

```bash
helm uninstall web-demo -n dev
```

---

## 2. Kustomize Webapp (`kustomize-webapp`)

Deploys the same NGINX web application using a shared `base/` and environment-specific `overlays/` (`dev` and `prod`).

- **Base (`kustomize-webapp/base`):**
  - Defines the core `Deployment` (`frontend`), `Service` (`frontend`), and base `index.html`.
  - Uses `configMapGenerator` to build `web-test-html` with an automatic content hash suffix so config updates trigger rolling pod restarts.
- **Overlays (`kustomize-webapp/overlays/`):**
  - **`dev`:** Deploys to `webapp-dev` (`1` replica) and patches `index.html` to display `ENV: DEV` and `Namespace: webapp-dev`. Uses automated sync.
  - **`prod`:** Deploys to `webapp-prod` (`2` replicas) and patches `index.html` to display `ENV: PROD` and `Namespace: webapp-prod`. Uses **manual sync** (no `automated` block under `syncPolicy`) for controlled production rollouts.

### Quick Start (Local Kustomize)

#### 1. Render Overlays Locally

```bash
kubectl kustomize ./kustomize-webapp/overlays/dev
kubectl kustomize ./kustomize-webapp/overlays/prod
```

#### 2. Apply Locally (Optional)

```bash
kubectl apply -k ./kustomize-webapp/overlays/dev
kubectl apply -k ./kustomize-webapp/overlays/prod
```

#### 3. Verify the Services Locally

```bash
kubectl port-forward svc/frontend -n webapp-dev 8081:80
kubectl port-forward svc/frontend -n webapp-prod 8082:80
```

### Argo CD GitOps Deployment (Kustomize)

Deploy separate Argo CD `Application` resources for `dev` (automated sync) and `prod` (manual sync):

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: kustomize-webapp-dev
  namespace: argocd
spec:
  project: default
  source:
    repoURL: https://github.com/yillyas/devops-repo.git
    targetRevision: main
    path: argocd-examples/kustomize-webapp/overlays/dev
  destination:
    server: https://kubernetes.default.svc
    namespace: webapp-dev
  syncPolicy:
    automated:
      prune: true
      selfHeal: true
    syncOptions:
      - CreateNamespace=true
---
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: kustomize-webapp-prod
  namespace: argocd
spec:
  project: default
  source:
    repoURL: https://github.com/yillyas/devops-repo.git
    targetRevision: main
    path: argocd-examples/kustomize-webapp/overlays/prod
  destination:
    server: https://kubernetes.default.svc
    namespace: webapp-prod
  syncPolicy:
    syncOptions:
      - CreateNamespace=true
```

### Uninstall (Kustomize)

```bash
kubectl delete -k ./kustomize-webapp/overlays/dev
kubectl delete -k ./kustomize-webapp/overlays/prod
```