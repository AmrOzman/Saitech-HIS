.PHONY: up up-pharmacy down logs seed-clean test

up:
	docker compose --profile full up --build -d

up-pharmacy:
	SAITECH_APP_MODE=pharmacy docker compose up --build -d postgres redis backend frontend

down:
	docker compose --profile full down

logs:
	docker compose --profile full logs -f

seed-clean:
	docker compose exec backend python -m app.seeds.clean_seed --reset --confirm-reset

test:
	cd backend && python tests/run_tests.py
