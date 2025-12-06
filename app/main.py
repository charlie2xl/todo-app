from fastapi import FastAPI, Depends, HTTPException, status
from sqlalchemy.orm import Session
from passlib.context import CryptContext
from .send_mail import send_otp_email
from . import models
from .database import engine, SessionLocal
from .schema import (
    UserCreate, UserResponse, TaskCreate, TaskResponse,
    TaskUpdate, UserLogin, OtpVerify
)
import logging
import traceback

# Configure logging
logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

# Create tables
models.Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Todo Application",
    description="A simple Todo application with user authentication and OTP verification.",
    version="1.0.0",
)

# Ensure tables are created on startup
@app.on_event("startup")
def startup():
    logger.info("Starting up FastAPI application")
    try:
        models.Base.metadata.create_all(bind=engine)
        logger.info("Database tables created/verified successfully")
    except Exception as e:
        logger.error(f"Failed to create database tables: {str(e)}")
        logger.error(f"Traceback: {traceback.format_exc()}")

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# -------------------
# Database dependency
# -------------------
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# -------------------
# Root
# -------------------
@app.get("/")
def read_root():
    return {"message": "Welcome to my todo application!"}

# -------------------
# User Registration (Step 1: Create account)
# -------------------
@app.post("/register/", status_code=status.HTTP_201_CREATED)
def register_user(user: UserCreate, db: Session = Depends(get_db)):
    try:
        logger.info(f"Registering user with email: {user.email}")
        
        # Check if user exists
        existing = db.query(models.User).filter(models.User.email == user.email).first()
        if existing:
            logger.warning(f"User with email {user.email} already exists")
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already registered")

        logger.debug("Email is unique, proceeding with user creation")
        
        # Hash password
        raw_password = user.password[:72]  # bcrypt max length
        hashed_password = pwd_context.hash(raw_password)
        logger.debug("Password hashed successfully")

        # Create user object
        db_user = models.User(
            first_name=user.first_name,
            last_name=user.last_name,
            email=user.email,
            password=hashed_password
        )
        logger.debug(f"User object created: {db_user}")
        
        # Add and commit user
        db.add(db_user)
        logger.debug("User added to session")
        
        db.commit()
        logger.info(f"User registered successfully with ID: {db_user.id}")
        
        db.refresh(db_user)

        response = {
            "id": db_user.id,
            "first_name": db_user.first_name,
            "last_name": db_user.last_name,
            "email": db_user.email,
            "message": "User registered successfully. Please verify your email with OTP."
        }
        logger.info(f"Registration successful: {response}")
        return response
        
    except HTTPException as e:
        logger.error(f"HTTP Exception in register_user: {e.detail}")
        raise
    except Exception as e:
        logger.error(f"Unexpected error in register_user: {str(e)}")
        logger.error(f"Traceback: {traceback.format_exc()}")
        db.rollback()
        logger.info("Database transaction rolled back")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Registration failed: {str(e)}"
        )

# -------------------
# Send OTP (Step 2: Request OTP)
# -------------------
@app.post("/send-otp/")
def send_otp(email: str, db: Session = Depends(get_db)):
    try:
        logger.info(f"Sending OTP for email: {email}")
        
        # Check if user exists
        db_user = db.query(models.User).filter(models.User.email == email).first()
        if not db_user:
            logger.warning(f"User with email {email} not found")
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

        # Delete old OTPs for this user
        old_otps = db.query(models.Otp).filter(models.Otp.user_id == db_user.id).all()
        for old_otp in old_otps:
            db.delete(old_otp)
        db.commit()
        logger.debug(f"Deleted old OTPs for user {db_user.id}")

        # Create new OTP
        code = 123456  # replace with random generator in production
        otp = models.Otp(
            user_id=db_user.id,
            otp_code=code
        )
        logger.debug(f"OTP object created for user {db_user.id}")
        
        db.add(otp)
        db.commit()
        logger.info(f"OTP committed to database for user {db_user.id}")
        
        db.refresh(otp)

        # Send OTP email
        logger.debug(f"Sending OTP email to {db_user.email}")
        send_otp_email(to_email=db_user.email, otp_code=code)
        logger.info(f"OTP email sent successfully to {db_user.email}")

        return {"message": "OTP sent to your email", "email": email}
        
    except HTTPException as e:
        logger.error(f"HTTP Exception in send_otp: {e.detail}")
        raise
    except Exception as e:
        logger.error(f"Unexpected error in send_otp: {str(e)}")
        logger.error(f"Traceback: {traceback.format_exc()}")
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to send OTP: {str(e)}"
        )

# -------------------
# OTP Verification (Step 3: Verify OTP)
# -------------------
@app.post("/verify-otp/")
def verify_otp(data: OtpVerify, db: Session = Depends(get_db)):
    try:
        logger.info(f"Verifying OTP for email: {data.email}")
        
        otp_entry = db.query(models.Otp).join(models.Otp.user).filter(
            models.User.email == data.email,
            models.Otp.otp_code == data.otp
        ).first()
        
        if not otp_entry:
            logger.warning(f"Invalid OTP for email {data.email}")
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid OTP")
        
        logger.info(f"OTP verified successfully for email {data.email}")
        return {
            "message": "OTP verified successfully",
            "user_id": otp_entry.user.id,
            "email": otp_entry.user.email
        }
    except HTTPException as e:
        raise
    except Exception as e:
        logger.error(f"Error in verify_otp: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"OTP verification failed: {str(e)}"
        )

# -------------------
# User Login (Step 4: Login after verification)
# -------------------
@app.post("/login/")
def login(user: UserLogin, db: Session = Depends(get_db)):
    try:
        logger.info(f"Login attempt for email: {user.email}")
        
        db_user = db.query(models.User).filter(models.User.email == user.email).first()
        if not db_user:
            logger.warning(f"User not found: {user.email}")
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
        
        if not pwd_context.verify(user.password[:72], db_user.password):
            logger.warning(f"Invalid password for user: {user.email}")
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
        
        logger.info(f"Login successful for user: {user.email} (ID: {db_user.id})")
        return {
            "message": "Login successful",
            "user_id": db_user.id,
            "email": db_user.email,
            "first_name": db_user.first_name,
            "last_name": db_user.last_name
        }
    except HTTPException as e:
        raise
    except Exception as e:
        logger.error(f"Error in login: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Login failed: {str(e)}"
        )


# -------------------
# Task CRUD
# -------------------
@app.post("/tasks/", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
def create_task(task: TaskCreate, user_id: int, db: Session = Depends(get_db)):
    db_task = models.Task(
        title=task.title,
        description=task.description,
        completed=task.completed,
        owner_id=user_id,
        date=task.date,
        time=task.time
    )
    db.add(db_task)
    db.commit()
    db.refresh(db_task)
    return db_task

@app.get("/tasks/", response_model=list[TaskResponse])
def get_tasks(user_id: int, db: Session = Depends(get_db)):
    tasks = db.query(models.Task).filter(models.Task.owner_id == user_id).all()
    return tasks

@app.get("/tasks/{task_id}", response_model=TaskResponse)
def get_task(task_id: int, db: Session = Depends(get_db)):
    task = db.query(models.Task).filter(models.Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    return task

@app.put("/tasks/{task_id}", response_model=TaskResponse)
def update_task(task_id: int, task: TaskUpdate, db: Session = Depends(get_db)):
    db_task = db.query(models.Task).filter(models.Task.id == task_id).first()
    if not db_task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")

    if task.title is not None:
        db_task.title = task.title
    if task.description is not None:
        db_task.description = task.description
    if task.completed is not None:
        db_task.completed = task.completed
    if task.date is not None:
        db_task.date = task.date
    if task.time is not None:
        db_task.time = task.time

    db.commit()
    db.refresh(db_task)
    return db_task

@app.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: int, db: Session = Depends(get_db)):
    db_task = db.query(models.Task).filter(models.Task.id == task_id).first()
    if not db_task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    db.delete(db_task)
    db.commit()
    return {"message": "Task deleted successfully"}

