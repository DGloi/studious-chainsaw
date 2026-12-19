# Everything runs in Docker. Needs Docker and make.
.PHONY: build run test

build:
	docker compose build recon

run: build
	docker compose run --rm recon

test: build
	docker compose run --rm recon pytest src
