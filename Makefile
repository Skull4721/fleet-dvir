.PHONY: up down seed test-backend test-frontend lint

up:            ## start db + api + web
	docker compose up --build -d
	@echo "Web: http://localhost:5173   API docs: http://localhost:8000/docs"

seed:          ## create demo users and trucks
	docker compose exec api python -m app.seed

down:
	docker compose down

test-backend:  ## needs the db container: make up first
	-docker compose exec -T db createdb -U dvir dvir_test 2>/dev/null
	cd backend && DATABASE_URL=postgresql+psycopg://dvir:dvir@localhost:5432/dvir_test pytest --cov

test-frontend:
	cd frontend && npm test

lint:
	cd backend && ruff check .
