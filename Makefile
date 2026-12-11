# Desi Khana — Local Dev Commands
# Usage: make <target>

.PHONY: up down logs build clean test-flow

## Start all services
up:
	docker compose up --build -d
	@echo ""
	@echo "✅ Desi Khana is running!"
	@echo ""
	@echo "  API Gateway:          http://localhost:8000/docs"
	@echo "  Order Service:        http://localhost:8001/docs"
	@echo "  Payment Service:      http://localhost:8002/docs"
	@echo "  Notification Service: http://localhost:8003/docs"
	@echo "  Delivery Service:     http://localhost:8004/docs"
	@echo ""
	@echo "Run 'make logs' to watch all service logs"
	@echo "Run 'make test-flow' to place a test order"

## Stop all services
down:
	docker compose down

## Watch logs from all services
logs:
	docker compose logs -f

## Watch logs for a specific service: make logs-s service=order-service
logs-s:
	docker compose logs -f $(service)

## Rebuild everything (use after changing requirements.txt)
build:
	docker compose build --no-cache

## Remove containers AND volumes (clears all DB data — fresh start)
clean:
	docker compose down -v

## Run a complete order flow to test everything works
## Requires: curl and jq
test-flow:
	@echo "── 1. Login and get token ──"
	$(eval TOKEN := $(shell curl -s -X POST http://localhost:8000/auth/login \
		-H 'Content-Type: application/json' \
		-d '{"username":"test_customer_1"}' | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])"))
	@echo "Token: $(TOKEN)"
	@echo ""
	@echo "── 2. Place an order ──"
	$(eval ORDER := $(shell curl -s -X POST http://localhost:8000/orders \
		-H 'Authorization: Bearer $(TOKEN)' \
		-H 'Content-Type: application/json' \
		-d '{"restaurant_id":"restaurant_1","delivery_address":"123 Drottninggatan, Stockholm","items":[{"item_name":"Chicken Biryani","quantity":2,"unit_price":150},{"item_name":"Mango Lassi","quantity":1,"unit_price":60}]}'))
	@echo "Order: $(ORDER)"
	$(eval ORDER_ID := $(shell echo '$(ORDER)' | python3 -c "import sys,json; print(json.load(sys.stdin)['id'])"))
	@echo "Order ID: $(ORDER_ID)"
	@echo ""
	@echo "── 3. Wait 2s for event chain to complete ──"
	@sleep 2
	@echo ""
	@echo "── 4. Check order status ──"
	@curl -s http://localhost:8001/orders/$(ORDER_ID) | python3 -m json.tool
	@echo ""
	@echo "── 5. Check payment ──"
	@curl -s http://localhost:8002/payments/$(ORDER_ID) | python3 -m json.tool
	@echo ""
	@echo "── 6. Check notifications ──"
	@curl -s http://localhost:8003/notifications/order/$(ORDER_ID) | python3 -m json.tool
	@echo ""
	@echo "── 7. Check delivery status ──"
	@curl -s http://localhost:8004/delivery/$(ORDER_ID) | python3 -m json.tool
	@echo ""
	@echo "✅ Full flow complete!"
