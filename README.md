# Calibration Tracker

A comprehensive web application for managing calibration devices and equipment. Built with Flask, this application helps companies track their calibration schedules, manage device information, and receive timely reminders.

## Features

- **Device Management**: Add, edit, and delete calibration devices
- **Bulk Operations**: Import devices from Excel files, bulk delete functionality
- **Smart Import**: Automatically detects and maps Excel columns
- **Calibration Tracking**: Track calibration dates and due dates
- **Reminder System**: Email notifications for upcoming calibrations
- **User Management**: Company registration and authentication
- **Dashboard**: Overview of devices and upcoming calibrations
- **Export Functionality**: Export device data to CSV

## Deployment on Railway

### Prerequisites
- GitHub account
- Railway account (free at [railway.app](https://railway.app))

### Step 1: Prepare Your Code
1. Make sure all files are committed to your Git repository
2. Ensure you have the following files in your project root:
   - `app.py` (main Flask application)
   - `requirements.txt` (Python dependencies)
   - `Procfile` (Railway deployment configuration)
   - `runtime.txt` (Python version)
   - `.gitignore` (Git ignore rules)

### Step 2: Deploy on Railway

1. **Sign up for Railway**
   - Go to [railway.app](https://railway.app)
   - Sign up with your GitHub account

2. **Create New Project**
   - Click "New Project"
   - Select "Deploy from GitHub repo"
   - Choose your repository

3. **Add PostgreSQL Database**
   - In your project dashboard, click "New"
   - Select "Database" → "PostgreSQL"
   - Railway will automatically set the `DATABASE_URL` environment variable

4. **Set Environment Variables**
   - Go to your project settings
   - Add the following environment variables:
     ```
     SECRET_KEY=your-secret-key-here
     MAIL_USERNAME=your-email@gmail.com
     MAIL_PASSWORD=your-app-password
     ```

5. **Deploy**
   - Railway will automatically deploy your app
   - You'll get a URL like: `https://your-app-name.railway.app`

### Step 3: Configure Email (Optional)
To enable email notifications:
1. Set up Gmail App Password
2. Add email credentials to environment variables
3. Configure email settings in the application

## Local Development

### Installation
```bash
# Clone the repository
git clone <your-repo-url>
cd calibration-tracker

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Set environment variables
export SECRET_KEY="your-secret-key"
export DATABASE_URL="sqlite:///calibration_tracker.db"

# Run the application
python app.py
```

### Environment Variables
- `SECRET_KEY`: Flask secret key for sessions
- `DATABASE_URL`: Database connection string
- `MAIL_USERNAME`: Email username for notifications
- `MAIL_PASSWORD`: Email password for notifications

## Project Structure
```
calibration-tracker/
├── app.py                 # Main Flask application
├── requirements.txt       # Python dependencies
├── Procfile              # Railway deployment config
├── runtime.txt           # Python version
├── .gitignore           # Git ignore rules
├── README.md            # This file
├── templates/           # HTML templates
│   ├── base.html
│   ├── index.html
│   ├── login.html
│   ├── register.html
│   ├── dashboard.html
│   ├── devices.html
│   └── ...
└── static/              # CSS, JS, images
    ├── css/
    └── js/
```

## Technologies Used
- **Backend**: Flask, SQLAlchemy
- **Database**: PostgreSQL (production), SQLite (development)
- **Frontend**: HTML, CSS, JavaScript, Bootstrap
- **Deployment**: Railway
- **Email**: Flask-Mail with Gmail SMTP

## License
This project is open source and available under the MIT License. 