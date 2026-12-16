# Kubernetes CI/CD & GitOps Delivery

[![Build and Push Webapp Image](https://github.com/yillyas/devops-repo/actions/workflows/webapp-ci.yaml/badge.svg)](https://github.com/yillyas/devops-repo/actions/workflows/webapp-ci.yaml)

An evolving, hands-on platform engineering lab for exploring CI/CD, container image delivery, Kubernetes orchestration, and declarative GitOps. The repository includes application code, reusable deployment configurations, and practical examples of infrastructure and release automation.

Built by [Yasir Illyas](https://github.com/yillyas) as a practical demonstration of **DevOps, Kubernetes platform engineering, and production-oriented release design**.

**Project status: Active development.** New workloads, container images, image tags, workflows, deployment targets, and tooling may be added as the project evolves. The examples below illustrate the delivery patterns rather than an exhaustive inventory. The repository's workflow definitions and manifests are the source of truth.

## Engineering capabilities demonstrated

- **Continuous integration:** Path-filtered GitHub Actions workflows automate container builds and publishing, while separating pull-request validation from publishing on the default branch.
- **Multi-architecture containers:** Docker Buildx produces images for both `linux/amd64` and `linux/arm64`, supporting conventional Linux servers and ARM-based development environments such as Apple Silicon.
- **Artifact traceability:** GitHub Container Registry (GHCR) hosts build artifacts. Commit-derived tags support traceability, while convenience tags support development workflows. Build caching supports efficient iterative builds.
- **Secure container design:** A multi-stage Python 3.12 Docker build separates dependency installation from the runtime image. The application runs as a non-root user, with registry authentication handled through the workflow's GitHub token.
- **Declarative Kubernetes configuration:** Kustomize reuses a common Deployment and ClusterIP Service while applying environment-specific namespaces, replica counts, image substitutions, and configuration patches.
- **GitOps delivery:** Argo CD Application examples demonstrate automated synchronization, pruning and self-healing in development, and manually controlled synchronization in the production example.
- **Application operability:** FastAPI exposes health and readiness endpoints and renders environment, namespace and version information to make deployments easier to inspect and troubleshoot.

## Architecture

```mermaid
flowchart LR
    A[Developer / Git commit] --> B[GitHub Actions]
    B --> C[Docker Buildx]
    C --> D[Container registry: versioned images]
    G[Git: Kubernetes manifests] --> E[Argo CD]
    E --> F[Development workloads]
    E --> H[Production-style workloads]
    D -->|Image pull| F
    D -.->|Future artifact promotion| H
```

CI and CD have separate responsibilities: GitHub Actions handles container builds and publishing; Argo CD can reconcile Kubernetes resources from Git. The diagram illustrates the delivery model and planned artifact promotion. Individual examples may use different images or configuration approaches; consult the manifests for their actual settings.

## Technology stack

| Area | Implementation |
| --- | --- |
| CI and version control | GitHub Actions, Git |
| Container build and registry | Docker, Buildx, GHCR |
| Application | Python 3.12, FastAPI, Uvicorn, Jinja2 |
| Container orchestration | Kubernetes |
| Declarative configuration | Kustomize, Helm |
| Continuous delivery | Argo CD |
| Local cluster option | Minikube |

## Repository structure (representative)

```text
.
├── .github/
│   └── workflows/
│       └── webapp-ci.yaml           # CI: build, tag, cache, publish
├── src/
│   └── webapp/
│       ├── Dockerfile               # Multi-stage, non-root runtime
│       ├── main.py                  # FastAPI app and health endpoints
│       ├── requirements.txt
│       └── templates/               # Environment-aware HTML
└── argocd-examples/
    ├── helm-webapp/                 # Parameterized Helm chart
    │   ├── Chart.yaml
    │   ├── values.yaml
    │   └── templates/
    ├── kustomize-webapp/
    │   ├── base/                    # Shared Deployment, Service, HTML
    │   └── overlays/
    │       ├── dev/                 # Development configuration
    │       └── prod/                # Production-style configuration
    └── README.md                    # Deployment and Argo CD examples
```

## CI/CD implementation

### Continuous integration

The [GitHub Actions workflow](.github/workflows/webapp-ci.yaml) is triggered by changes under `src/webapp/` on pull requests to `main`, and by application or workflow changes pushed to `main`.

1. Check out the repository and initialize Docker Buildx.
2. Authenticate to GHCR on non-PR events using `GITHUB_TOKEN`, with explicit repository-content and package permissions.
3. Generate image labels and tags through Docker Metadata Action.
4. Build the image for AMD64 and ARM64, using the GitHub Actions build cache.
5. Publish the multi-platform image on pushes to `main`.

The webapp workflow publishes to GHCR. For the available image versions, consult the [package listings](https://github.com/yillyas?tab=packages) and the workflow metadata. Additional workloads and tag strategies may be introduced over time.

**CI execution evidence:** [Live workflow history](https://github.com/yillyas/devops-repo/actions) · [Webapp builds](https://github.com/yillyas/devops-repo/actions/workflows/webapp-ci.yaml).

### GitOps and environment configuration

The Kustomize examples demonstrate a shared workload base and separate environment overlays. The [development overlay](argocd-examples/kustomize-webapp/overlays/dev/) illustrates image substitution, configuration injection and port customization; the [production overlay](argocd-examples/kustomize-webapp/overlays/prod/) illustrates environment-specific scaling and configuration. The documented Argo CD setup contrasts automated development reconciliation with controlled production-style synchronization.

Image names, tags, namespaces, replica counts and ports are defined in the relevant manifests and may change as new examples are added.

The independent [Helm chart](argocd-examples/helm-webapp/) illustrates reusable deployment packaging through values-driven image, namespace, replica, resource and service configuration. Both approaches are documented with Argo CD Application examples in the [deployment guide](argocd-examples/README.md).

## Run it locally: representative webapp example

The commands below illustrate the existing FastAPI example. Check current manifests for namespaces, service names and ports when using newer examples.

### 1. Build and run the FastAPI container

Prerequisites: Git and Docker. Run from the repository root:

```bash
git clone https://github.com/yillyas/devops-repo.git
cd devops-repo

docker build -t gitops-webapp:local ./src/webapp
docker run --rm -p 8080:8080 \
  -e ENV_NAME=LOCAL \
  -e POD_NAMESPACE=local \
  -e APP_VERSION=local \
  gitops-webapp:local
```

In a separate terminal, open [http://localhost:8080](http://localhost:8080) or inspect the application endpoints:

```bash
curl http://localhost:8080/healthz
curl http://localhost:8080/readyz
```

The endpoints return status JSON. The web page displays the configured environment, namespace and version.

### 2. Inspect and deploy the development overlay

Prerequisites: a disposable Kubernetes cluster (for example Minikube), `kubectl` configured for that cluster, and access to pull the GHCR image.

```bash
# Inspect the rendered resources before applying.
kubectl kustomize argocd-examples/kustomize-webapp/overlays/dev

# Deploy and verify the application.
kubectl apply -k argocd-examples/kustomize-webapp/overlays/dev
kubectl rollout status deployment/frontend -n webapp-dev
kubectl get pods,svc -n webapp-dev
kubectl port-forward svc/frontend -n webapp-dev 8081:80
```

In a separate terminal:

```bash
curl http://localhost:8081/healthz
curl http://localhost:8081/readyz
```

### 3. Inspect the alternative deployment packages

```bash
kubectl kustomize argocd-examples/kustomize-webapp/overlays/prod
helm lint argocd-examples/helm-webapp
helm template web-demo argocd-examples/helm-webapp
```

For Argo CD, install it on a test cluster and follow the [GitOps deployment guide](argocd-examples/README.md) to create the Application resources. Use either Argo CD or manual apply for a given workload, rather than having both manage the same resources.

## Engineering decisions and next steps

This is a continuously evolving engineering lab, not a claim of a live production service. The following areas are part of the ongoing development roadmap; consult repository history for the latest implementation status:

- **Release engineering:** immutable image references, controlled artifact promotion, progressive delivery and rollback patterns.
- **CI quality and security:** automated tests, manifest validation, static analysis, dependency and container vulnerability scanning.
- **Workload reliability:** Kubernetes health probes, resource management and scaling policies.
- **Observability and operations:** smoke tests, metrics, alerting and recovery procedures.

## Author

**Yasir Illyas** — Cloud Platform Engineering · Kubernetes · DevOps · Site Reliability Engineering

[GitHub profile](https://github.com/yillyas)
