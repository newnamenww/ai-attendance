from app.services.enrollment_service import EnrollmentService
import os

service = EnrollmentService()

# Example usage
users_to_enroll = [
    {"name": "Vijay", "emp_id": "EMP001", "img": r"C:\Users\Vijay\Downloads\image.jpeg"},
]

for user in users_to_enroll:
    success, msg = service.enroll_user(user['name'], user['emp_id'], user['img'])
    if success:
        print(f"✅ Enrolled {user['name']}")
    else:
        print(f"❌ Failed {user['name']}: {msg}")