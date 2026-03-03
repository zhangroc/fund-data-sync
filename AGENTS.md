# AGENTS.md - Development Guidelines for Fund Data Sync

## Project Overview

This is a Python FastAPI application for fund NAV (Net Asset Value) data synchronization, validation, and monitoring. It fetches fund data from multiple sources, validates quality, and stores in MySQL.

## Technology Stack

- **Framework**: FastAPI + Uvicorn
- **Database**: MySQL (SQLAlchemy async)
- **Data Processing**: Pandas, NumPy
- **Data Validation**: Pydantic
- **Task Scheduling**: APScheduler
- **Testing**: pytest + pytest-asyncio

---

## Commands

### Run the Application

```bash
# Development server with auto-reload
python main.py

# Or via uvicorn
uvicorn main:app --host 0.0.0.0 --port 3390 --reload
```

### Testing

```bash
# Run all tests
pytest

# Run single test file
pytest tests/test_sync_service.py

# Run single test function
pytest tests/test_sync_service.py::test_sync_daily_update

# Run with verbose output
pytest -v

# Run with coverage
pytest --cov=. --cov-report=html
```

### Code Quality

```bash
# Format code (if black/ruff installed)
ruff check . --fix
ruff format .

# Type checking (if mypy installed)
mypy .
```

---

## Code Style Guidelines

### General Conventions

- **Language**: Python 3.12+
- **Async**: Use `async/await` for all I/O operations (database, HTTP)
- **Type Hints**: Always use type hints for function signatures and variables
- **Error Handling**: Use try/except blocks with specific exception types; log errors appropriately

### Naming Conventions

| Element | Convention | Example |
|---------|-----------|---------|
| Functions/Variables | snake_case | `sync_daily_update`, `fund_codes` |
| Classes | PascalCase | `SyncService`, `NavRecord` |
| Constants | UPPER_SNAKE_CASE | `MAX_DAILY_RETURN_WARNING` |
| Enums | PascalCase + Upper values | `TaskStatus.PENDING` |
| Database Tables | snake_case | `data_sync_task` |
| API Endpoints | kebab-case | `/api/v1/dashboard-stats` |

### Imports Organization

Order imports by category with blank lines between:

1. Standard library
2. Third-party packages
3. Local application modules

```python
# Standard library
from datetime import date, datetime
from typing import List, Optional, Dict
import json
import asyncio

# Third-party
from fastapi import APIRouter, Query
from sqlalchemy import text
import pandas as pd

# Local modules
from repository.database import get_async_db
from service.sync_service import SyncService
from models.entities import NavRecord
```

### Pydantic Models

- Use `BaseModel` for request/response schemas
- Use `Field()` for validation and defaults
- Use `Optional[]` for nullable fields
- Use `Enum` classes for fixed values

```python
from pydantic import BaseModel, Field
from enum import Enum

class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"

class NavRecord(BaseModel):
    fund_code: str
    nav: Decimal
    nav_date: date
    source: str
    daily_return: Optional[Decimal] = None
    
    class Config:
        json_encoders = {
            Decimal: lambda v: float(v),
        }
```

### Database Operations

- Use async SQLAlchemy with `get_async_db()` context manager
- Use raw SQL queries via `text()` for complex queries
- Always use parameterized queries to prevent SQL injection

```python
async with get_async_db() as db:
    result = await db.execute(
        text("SELECT * FROM fund WHERE fund_code = :code"),
        {'code': fund_code}
    )
    row = result.fetchone()
```

### API Routes

- Use FastAPI's dependency injection for database
- Return consistent response format using `ResponseModel[T]`
- Use appropriate HTTP status codes
- Document endpoints with docstrings

```python
@router.get("/tasks", response_model=ResponseModel[PaginatedResponse[TaskResponse]])
async def get_tasks(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100)
):
    """Get paginated task list"""
    # implementation
```

### File Structure

```
fund-data-sync/
├── api/              # API schemas (request/response models)
├── config/           # Configuration (settings.py)
├── fetcher/          # Data fetchers (multi-source)
├── models/           # Data entities
├── processor/        # Data cleaning/transformation
├── repository/       # Database operations
├── routes/           # API route handlers
├── scheduler/        # Background task schedulers
├── service/          # Business logic
├── validator/        # Data validation
├── templates/        # Jinja2 templates
├── static/           # CSS/JS files
├── tests/           # Test files
├── main.py          # Application entry point
└── requirements.txt
```

### Error Handling

- Use `HTTPException` for API errors
- Log errors with appropriate context
- Return user-friendly error messages
- Include error details in logs, not in API responses

```python
from fastapi import HTTPException

if not row:
    raise HTTPException(status_code=404, detail="Fund not found")
```

### Logging

- Use `print()` for simple output (as seen in codebase)
- Use structured logging for production

---

## Testing Guidelines

### Test File Organization

- Place tests in `tests/` directory
- Mirror source directory structure
- Name test files as `test_<module>.py`

### Test Functions

- Use `async def test_` for async tests
- Use descriptive test names
- Follow arrange-act-assert pattern

```python
@pytest.mark.asyncio
async def test_sync_daily_update():
    """Test daily update syncs fund data correctly"""
    service = SyncService()
    result = await service.sync_daily_update(fund_codes=["000001"])
    assert result['success'] == 1
```

### Fixtures

- Use pytest fixtures for setup/teardown
- Mark async fixtures with `@pytest.fixture`

---

## Notes

- The `.venv` directory contains the virtual environment
- Configuration is managed via `config/settings.py` and `.env` file
- The app runs on port 3390 by default
- Uses MySQL database with async driver (aiomysql)
