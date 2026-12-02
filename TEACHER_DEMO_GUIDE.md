# 🎓 AI Repository Doctor - Teacher Demonstration Guide

This guide provides a step-by-step walkthrough to present the **AI-Powered Repository Doctor** to your teacher or evaluation panel.

---

## 📌 Project Overview (What to Say in the Intro)

> *"AI Repository Doctor is a developer platform and automated DevOps intelligence tool. Rather than treating code as static text, it analyzes AST symbol relationships, git commit blast radiuses, and test coverage to diagnose bugs, answer architectural questions, and intercept regressions before code is merged."*

---

## 📦 Sample Repository Details

- **Location on Disk**: `D:\sample-ecommerce-repo`
- **ZIP Archive for UI Upload**: `D:\AI-Repository-Doctor\data\sample-ecommerce-repo.zip`
- **Domain**: An E-Commerce order checkout, tax calculation, discount processing, and stock reservation service with 13 unit tests.
- **Git Commit History**:
  1. `abf524e` — Initial core order and inventory management service
  2. `5a94b9b` — Added `HOLIDAY25` promo code support
  3. `d4de532` — Refactored tax calculation (introduces subtle tax calculation regression)

---

## 🚀 Step-by-Step Live Demo

### Step 1: Start the Servers
Open PowerShell in `D:\AI-Repository-Doctor` and run:
```powershell
# Terminal 1: Backend
.\dev.ps1 backend

# Terminal 2: Frontend
.\dev.ps1 frontend
```
Open your browser at **http://localhost:5173**.

---

### Step 2: Connect the Repository
1. On the UI top-left or navigation, choose **Add / Select Repository**.
2. Either:
   - Enter path: `D:\sample-ecommerce-repo` and click **Add Repository**, or
   - Click **Upload Repository** and select `sample-ecommerce-repo.zip` from `D:\AI-Repository-Doctor\data\`.
3. Click **Index Repository** (builds the Chroma semantic vector store).
4. **Teacher Talking Point**: *"The Doctor uses AST-aware chunking and Chroma vector embeddings to map every function and data model into a queryable semantic index."*

---

### Step 3: Showcase "Ask My Codebase" (RAG Search)
1. Go to the **Ask My Codebase** / **Doctor Chat** tab.
2. Enter this question:
   > *"How does the complete order process coordinate stock reservation and payment authorization?"*
3. **Show Your Teacher**:
   - The Doctor explains the sequence: `OrderService.complete_order` checks stock through `InventoryService.reserve_stock`, calculates totals with tax, and records transactions in `PaymentService`.
   - Point out the exact file references cited by the Doctor.

---

### Step 4: Showcase "I Have a Problem" (AI Diagnosis)
1. Navigate to **I Have a Problem**.
2. Enter this real developer issue:
   > *"Customers are reporting that applying a discount code causes them to be overcharged on tax, and test_apply_discount_percentage is failing with an assertion error."*
3. Click **Diagnose Problem**.
4. **Show Your Teacher**:
   - **Confidence Score**: Evidence-backed percentage score based on retrieved code context.
   - **Root Cause**: The Doctor identifies that `calculate_order_total` in `app/services/order_service.py` is calculating tax on the pre-discount subtotal rather than `taxable_amount`.
   - **Actionable Fix**: Shows the precise diff required to resolve the issue.

---

### Step 5: Showcase "What Changed?" (Blast Radius & Impact Analysis)
1. Navigate to **What Changed?**.
2. Under Commit Diff, set:
   - **From Commit**: `5a94b9b` (or `HEAD~1`)
   - **To Commit**: `d4de532` (or `HEAD`)
3. Click **Analyze Changes**.
4. **Show Your Teacher**:
   - **Changed Files**: `app/services/order_service.py`
   - **Changed Symbols**: Function `calculate_order_total`
   - **Blast Radius**: Shows that `complete_order` and `tests/test_order_service.py::test_apply_discount_percentage` are in the blast radius of this modification!

---

### Step 6: Showcase "Test My Change" (Selective Test Runner)
1. Navigate to **Test My Change**.
2. Click **Run Impacted Tests**.
3. **Show Your Teacher**:
   - Instead of running all 13 tests, the Doctor **intelligently isolates and executes only the affected tests**.
   - It captures the failure in `test_apply_discount_percentage` while protecting against directory traversal attacks via path guardrails.

---

### Step 7: Showcase DevOps Tooling
Explain the DevOps architecture you have integrated:
1. **Docker Containerization**:
   - Show `Dockerfile` (multi-stage Python build with non-root security user `doctor:1001`).
   - Show `docker-compose.yml` orchestrating FastAPI backend, React frontend on Nginx, and persistent data volumes.
2. **GitHub Actions CI/CD**:
   - Show `.github/workflows/ci.yml` (multi-matrix Python 3.11-3.13, Node 20-22).
   - Show `.github/workflows/automated-doctor.yml` (automated PR regression check that outputs markdown to GitHub step summaries).
   - Show `.github/workflows/security-scan.yml` (Bandit SAST and npm security audits).
3. **Developer Automation**:
   - Show `.\dev.ps1 test` running the 27 guardrail test cases in under 2 seconds.
   - Show `.pre-commit-config.yaml` and `pyproject.toml` enforcing code standards.

---

## 🏆 Key Takeaways for High Marks

- **Solves a Real Developer Problem**: Eliminates slow feedback loops by coupling blast-radius detection with selective test execution.
- **Enterprise-Grade Guardrails**: Input validation against non-technical/abusive input and path traversal defenses on test runners.
- **Complete DevOps Lifecycle**: Containerization, CI/CD matrix pipelines, security scanning, and automated regression reporting.
