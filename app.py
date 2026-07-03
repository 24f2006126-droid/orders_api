from fastapi import FastAPI, Header, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
import base64
import time
import uuid

TOTAL_ORDERS = 55
RATE_LIMIT = 19
WINDOW = 10

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# -----------------------------
# Idempotency
# -----------------------------

idempotency_store = {}

class OrderCreate(BaseModel):
    item: str = "example"


@app.post("/orders", status_code=201)
def create_order(
    order: OrderCreate,
    response: Response,
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
):
    if not idempotency_key:
        raise HTTPException(400, "Missing Idempotency-Key")

    if idempotency_key in idempotency_store:
        return idempotency_store[idempotency_key]

    new_order = {
        "id": str(uuid.uuid4()),
        "item": order.item,
    }

    idempotency_store[idempotency_key] = new_order
    return new_order


# -----------------------------
# Pagination
# -----------------------------

def encode_cursor(index: int):
    return base64.b64encode(str(index).encode()).decode()


def decode_cursor(cursor: Optional[str]):
    if not cursor:
        return 0
    return int(base64.b64decode(cursor).decode())


@app.get("/orders")
def list_orders(limit: int = 10, cursor: Optional[str] = None):

    start = decode_cursor(cursor)
    end = min(start + limit, TOTAL_ORDERS)

    items = [{"id": i} for i in range(start + 1, end + 1)]

    next_cursor = None
    if end < TOTAL_ORDERS:
        next_cursor = encode_cursor(end)

    return {
        "items": items,
        "next_cursor": next_cursor,
    }

@app.get("/")
def root():
    return {"status": "running"}
# -----------------------------
# Rate limiting
# -----------------------------

buckets = {}

@app.middleware("http")
async def rate_limit(request, call_next):

    client = request.headers.get("X-Client-Id")

    if client:

        now = time.time()

        bucket = buckets.setdefault(client, [])

        bucket[:] = [t for t in bucket if now - t < WINDOW]

        if len(bucket) >= RATE_LIMIT:

            retry = WINDOW - (now - bucket[0])

            response = Response(status_code=429)
            response.headers["Retry-After"] = str(int(retry) + 1)
            return response

        bucket.append(now)

    return await call_next(request)