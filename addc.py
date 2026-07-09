import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'project.settings')
django.setup()

from app.models import CustomUser


PASSWORD = "Mouse@123"


def create_customers():
    for i in range(1, 11):
        email = f"a{i}@a.com"

        if CustomUser.objects.filter(email=email).exists():
            print(f"User already exists: {email}")
            continue

        user = CustomUser.objects.create_user(
            username=email,          # if username=email use in your project
            email=email,
            password=PASSWORD,
            user_type=CustomUser.CUSTOMER,
            email_verified=True,
            is_active=True,
        )

        print(f"Created customer: {user.email}")


if __name__ == "__main__":
    create_customers()
    print("\nDone: 10 customer users processed.")