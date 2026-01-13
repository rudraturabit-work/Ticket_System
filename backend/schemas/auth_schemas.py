from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, EmailStr, Field


class RegisterValidation(BaseModel):
    email: EmailStr
    username: str = Field(..., min_length=3)
    password: str = Field(..., min_length=6)
    confirm_password: str


class LoginValidation(BaseModel):
    email: EmailStr
    password: str


class TicketPriority(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class TicketStatus(str, Enum):
    OPEN = "OPEN"
    IN_PROGRESS = "IN_PROGRESS"
    RESOLVED = "RESOLVED"
    CLOSED = "CLOSED"


class TicketValidation(BaseModel):
    title: str = Field(..., min_length=3, max_length=100)
    description: str = Field(..., min_length=5)
    priority: TicketPriority
    customer_email: Optional[str] = None

class TriggerTicketUpdateValidation(BaseModel):
    ticket_id: int = Field(..., gt=0)
    dept_id: int
    assigned_agent_id: int
    priority: TicketPriority
from pydantic import BaseModel

class TicketStatusUpdateValidation(BaseModel):
    ticket_id: int
    status: TicketStatus
class AdminTicketUpdateValidation(BaseModel):
    ticket_id: int
    priority: Optional[TicketPriority] = None
    status: Optional[TicketStatus] = None
    dept_id: Optional[int] = None
    assigned_agent_id: Optional[int] = None

class TriageTicketCreateValidation(BaseModel):
    customer_id: int
    subject: str
    description: str
    priority: TicketPriority
