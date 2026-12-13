# AI-Driven NetDevOps CI/CD Lab (NetBox • GitHub Actions • Gemini AI • Ansible • EVE-NG)

An end-to-end Infrastructure-as-Code (IaC) and NetDevOps automation pipeline that treats network configuration as software—complete with automated AI peer review, dynamic inventory, zero-touch deployment, and one-click Git rollbacks.

## Architecture & Workflow

```text
[NetBox (SSoT)] <── Data Source Sync ──> [GitHub Repo (Intent)]
       │                                         │
       │ Dynamic Inventory                       │ Pull Request (PR)
       ▼                                         ▼
[Self-Hosted Ubuntu Runner] <─────────── [GitHub Actions CI/CD]
       │                                         │
       ├──► 1. Gemini LLM AI Auditor (Reviews CLI diffs & security risks)
       ├──► 2. Ansible Dry-Run (--check --diff validation)
       └──► 3. Ansible Deployment (Pushes verified configs to EVE-NG)
```

## Key Engineering Highlights
* **Single Source of Truth (SSoT):** Integrated **NetBox** as both a dynamic inventory source for Ansible and a consumer of Jinja2 configuration templates synced directly from Git.
* **AI-Assisted Change Governance:** Built a **Gemini LLM** pipeline gate that automatically audits Pull Request diffs for syntax errors, routing misconfigurations, and security risks before human approval.
* **Hybrid Cloud-to-Lab CI/CD:** Deployed a self-hosted **GitHub Actions Runner** on Ubuntu Linux to bridge cloud Git workflows securely with private on-premises **EVE-NG** virtual network topologies without exposing management interfaces to the internet.
* **Safe Change Management & Rollbacks:** Enforced branch protection, pre-merge dry-runs (`--check --diff`), and audited `git revert` rollbacks to eliminate manual CLI drift.

## Repository Structure
* `ansible/inventory/` – NetBox dynamic inventory plugin configuration (`nb_inventory`)
* `ansible/playbooks/` – Idempotent network deployment and verification playbooks
* `ansible/templates/` – Parameterized Jinja2 device configuration templates
* `scripts/` – Python integration with Google Gemini API for automated PR config auditing
* `.github/workflows/` – CI/CD pipeline definitions for validation and deployment
