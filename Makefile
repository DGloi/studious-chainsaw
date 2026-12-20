# Everything runs in Docker. Needs Docker and make.
.PHONY: build run test

build:
	docker compose build recon mcp_server

run: build
	docker compose run --rm recon

test: build
	docker compose run --rm recon pytest src
	# The MCP container can't write to /app, so pytest keeps no cache there.
	docker compose run --rm mcp_server pytest -p no:cacheprovider src
