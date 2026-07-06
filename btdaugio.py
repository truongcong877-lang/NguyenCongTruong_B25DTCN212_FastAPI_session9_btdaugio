import os
import uuid
from enum import Enum

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, Field, field_validator
from typing import Optional, Any
from datetime import datetime

DISABLE_DOCS = os.getenv("DISABLE_DOCS", "false").lower() == "true"

API_KEY = os.getenv("API_KEY")
if not API_KEY:
    raise RuntimeError(
        "API_KEY environment variable is required. "
        "Set it before starting the server: export API_KEY=<your-secret-key>"
    )

api_key_header = APIKeyHeader(name="X-API-Key")


def verify_api_key(key: str = Depends(api_key_header)) -> str:
    if key != API_KEY:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key",
        )
    return key


app = FastAPI(
    docs_url=None if DISABLE_DOCS else "/docs",
    redoc_url=None if DISABLE_DOCS else "/redoc",
    openapi_url=None if DISABLE_DOCS else "/openapi.json",
)

ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "").split(",")
ALLOWED_ORIGINS = [o.strip() for o in ALLOWED_ORIGINS if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["X-API-Key", "Content-Type"],
)

flights_db = [
    {
        "id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
        "flight_number": "VN-213",
        "destination": "Da Nang",
        "available_seats": 45,
        "status": "scheduled",
        "created_at": "2026-07-01T06:00:00Z",
    },
    {
        "id": "b2c3d4e5-f6a7-8901-bcde-f12345678901",
        "flight_number": "VJ-122",
        "destination": "Phu Quoc",
        "available_seats": 12,
        "status": "scheduled",
        "created_at": "2026-07-01T07:30:00Z",
    },
]


class FlightStatus(str, Enum):
    scheduled = "scheduled"
    boarding = "boarding"
    departed = "departed"
    arrived = "arrived"
    cancelled = "cancelled"


class BaseResponse(BaseModel):
    statusCode: int
    message: str
    data: Optional[Any] = None
    error: Optional[Any] = None
    timestamp: str
    path: str


class CreateFlight(BaseModel):
    flight_number: str = Field(min_length=5, max_length=10, pattern=r"^[A-Z]{2}-\d{3,6}$")
    destination: str = Field(min_length=1, max_length=200)
    available_seats: int = Field(ge=1, le=1000)

    @field_validator("destination")
    @classmethod
    def validate_destination(cls, v: str) -> str:
        if not v.replace(" ", "").isalpha():
            raise ValueError("Destination must contain only letters and spaces")
        return v.strip()


def create_response(
    req: Request, statusCode: int, message: str, data: Any = None, error: Any = None
) -> BaseResponse:
    return BaseResponse(
        statusCode=statusCode,
        message=message,
        data=data,
        error=error,
        timestamp=datetime.now().isoformat(),
        path=req.url.path,
    )


@app.get("/flights")
def get_flights(
    req: Request,
    status_filter: Optional[FlightStatus] = None,
    _key: str = Depends(verify_api_key),
):
    if status_filter:
        data = [
            flight
            for flight in flights_db
            if flight["status"] == status_filter.value
        ]
    else:
        data = flights_db

    return create_response(
        req,
        status.HTTP_200_OK,
        "Lấy danh sách chuyến bay thành công!",
        data,
    )


@app.post("/flights", status_code=status.HTTP_201_CREATED)
def create_flight(
    req: Request,
    new_flight: CreateFlight,
    _key: str = Depends(verify_api_key),
):
    for flight in flights_db:
        if flight["flight_number"] == new_flight.flight_number:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "statusCode": 400,
                    "message": "Lỗi: Số hiệu chuyến bay này đã tồn tại trên hệ thống điều hành!",
                    "data": None,
                    "error": "ERR-AIR-01: Flight number conflict in current active schedule database.",
                    "timestamp": datetime.now().isoformat(),
                    "path": req.url.path,
                },
            )

    flight = {
        "id": str(uuid.uuid4()),
        "flight_number": new_flight.flight_number,
        "destination": new_flight.destination,
        "available_seats": new_flight.available_seats,
        "status": "scheduled",
        "created_at": datetime.now().isoformat(),
    }

    flights_db.append(flight)

    return create_response(
        req,
        status.HTTP_201_CREATED,
        "Khởi tạo chuyến bay mới thành công!",
        flight,
    )
