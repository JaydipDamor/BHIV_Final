.PHONY: install backend frontend help

help:
	@echo ""
	@echo "  make install    Install dependencies"
	@echo "  make backend    Start API server (port 8000)"
	@echo "  make frontend   Start UI (port 8501)"
	@echo ""

install:
	pip install -r requirements.txt

backend:
	uvicorn api.main:app --reload --host 0.0.0.0 --port 8000

frontend:
	streamlit run frontend/app.py --server.port 8501
