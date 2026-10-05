.PHONY: test server client

test:
	cd server && python -m pytest -q

server:
	cd server && python -m uvicorn app.main:app --host 127.0.0.1 --port 8787

client:
	cd client && flutter run -d web-server --web-hostname 127.0.0.1 --web-port 8791
