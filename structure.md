# Ledger Project

## Project Structure

```text
.
├── app/                      # Main Django application
│   ├── migrations/            # Database migrations
│   ├── static/                # App-specific static files
│   │   └── app/
│   │       ├── css/           # Stylesheets
│   │       └── js/            # JavaScript files
│   ├── templates/             # HTML templates
│   │   └── app/               # App-specific templates
│   ├── admin.py               # Django admin configuration
│   ├── apps.py                # App configuration
│   ├── context_processors.py  # Custom context processors
│   ├── crypto_utils.py        # Encryption/Decryption utilities
│   ├── email_utils.py         # Email sending utilities
│   ├── forms.py               # Django forms
│   ├── image_utils.py         # Image processing utilities
│   ├── models.py              # Database models
│   ├── tests.py               # Application tests
│   ├── urls.py                # App-level URL routing
│   └── views.py               # View functions and logic
├── project/                   # Project configuration and settings
│   ├── __init__.py
│   ├── settings.py            # Global settings
│   ├── urls.py                # Root URL routing
│   └── wsgi.py                # WSGI entry point for deployment
├── media/                     # User-uploaded files
├── build_files.sh             # Vercel build script
├── manage.py                  # Django management command-line utility
├── requirements.txt           # Project dependencies
├── vercel.json                # Vercel deployment configuration
├── db.sqlite3                 # SQLite database (development)
├── DEPLOYMENT.md              # Deployment instructions
└── README.md                  # Project documentation
```

## Development Commands

- Run server: `python manage.py runserver`
- Migrate DB: `python manage.py migrate`
- Create migrations: `python manage.py makemigrations`
- Create superuser: `python manage.py createsuperuser`
- Run tests: `python manage.py test`
