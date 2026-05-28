.PHONY: help install dev run build docker-run clean

PORT ?= 8013
IMAGE ?= general-scraper

help: ## Muestra esta ayuda
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-15s\033[0m %s\n", $$1, $$2}'

install: ## Instala las dependencias del proyecto
	pip install -e ".[fbscraper]"

dev: ## Ejecuta el servidor en modo desarrollo (hot reload)
	python -m uvicorn main:app --host 0.0.0.0 --port $(PORT) --reload

run: ## Ejecuta el servidor en modo produccion
	python -m uvicorn main:app --host 0.0.0.0 --port $(PORT)

build: ## Construye la imagen Docker
	docker build -t $(IMAGE) .

docker-run: ## Ejecuta el contenedor Docker
	docker run --rm -p $(PORT):$(PORT) -e PORT=$(PORT) $(IMAGE)

clean: ## Limpia archivos temporales y caches
	@find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	@find . -type f -name "*.pyc" -delete 2>/dev/null || true
