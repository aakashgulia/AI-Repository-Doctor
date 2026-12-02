# Kubernetes Deployment Guide — AI Repository Doctor

This folder contains production-ready Kubernetes manifests for deploying **AI Repository Doctor** on **Docker Desktop Kubernetes**, **Minikube**, **Kind**, or any cloud Kubernetes cluster (EKS / GKE / AKS).

## 1. Build Container Images
```powershell
docker build -t ai-repository-doctor-backend:latest .
docker build -t ai-repository-doctor-frontend:latest --build-arg VITE_API_BASE="" ./frontend
```
*(If using Minikube, run `minikube image load ai-repository-doctor-backend:latest` and `minikube image load ai-repository-doctor-frontend:latest`.)*

## 2. Create Namespace & Secret
```powershell
kubectl apply -f k8s/namespace.yaml
kubectl -n repository-doctor create secret generic doctor-secrets --from-literal=GROQ_API_KEY=your_groq_api_key_here
```

## 3. Deploy Config, Storage, Backend, Frontend & Ingress
```powershell
kubectl apply -f k8s/configmap.yaml
kubectl apply -f k8s/pvc.yaml
kubectl apply -f k8s/backend-deployment.yaml
kubectl apply -f k8s/frontend-deployment.yaml
kubectl apply -f k8s/ingress.yaml
```

## 4. Verify Pods & Access the UI
```powershell
kubectl get pods -n repository-doctor
kubectl get svc -n repository-doctor
```
- **Docker Desktop / Cloud**: Open `http://localhost` (or the `EXTERNAL-IP` of `frontend`).
- **Port-Forward (works everywhere)**:
  ```powershell
  kubectl -n repository-doctor port-forward svc/frontend 8080:80
  ```
  Then open `http://localhost:8080`.
