# --- 1. IMPORTS ---
# We use relative imports (the '.') because this file is inside the 'backend' folder
from . import database
from .auth import hash_password 
from datetime import datetime

# --- 2. CONNECT TO DATABASE ---
database.connect_to_mongo()

# --- 3. CHECK DATABASE CONNECTION ---
if database.db is None:
    print("Failed to connect to database. Exiting seed script.")
else:
    print("--- Starting Database Seed Script ---")

    # --- 4. RUN ALL SEEDING IN ONE BLOCK ---
    try:
        # --- FIRST, CREATE THE PRE-VERIFIED ADMIN USER ---
        # This user will match your new "Email Verification" flow
        
        print("\nInserting Admin User...")
        users_collection = database.db['users']
        
        # Clear old admin
        users_collection.delete_many({"username": "admin"})
        
        admin_user = {
            "username": "admin",
            "email": "admin@unisched.com", # IMPORTANT: Change this to your *real* Gmail
            "hashed_password": hash_password("admin123"),
            "role": "admin",
            "is_verified": True,  # <-- NEW: This admin is pre-verified
            "is_2fa_enabled": True, # <-- NEW: 2FA is ON by default
            "email_verification_code": None,
            "two_fa_code": None,
            "two_fa_code_expires": None,
            "created_at": datetime.utcnow()
        }
        
        users_collection.insert_one(admin_user)
        print("Pre-verified admin user 'admin' created with password 'admin123'.")

        
        # --- SECOND, CREATE YOUR SAMPLE COURSE DATA ---
        
        print("\nClearing old course data...")
        faculty_collection = database.db['faculty']
        availability_collection = database.db['availability']
        classrooms_collection = database.db['classrooms']
        courses_collection = database.db['courses']
        
        faculty_collection.delete_many({})
        availability_collection.delete_many({})
        classrooms_collection.delete_many({})
        courses_collection.delete_many({})

        # --- Create Faculty ---
        print("Inserting Faculty...")
        faculty_result = faculty_collection.insert_one({
            "name": "Dr. Shehzad Haroon",
            "email": "shehzad.haroon@example.com",
            "department": "Computer Science"
        })
        dr_haroon_id = faculty_result.inserted_id
        print(f"Created Dr. Haroon with ID: {dr_haroon_id}")

        # --- Create Availability ---
        print("Inserting Availability...")
        availability_docs = [
            {"faculty_id": dr_haroon_id, "day": "Monday", "start_time": "09:00", "end_time": "14:00"},
            {"faculty_id": dr_haroon_id, "day": "Wednesday", "start_time": "11:00", "end_time": "16:00"}
        ]
        avail_result = availability_collection.insert_many(availability_docs)
        print(f"Inserted {len(avail_result.inserted_ids)} availability documents.")

        # --- Create Classrooms ---
        print("\nInserting Classrooms...")
        classroom_result = classrooms_collection.insert_one({
            "room_number": "B-301",
            "capacity": 60,
            "type": "Lecture Hall",
            "has_projector": True
        })
        room_b301_id = classroom_result.inserted_id
        print(f"Created Classroom B-301 with ID: {room_b301_id}")

        # --- Create Courses (linked to professors by username) ---
        print("\nInserting Courses...")
        
        # Get all professor usernames from users collection
        professors = list(users_collection.find({"role": "professor"}))
        professor_usernames = [prof["username"] for prof in professors]
        
        if not professor_usernames:
            print("No professors found. Courses will be created but not assigned to any professor.")
            print("Note: When a professor registers and logs in, they can be assigned courses later.")
            professor_usernames = [None]  # Create unassigned courses as fallback
        
        # Create a comprehensive course library with diverse courses
        # Each professor will get a unique subset of courses
        all_courses = []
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
        
        # Assign courses to all professors - each gets a unique subset
        if professor_usernames and professor_usernames[0] is not None:
            num_professors = len(professor_usernames)
            courses_per_professor = 4  # Each professor gets 4 courses
            
            for idx, professor_username in enumerate(professor_usernames):
                # Assign different courses to each professor based on their index
                # This ensures each professor gets unique courses
                start_idx = (idx * courses_per_professor) % len(course_library)
                
                # Get courses for this professor (wrap around if needed)
                professor_courses = []
                for i in range(courses_per_professor):
                    course_idx = (start_idx + i) % len(course_library)
                    course_template = course_library[course_idx].copy()
                    
                    # Create course document
                    course = {
                        "course_code": course_template["course_code"],
                        "course_name": course_template["course_name"],
                        "department": course_template["department"],
                        "professor_username": professor_username,
                        "classroom_id": room_b301_id,
                        "schedule": {
                            "day": course_template["day"],
                            "start_time": course_template["start"],
                            "end_time": course_template["end"]
                        },
                        "students_enrolled": course_template["students"],
                        "status": "active"
                    }
                    professor_courses.append(course)
                    all_courses.append(course)
                
                print(f"Assigned {len(professor_courses)} courses to {professor_username}: {', '.join([c['course_code'] for c in professor_courses])}")
            
            if all_courses:
                course_results = courses_collection.insert_many(all_courses)
                print(f"\nCreated {len(course_results.inserted_ids)} courses total")
                print(f"Courses distributed among {len(professor_usernames)} professor(s)")
                print(f"Each professor has {courses_per_professor} unique courses")
        else:
            # No professors found
            print("No professors found in database.")
            print("Courses will be created automatically when professors register.")

        print("\n--- Database Seeding Complete ---")

    except Exception as e:
        print(f"An error occurred during seeding: {e}")
