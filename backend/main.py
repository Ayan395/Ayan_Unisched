from fastapi import FastAPI, HTTPException, Depends
from pydantic import BaseModel, EmailStr
from typing import List, Optional
from datetime import datetime, timedelta
from contextlib import asynccontextmanager
from fastapi.middleware.cors import CORSMiddleware 
from fastapi_mail import FastMail, MessageSchema, ConnectionConfig
import random
import string
import time
import traceback

# --- 2. IMPORT DATABASE FUNCTIONS ---
from . import database 
from .database import connect_to_mongo, close_mongo_connection 

from .auth import (
    hash_password, verify_password, create_access_token,
    get_current_user # FIX: Removed non-existent get_current_admin_user
)
from .config import settings 

# --- Pydantic Models ---
class ProfessorRegister(BaseModel):
    username: str
    email: EmailStr
    password: str

class EmailVerify(BaseModel):
    username: str
    code: str

class ResendVerificationCode(BaseModel):
    username: str

class LoginRequest(BaseModel):
    username: str
    password: str

class Token(BaseModel):
    access_token: str
    token_type: str

class UserOut(BaseModel):
    username: str
    email: EmailStr
    role: str
    is_verified: bool
    is_2fa_enabled: bool 

class CourseOut(BaseModel):
    course_code: str
    course_name: str
    department: str
    classroom: Optional[str] = None
    schedule: Optional[dict] = None
    students_enrolled: Optional[int] = 0
    status: Optional[str] = "active"

class ForgotPasswordRequest(BaseModel):
    email: EmailStr

class ResetPasswordRequest(BaseModel):
    email: EmailStr
    code: str
    new_password: str

# --- 3. EMAIL CONFIGURATION (FIXED FOR GMAIL SSL) ---
conf = ConnectionConfig(
    MAIL_USERNAME = settings.MAIL_USERNAME,
    MAIL_PASSWORD = settings.MAIL_PASSWORD,
    MAIL_FROM = settings.MAIL_FROM,
    MAIL_PORT = 465,                    # FORCED TO 465 (SSL port)
    MAIL_SERVER = "smtp.gmail.com",     # FORCED
    MAIL_STARTTLS = False,              # FORCED
    MAIL_SSL_TLS = True                 # FORCED TO TRUE 
)

# --- 4. LIFESPAN MANAGER ---
@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Attempting MongoDB connection...")
    connect_to_mongo()
    print("MongoDB connection successful!")
    yield  
    close_mongo_connection()
    print("MongoDB connection closed.")

# --- MAIN APP INITIALIZATION AND MIDDLEWARE (STRUCTURAL FIX) ---
app = FastAPI(lifespan=lifespan)

# CORS MIDDLEWARE (Fix for Network Error)
origins = [
    "http://localhost",
    "http://localhost:3000", 
    "http://127.0.0.1:3000",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# ----------------------------------------------------

# --- Helper Function to Generate OTP ---
def generate_email_otp(length=6):
    return "".join(random.choices(string.digits, k=length))

# --- API Endpoints ---

# STEP 1: SIGNUP
@app.post("/register/professor", response_model=UserOut)
async def register_professor(user: ProfessorRegister):
    # Ensure database is connected
    if database.db is None:
        database.connect_to_mongo()
    if database.db is None:
        raise HTTPException(status_code=503, detail="Database connection unavailable")
    
    # Check if user already exists
    if database.db.users.find_one({"username": user.username}):
        raise HTTPException(status_code=400, detail="Username already registered")
    if database.db.users.find_one({"email": user.email}):
        raise HTTPException(status_code=400, detail="Email already registered")
        
    # Generate OTP code
    otp = generate_email_otp()
    print(f"Generated OTP for {user.username}: {otp}")  # Debug log
    
    # Create user document with verification code
    # Ensure OTP is a string
    otp_str = str(otp).strip()
    new_user = {
        "username": user.username,
        "email": user.email,
        "hashed_password": hash_password(user.password),
        "role": "professor",
        "is_verified": False, 
        "is_2fa_enabled": False, 
        "email_verification_code": otp_str,  # Explicitly store as string
        "created_at": datetime.utcnow()
    }
    
    print(f"About to insert user {user.username} with verification code: {otp_str} (type: {type(otp_str)})")
    print(f"User document: {new_user}")
    
    # Save user to database FIRST (before sending email)
    try:
        # Insert the user document
        result = database.db.users.insert_one(new_user.copy())  # Use copy to avoid any modification
        inserted_id = result.inserted_id
        print(f"User {user.username} inserted with ID: {inserted_id}")
        print(f"Insert result acknowledged: {result.acknowledged}")
        
        # Immediately verify the code was saved by retrieving the user
        # Use a small delay to ensure write is complete (MongoDB is usually immediate, but just to be safe)
        time.sleep(0.1)  # Small delay to ensure write completion
        
        saved_user = database.db.users.find_one({"_id": inserted_id})
        if saved_user:
            saved_code = saved_user.get("email_verification_code")
            print(f"✓ Verified: Code retrieved from database for {user.username}")
            print(f"  - Stored code: '{saved_code}' (type: {type(saved_code)})")
            print(f"  - Expected code: '{otp_str}' (type: {type(otp_str)})")
            
            if saved_code is None:
                print(f"✗ ERROR: Code is NULL in database!")
                # Try to update it again
                database.db.users.update_one(
                    {"_id": inserted_id},
                    {"$set": {"email_verification_code": otp_str}}
                )
                # Verify again
                saved_user = database.db.users.find_one({"_id": inserted_id})
                saved_code = saved_user.get("email_verification_code") if saved_user else None
                print(f"  After update attempt: Code = '{saved_code}'")
            
            if str(saved_code) != str(otp_str):
                print(f"✗ WARNING: Code mismatch! Expected: '{otp_str}', Got: '{saved_code}'")
                # Force update the code
                database.db.users.update_one(
                    {"_id": inserted_id},
                    {"$set": {"email_verification_code": otp_str}}
                )
                print(f"  Force updated code to: {otp_str}")
            else:
                print(f"✓ SUCCESS: Code matches! Verification code '{saved_code}' is stored in database.")
        else:
            print(f"✗ ERROR: Could not retrieve user after insertion!")
            raise HTTPException(status_code=500, detail="User was not saved to database")
            
    except Exception as e:
        print(f"✗ Error inserting user into database: {e}")
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Error registering user: {str(e)}")
    
    # Send verification email
    message = MessageSchema(
        subject="Verify Your UniSched Account",
        recipients=[user.email], 
        body=f"Welcome to UniSched! Your verification code is: {otp}",
        subtype="plain"
    )
    
    try:
        fm = FastMail(conf)
        await fm.send_message(message)
        print(f"Verification email sent to {user.email} with code: {otp}")
    except Exception as e:
        print(f"Email sending failed: {e}")
        # Don't fail registration if email fails - user can request resend
        # But log the error
        print(f"WARNING: User {user.username} registered but email not sent. Code: {otp}")
    
    # Automatically assign default courses to new professors
    try:
        if new_user["role"] == "professor":
            assign_default_courses_to_professor(user.username)
    except Exception as e:
        print(f"Warning: Could not assign courses to {user.username}: {e}")
        # Don't fail registration if course assignment fails
    
    return UserOut(**new_user)

def assign_default_courses_to_professor(professor_username: str):
    """
    Assigns default sample courses to a newly registered professor.
    This ensures every professor has courses to view in their dashboard.
    """
    try:
        # Ensure database is connected
        if database.db is None:
            database.connect_to_mongo()
        if database.db is None:
            print(f"Warning: Database not available, cannot assign courses to {professor_username}")
            return
        
        # Check if professor already has courses
        existing_courses = list(database.db.courses.find({"professor_username": professor_username}))
        if existing_courses:
            # Professor already has courses, skip assignment
            print(f"Professor {professor_username} already has {len(existing_courses)} courses, skipping default assignment")
            return
        
        # Get a classroom for the courses (use the first available, or create one if none exists)
        classroom = database.db.classrooms.find_one({})
        classroom_id = None
        if classroom:
            classroom_id = classroom["_id"]
        else:
            # Create a default classroom if none exists
            try:
                default_classroom = {
                    "room_number": "B-301",
                    "capacity": 60,
                    "type": "Lecture Hall",
                    "has_projector": True
                }
                classroom_result = database.db.classrooms.insert_one(default_classroom)
                classroom_id = classroom_result.inserted_id
                print(f"Created default classroom for courses")
            except Exception as e:
                print(f"Warning: Could not create default classroom: {e}")
                # Continue without classroom_id
        
        # Course library with diverse courses
        # Assign courses based on username hash to ensure variety
        course_library = [
            # Computer Science Courses
            {"course_code": "CS301", "course_name": "Database Systems", "department": "Computer Science", "day": "Monday", "start": "10:00", "end": "11:30", "students": 150},
            {"course_code": "CS302", "course_name": "Data Structures", "department": "Computer Science", "day": "Tuesday", "start": "09:00", "end": "10:30", "students": 120},
            {"course_code": "CS303", "course_name": "Algorithm Design", "department": "Computer Science", "day": "Wednesday", "start": "11:00", "end": "12:30", "students": 100},
            {"course_code": "CS401", "course_name": "Advanced Programming", "department": "Computer Science", "day": "Thursday", "start": "14:00", "end": "15:30", "students": 80},
            {"course_code": "SE402", "course_name": "Software Engineering", "department": "Computer Science", "day": "Friday", "start": "13:00", "end": "14:30", "students": 90},
            {"course_code": "CS405", "course_name": "Machine Learning", "department": "Computer Science", "day": "Monday", "start": "14:00", "end": "15:30", "students": 110},
            {"course_code": "CS406", "course_name": "Computer Networks", "department": "Computer Science", "day": "Tuesday", "start": "11:00", "end": "12:30", "students": 95},
            {"course_code": "CS407", "course_name": "Operating Systems", "department": "Computer Science", "day": "Wednesday", "start": "09:00", "end": "10:30", "students": 105},
            {"course_code": "CS408", "course_name": "Web Development", "department": "Computer Science", "day": "Thursday", "start": "10:00", "end": "11:30", "students": 130},
            {"course_code": "CS409", "course_name": "Mobile App Development", "department": "Computer Science", "day": "Friday", "start": "09:00", "end": "10:30", "students": 85},
            # Mathematics Courses
            {"course_code": "MATH201", "course_name": "Calculus I", "department": "Mathematics", "day": "Monday", "start": "08:00", "end": "09:30", "students": 200},
            {"course_code": "MATH202", "course_name": "Linear Algebra", "department": "Mathematics", "day": "Tuesday", "start": "10:00", "end": "11:30", "students": 180},
            {"course_code": "MATH301", "course_name": "Discrete Mathematics", "department": "Mathematics", "day": "Wednesday", "start": "13:00", "end": "14:30", "students": 160},
            {"course_code": "MATH302", "course_name": "Probability & Statistics", "department": "Mathematics", "day": "Thursday", "start": "11:00", "end": "12:30", "students": 170},
            # Physics Courses
            {"course_code": "PHYS201", "course_name": "General Physics I", "department": "Physics", "day": "Monday", "start": "13:00", "end": "14:30", "students": 140},
            {"course_code": "PHYS202", "course_name": "General Physics II", "department": "Physics", "day": "Tuesday", "start": "14:00", "end": "15:30", "students": 135},
            {"course_code": "PHYS301", "course_name": "Quantum Mechanics", "department": "Physics", "day": "Wednesday", "start": "10:00", "end": "11:30", "students": 75},
            # Engineering Courses
            {"course_code": "ENG201", "course_name": "Introduction to Engineering", "department": "Engineering", "day": "Thursday", "start": "09:00", "end": "10:30", "students": 190},
            {"course_code": "ENG302", "course_name": "Digital Circuits", "department": "Engineering", "day": "Friday", "start": "11:00", "end": "12:30", "students": 125},
            {"course_code": "ENG303", "course_name": "Signal Processing", "department": "Engineering", "day": "Monday", "start": "11:00", "end": "12:30", "students": 115},
        ]
        
        # Assign unique courses to this professor based on username
        # Use hash of username to determine starting point for course assignment
        username_hash = hash(professor_username) % len(course_library)
        courses_per_professor = 4  # Each professor gets 4 courses
        
        default_courses = []
        for i in range(courses_per_professor):
            course_idx = (username_hash + i) % len(course_library)
            course_template = course_library[course_idx]
            
            course = {
                "course_code": course_template["course_code"],
                "course_name": course_template["course_name"],
                "department": course_template["department"],
                "professor_username": professor_username,
                "classroom_id": classroom_id,
                "schedule": {
                    "day": course_template["day"],
                    "start_time": course_template["start"],
                    "end_time": course_template["end"]
                },
                "students_enrolled": course_template["students"],
                "status": "active"
            }
            default_courses.append(course)
        
        # Insert default courses for this professor
        if default_courses:
            database.db.courses.insert_many(default_courses)
            print(f"Assigned {len(default_courses)} default courses to professor: {professor_username}")
    except Exception as e:
        # Don't fail registration if course assignment fails
        print(f"Warning: Could not assign default courses to {professor_username}: {e}")

# STEP 2: VERIFY
@app.post("/verify-email")
def verify_email(data: EmailVerify):
    # Ensure database is connected
    if database.db is None:
        database.connect_to_mongo()
    if database.db is None:
        raise HTTPException(status_code=503, detail="Database connection unavailable")
    
    # Find user by username
    user = database.db.users.find_one({"username": data.username})
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    
    # Debug: Check what code is stored in database
    stored_code = user.get("email_verification_code")
    print(f"Verification attempt for {data.username}")
    print(f"Stored code in DB: {stored_code} (type: {type(stored_code)})")
    print(f"Provided code: {data.code} (type: {type(data.code)})")
    
    if user.get("is_verified"):
        return {"message": "Email already verified. Please log in."}
    
    # Compare codes (convert both to string to ensure comparison works)
    stored_code_str = str(stored_code) if stored_code is not None else None
    provided_code_str = str(data.code).strip() if data.code else None
    
    if stored_code_str is None:
        raise HTTPException(status_code=400, detail="No verification code found. Please register again or contact support.")
    
    if stored_code_str != provided_code_str:
        print(f"Code mismatch: stored='{stored_code_str}' != provided='{provided_code_str}'")
        raise HTTPException(status_code=400, detail="Invalid verification code. Please check your email and try again.")
    
    # Code matches - verify the user
    try:
        update_result = database.db.users.update_one(
            {"_id": user["_id"]},
            {"$set": {
                "is_verified": True,
                "email_verification_code": None  # Clear the code after verification
            }}
        )
        
        if update_result.modified_count > 0:
            print(f"User {data.username} verified successfully")
            return {"message": "Email verified successfully. You can now log in."}
        else:
            print(f"Warning: User {data.username} verification update did not modify any documents")
            return {"message": "Email verified successfully. You can now log in."}
    except Exception as e:
        print(f"Error updating user verification status: {e}")
        raise HTTPException(status_code=500, detail=f"Error verifying email: {str(e)}")

# RESEND VERIFICATION CODE
@app.post("/resend-verification-code")
async def resend_verification_code(data: ResendVerificationCode):
    """
    Resends the verification code to the user's email.
    Useful if the user didn't receive the email or lost the code.
    """
    # Ensure database is connected
    if database.db is None:
        database.connect_to_mongo()
    if database.db is None:
        raise HTTPException(status_code=503, detail="Database connection unavailable")
    
    # Find user by username
    user = database.db.users.find_one({"username": data.username})
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    
    if user.get("is_verified"):
        return {"message": "Email already verified. Please log in."}
    
    # Generate new OTP code
    otp = generate_email_otp()
    otp_str = str(otp).strip()
    print(f"Resending verification code for {data.username}: {otp_str}")
    
    # Update user with new verification code
    try:
        update_result = database.db.users.update_one(
            {"_id": user["_id"]},
            {"$set": {
                "email_verification_code": otp_str
            }}
        )
        
        print(f"Update result: modified_count={update_result.modified_count}, acknowledged={update_result.acknowledged}")
        
        if update_result.modified_count == 0:
            # Try to check if the code was already the same
            updated_user = database.db.users.find_one({"_id": user["_id"]})
            if updated_user and updated_user.get("email_verification_code") == otp_str:
                print(f"Code was already set to {otp_str}")
            else:
                raise HTTPException(status_code=500, detail="Failed to update verification code.")
        
        # Verify the code was saved
        time.sleep(0.1)  # Small delay
        updated_user = database.db.users.find_one({"_id": user["_id"]})
        if updated_user:
            saved_code = updated_user.get("email_verification_code")
            print(f"✓ Verified: New code saved in database for {data.username}: '{saved_code}'")
            if saved_code != otp_str:
                print(f"✗ WARNING: Code mismatch after update! Expected: '{otp_str}', Got: '{saved_code}'")
        else:
            print(f"✗ ERROR: Could not retrieve user after update!")
        
    except Exception as e:
        print(f"Error updating verification code: {e}")
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Error updating verification code: {str(e)}")
    
    # Send verification email
    message = MessageSchema(
        subject="Verify Your UniSched Account - New Code",
        recipients=[user["email"]], 
        body=f"Your new verification code is: {otp_str}",
        subtype="plain"
    )
    
    try:
        fm = FastMail(conf)
        await fm.send_message(message)
        print(f"Verification email resent to {user['email']} with code: {otp_str}")
        return {"message": f"Verification code has been resent to {user['email']}. Code: {otp_str}"}
    except Exception as e:
        print(f"Email sending failed: {e}")
        # Code was saved but email failed - return the code in response for testing
        return {
            "message": f"Code generated and saved to database. Email sending failed. Your code is: {otp_str}",
            "code": otp_str,
            "note": "This is for testing purposes only. In production, email must be sent."
        }

# DEBUG ENDPOINT: Check verification code in database
@app.get("/debug/verification-code/{username}")
def get_verification_code(username: str):
    """
    DEBUG ENDPOINT: Returns the verification code for a user (for testing only).
    This should be removed or secured in production.
    """
    # Ensure database is connected
    if database.db is None:
        database.connect_to_mongo()
    if database.db is None:
        raise HTTPException(status_code=503, detail="Database connection unavailable")
    
    user = database.db.users.find_one({"username": username})
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    
    return {
        "username": user.get("username"),
        "email": user.get("email"),
        "is_verified": user.get("is_verified", False),
        "email_verification_code": user.get("email_verification_code"),
        "code_type": str(type(user.get("email_verification_code"))),
        "note": "This is a debug endpoint. Remove in production."
    }

# STEP 3: LOGIN
@app.post("/login", response_model=Token)
async def login(form_data: LoginRequest):
    # Ensure database is connected
    if database.db is None:
        database.connect_to_mongo()
    if database.db is None:
        raise HTTPException(status_code=503, detail="Database connection unavailable")
    
    user = database.db.users.find_one({"username": form_data.username})
    
    if not user or not verify_password(form_data.password, user["hashed_password"]):
        raise HTTPException(status_code=401, detail="Incorrect username or password")
        
    if not user["is_verified"]:
        raise HTTPException(status_code=403, detail="Email not verified. Please check your email for a verification code.")
    
    access_token = create_access_token(
        data={"sub": user["username"], "role": user["role"]}
    )
    return {"access_token": access_token, "token_type": "bearer"}

# FORGOT PASSWORD FLOW - STEP 1: Send OTP
@app.post("/forgot-password")
async def forgot_password(data: ForgotPasswordRequest):
    user = database.db.users.find_one({"email": data.email})
    
    if not user:
        raise HTTPException(status_code=404, detail="User with this email not found.")

    otp = generate_email_otp()
    expiry_time = datetime.utcnow() + timedelta(minutes=10)

    database.db.users.update_one(
        {"_id": user["_id"]},
        {"$set": {"reset_code": otp, "reset_code_expires": expiry_time}}
    )
    
    message = MessageSchema(
        subject="UniSched Password Reset Code",
        recipients=[data.email], 
        body=f"Your password reset code is: {otp}\n\nThis code will expire in 10 minutes.",
        subtype="plain"
    )
    
    try:
        fm = FastMail(conf)
        await fm.send_message(message)
    except Exception as e:
        print(f"Password reset email failed: {e}")
        raise HTTPException(status_code=500, detail="Error sending password reset email.")
        
    return {"message": "Password reset code sent to your email."}

# FORGOT PASSWORD FLOW - STEP 2: Verify Code and Reset Password
@app.post("/verify-reset-code")
def verify_reset_code(data: ResetPasswordRequest):
    user = database.db.users.find_one({"email": data.email})
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    if (not user.get("reset_code") or 
        user["reset_code"] != data.code):
        raise HTTPException(status_code=401, detail="Invalid reset code.")
        
    if (not user.get("reset_code_expires") or
        datetime.utcnow() > user["reset_code_expires"]):
        raise HTTPException(status_code=401, detail="Reset code has expired.")
        
    if len(data.new_password) < 6:
        raise HTTPException(status_code=400, detail="New password must be at least 6 characters.")

    new_hashed_password = hash_password(data.new_password)
    
    database.db.users.update_one(
        {"_id": user["_id"]},
        {"$set": {
            "hashed_password": new_hashed_password,
            "reset_code": None, 
            "reset_code_expires": None
        }}
    )
    
    return {"message": "Password reset successfully. You can now log in."}

# --- SECURED ENDPOINT for PORTAL ---
@app.get("/professors/me", response_model=UserOut)
def read_users_me(current_user: UserOut = Depends(get_current_user)):
    """
    Returns the current logged-in user's data (Requires a valid JWT token).
    """
    return current_user

# --- SECURED ENDPOINT for PROFESSOR COURSES ---
@app.get("/professors/me/courses", response_model=List[CourseOut])
def get_professor_courses(current_user: UserOut = Depends(get_current_user)):
    """
    Returns all courses assigned to the current logged-in professor.
    """
    # Ensure database is connected
    if database.db is None:
        database.connect_to_mongo()
    if database.db is None:
        raise HTTPException(status_code=503, detail="Database connection unavailable")
    
    try:
        # Find courses by professor username
        courses = list(database.db.courses.find({"professor_username": current_user["username"]}))
        
        # Convert to response format
        course_list = []
        for course in courses:
            # Get classroom info if available
            classroom_info = None
            if course.get("classroom_id"):
                classroom = database.db.classrooms.find_one({"_id": course["classroom_id"]})
                if classroom:
                    classroom_info = classroom.get("room_number", "Unknown")
            
            # Get schedule info if available
            schedule_info = None
            if course.get("schedule"):
                schedule_info = course["schedule"]
            
            course_data = {
                "course_code": course.get("course_code", "N/A"),
                "course_name": course.get("course_name", "Unknown Course"),
                "department": course.get("department", "Unknown"),
                "classroom": classroom_info,
                "schedule": schedule_info,
                "students_enrolled": course.get("students_enrolled", 0),
                "status": course.get("status", "active")
            }
            course_list.append(course_data)
        
        return course_list
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching courses: {str(e)}")