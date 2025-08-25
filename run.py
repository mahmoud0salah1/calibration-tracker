#!/usr/bin/env python3
"""
Calibration Tracker - Startup Script
Run this file to start the calibration tracker application
"""

import os
import sys

# Add the current directory to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from app import app, db
except ImportError as e:
    print(f"❌ Import error: {e}")
    print("Make sure all required packages are installed:")
    print("pip install -r requirements.txt")
    sys.exit(1)

if __name__ == '__main__':
    # Set default configuration if not already set
    if not os.getenv('SECRET_KEY'):
        os.environ['SECRET_KEY'] = 'dev-secret-key-change-in-production'
    
    if not os.getenv('DATABASE_URL'):
        os.environ['DATABASE_URL'] = 'sqlite:///calibration_tracker.db'
    
    print("🚀 Starting Calibration Tracker...")
    print("📱 Application will be available at: http://localhost:5000")
    print("🔑 Default admin credentials: Register a new company account")
    print("⏹️  Press Ctrl+C to stop the application")
    print("-" * 50)
    
    try:
        # Initialize database
        with app.app_context():
            db.create_all()
            print("✅ Database initialized successfully")
        
        # Start the application
        app.run(debug=True, host='0.0.0.0', port=5000)
    except KeyboardInterrupt:
        print("\n👋 Calibration Tracker stopped. Goodbye!")
        sys.exit(0)
    except Exception as e:
        print(f"❌ Error starting application: {e}")
        print("Try running: python app.py instead")
        sys.exit(1) 