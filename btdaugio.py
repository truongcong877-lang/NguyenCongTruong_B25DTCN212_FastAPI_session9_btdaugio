from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from pydantic import BaseModel, Field
from typing import Optional, Any
from datetime import datetime

app = FastAPI()

flights_db = [
    {"id": 1, "flight_number": "VN-213", "destination": "Da Nang", "available_seats": 45, "status": "scheduled", "created_at": "2026-07-01T06:00:00Z"},
    {"id": 2, "flight_number": "VJ-122", "destination": "Phu Quoc", "available_seats": 12, "status": "scheduled", "created_at": "2026-07-01T07:30:00Z"}
]

class BaseResponse(BaseModel):
    statusCode: int
    message: str
    data: Optional[Any] = None
    error: Optional[Any] = None
    timestamp: str
    path: str

class CreateFlight(BaseModel):
    flight_number: str = Field(min_length=5, max_length=10)
    destination: str = Field(min_length=1)
    available_seats: int = Field(ge=1)

def create_response(req: Request, statusCode: int, message: str, data=None, error=None):
    return BaseResponse(
        statusCode=statusCode,
        message=message,
        data=data,
        error=error,
        timestamp=datetime.now().isoformat(),
        path=req.url.path
    )


def error_response(path: str, statusCode: int, message: str, error=None) -> JSONResponse:
    """Build a JSONResponse using the shared BaseResponse envelope.

    Ensures every error path propagates a consistent, machine-readable body
    instead of FastAPI's default ``{"detail": ...}`` shape.
    """
    payload = BaseResponse(
        statusCode=statusCode,
        message=message,
        data=None,
        error=error,
        timestamp=datetime.now().isoformat(),
        path=path,
    )
    return JSONResponse(status_code=statusCode, content=payload.model_dump())


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    detail = exc.detail
    if isinstance(detail, dict):
        message = detail.get("message", "Đã xảy ra lỗi.")
        error = detail.get("error")
    else:
        message = str(detail)
        error = None
    return error_response(request.url.path, exc.status_code, message, error)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return error_response(
        request.url.path,
        status.HTTP_422_UNPROCESSABLE_ENTITY,
        "Dữ liệu gửi lên không hợp lệ!",
        error=exc.errors(),
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    return error_response(
        request.url.path,
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        "Đã xảy ra lỗi hệ thống không mong muốn!",
        error=f"{type(exc).__name__}: {exc}",
    )


@app.get("/flights")
def get_flights(req: Request, status_filter: Optional[str] = None):
    if status_filter:
        data = [
            flight for flight in flights_db
            if flight["status"] == status_filter
        ]
    else:
        data = flights_db

    return create_response(
        req,
        status.HTTP_200_OK,
        "Lấy danh sách chuyến bay thành công!",
        data
    )


@app.post("/flights", status_code=status.HTTP_201_CREATED)
def create_flight(req: Request, new_flight: CreateFlight):

    for flight in flights_db:
        if flight["flight_number"] == new_flight.flight_number:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": "Lỗi: Số hiệu chuyến bay này đã tồn tại trên hệ thống điều hành!",
                    "error": "ERR-AIR-01: Flight number conflict in current active schedule database.",
                },
            )

    flight = {
        "id": len(flights_db) + 1,
        "flight_number": new_flight.flight_number,
        "destination": new_flight.destination,
        "available_seats": new_flight.available_seats,
        "status": "scheduled",
        "created_at": datetime.now().isoformat()
    }

    flights_db.append(flight)

    return create_response(
        req,
        status.HTTP_201_CREATED,
        "Khởi tạo chuyến bay mới thành công!",
        flight
    )
