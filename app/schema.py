from pydantic import BaseModel, EmailStr, constr
from typing import Optional
from sqlalchemy import Column, Integer, String, Boolean
# -------------------
# User Schemas
# -------------------

class UserBase(BaseModel):
    email: EmailStr
    password: constr(min_length=6)

class UserCreate(UserBase):
    first_name: Optional[str] = None
    last_name: Optional[str] = None

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserResponse(BaseModel):
    id: int
    email: EmailStr
    first_name: Optional[str] = None
    last_name: Optional[str] = None

    class Config:
        orm_mode = True

class OtpVerify(BaseModel):
    email: EmailStr
    otp: str

# -------------------
# Task Schemas
# -------------------

class TaskBase(BaseModel):
    title: str
    description: Optional[str] = None
    completed: bool = False
    date: Optional[str] = None
    time: Optional[str] = None

class TaskCreate(TaskBase):
    pass

class TaskUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    completed: Optional[bool] = None
    date: Optional[str] = None
    time: Optional[str] = None

class TaskResponse(TaskBase):
    id: int
    owner_id: int

    class Config:
        orm_mode = True

