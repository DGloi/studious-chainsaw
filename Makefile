# Everything runs in Docker, nothing to install on the machine.
.PHONY: build run test

build:
	docker compose build recon

run: build
	docker compose run --rm recon

test: build
	docker compose run --rm recon pytest src
