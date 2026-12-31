# Kubernetes Playbook

Tooling for repos whose product is Kubernetes manifests — plain-YAML GitOps repos
(Argo CD / Flux), and the manifest layer of any app deployed to k8s.

Detection is content-based (`kind:` in YAML), so Helm and Kustomize repos match too;
see the "render first" note in [kubeconform.md](./kubeconform.md).

## Pages

- [yamllint.md](./yamllint.md) — lint all YAML, tuned for kubectl-style manifests
- [kubeconform.md](./kubeconform.md) — schema-validate manifests in CI (K8s + CRD schemas)

