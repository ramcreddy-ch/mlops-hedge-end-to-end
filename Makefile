.PHONY: help setup lint test train serve deploy monitor clean

PYTHON := python3
PIP := pip3
DOCKER := docker
KUBECTL := kubectl
TERRAFORM := terraform

# ──────────────────────────────────────────────────────────────
# Help
# ──────────────────────────────────────────────────────────────

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

# ──────────────────────────────────────────────────────────────
# Development
# ──────────────────────────────────────────────────────────────

setup: ## Install Python dependencies
	$(PIP) install -r training/requirements.txt
	$(PIP) install -r tests/requirements.txt

lint: ## Run linting
	flake8 training/src/ data-pipeline/src/ tests/
	black --check training/src/ data-pipeline/src/ tests/
	isort --check-only training/src/ data-pipeline/src/ tests/

format: ## Auto-format code
	black training/src/ data-pipeline/src/ tests/
	isort training/src/ data-pipeline/src/ tests/

test: ## Run all tests
	pytest tests/ -v --tb=short

test-unit: ## Run unit tests only
	pytest tests/ -v -m "not integration" --tb=short

# ──────────────────────────────────────────────────────────────
# Training
# ──────────────────────────────────────────────────────────────

train-sklearn: ## Train scikit-learn baseline
	$(PYTHON) training/src/train_sklearn.py --config training/configs/hyperparams.yaml

train-tensorflow: ## Train TensorFlow model
	$(PYTHON) training/src/train_tensorflow.py --config training/configs/hyperparams.yaml

train-pytorch: ## Train PyTorch model
	$(PYTHON) training/src/train_pytorch.py --config training/configs/hyperparams.yaml

train-pytorch-gpu: ## Train PyTorch model on GPU (distributed)
	torchrun --nproc_per_node=4 training/src/train_pytorch.py \
		--config training/configs/hyperparams.yaml --distributed

evaluate: ## Evaluate model performance
	$(PYTHON) training/src/evaluate.py

# ──────────────────────────────────────────────────────────────
# Docker
# ──────────────────────────────────────────────────────────────

docker-build-cpu: ## Build CPU training image
	$(DOCKER) build -t mlops-training:cpu -f training/Dockerfile training/

docker-build-gpu: ## Build GPU training image
	$(DOCKER) build -t mlops-training:gpu -f training/Dockerfile.gpu training/

docker-push: ## Push images to ECR
	aws ecr get-login-password --region us-east-1 | $(DOCKER) login --username AWS --password-stdin $(ECR_REPO)
	$(DOCKER) tag mlops-training:cpu $(ECR_REPO)/mlops-training:cpu-latest
	$(DOCKER) push $(ECR_REPO)/mlops-training:cpu-latest

# ──────────────────────────────────────────────────────────────
# Infrastructure
# ──────────────────────────────────────────────────────────────

infra-init: ## Initialize Terraform
	cd infrastructure/terraform && $(TERRAFORM) init

infra-plan: ## Plan infrastructure changes
	cd infrastructure/terraform && $(TERRAFORM) plan -var-file=environments/production.tfvars

infra-apply: ## Apply infrastructure changes
	cd infrastructure/terraform && $(TERRAFORM) apply -var-file=environments/production.tfvars

infra-destroy: ## Destroy infrastructure
	cd infrastructure/terraform && $(TERRAFORM) destroy -var-file=environments/production.tfvars

# ──────────────────────────────────────────────────────────────
# Deployment
# ──────────────────────────────────────────────────────────────

deploy-gpu-plugin: ## Deploy NVIDIA device plugin
	$(KUBECTL) apply -f gpu/nvidia-device-plugin.yaml

deploy-monitoring: ## Deploy monitoring stack
	$(KUBECTL) apply -f monitoring/prometheus/
	$(KUBECTL) apply -f monitoring/grafana/
	$(KUBECTL) apply -f monitoring/alerting/

deploy-serving: ## Deploy model serving
	$(KUBECTL) apply -f serving/kserve/inference-service.yaml

deploy-argocd: ## Deploy ArgoCD application
	$(KUBECTL) apply -f deployment/argocd/

# ──────────────────────────────────────────────────────────────
# Monitoring
# ──────────────────────────────────────────────────────────────

monitor-port-forward: ## Port-forward Grafana dashboard
	$(KUBECTL) port-forward svc/grafana 3000:3000 -n monitoring &
	$(KUBECTL) port-forward svc/prometheus 9090:9090 -n monitoring &

# ──────────────────────────────────────────────────────────────
# Cleanup
# ──────────────────────────────────────────────────────────────

clean: ## Clean build artifacts
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
	rm -rf mlruns/ mlartifacts/ .pytest_cache/
