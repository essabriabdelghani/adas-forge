.PHONY: install backend frontend test up
install:
	cd backend && pip install -r requirements-dev.txt
	cd frontend && npm install
backend:
	cd backend && python -m uvicorn app.main:app --reload --port 8000
frontend:
	cd frontend && npm run dev
test:
	cd backend && python -m pytest -q
up:
	docker compose up --build
