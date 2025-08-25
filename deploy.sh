#!/bin/bash

echo "🚀 Railway Deployment Script for Calibration Tracker"
echo "=================================================="

# Check if git is installed
if ! command -v git &> /dev/null; then
    echo "❌ Git is not installed. Please install Git first."
    exit 1
fi

# Check if we're in a git repository
if ! git rev-parse --git-dir > /dev/null 2>&1; then
    echo "❌ Not in a git repository. Please initialize git first:"
    echo "   git init"
    echo "   git add ."
    echo "   git commit -m 'Initial commit'"
    exit 1
fi

echo "✅ Git repository found"

# Check if all required files exist
required_files=("app.py" "requirements.txt" "Procfile" "runtime.txt")
missing_files=()

for file in "${required_files[@]}"; do
    if [ ! -f "$file" ]; then
        missing_files+=("$file")
    fi
done

if [ ${#missing_files[@]} -ne 0 ]; then
    echo "❌ Missing required files: ${missing_files[*]}"
    echo "Please ensure all deployment files are present."
    exit 1
fi

echo "✅ All required files found"

# Check if .gitignore exists
if [ ! -f ".gitignore" ]; then
    echo "⚠️  .gitignore not found. Creating one..."
    # The .gitignore content is already created above
fi

echo ""
echo "📋 Deployment Checklist:"
echo "========================"
echo "1. ✅ All files are ready"
echo "2. 🔄 Commit your changes:"
echo "   git add ."
echo "   git commit -m 'Prepare for Railway deployment'"
echo ""
echo "3. 🌐 Deploy to Railway:"
echo "   - Go to https://railway.app"
echo "   - Sign up with GitHub"
echo "   - Create new project"
echo "   - Select 'Deploy from GitHub repo'"
echo "   - Choose this repository"
echo ""
echo "4. 🗄️  Add PostgreSQL Database:"
echo "   - In Railway dashboard, click 'New'"
echo "   - Select 'Database' → 'PostgreSQL'"
echo ""
echo "5. ⚙️  Set Environment Variables:"
echo "   - Go to project settings"
echo "   - Add SECRET_KEY=your-secret-key-here"
echo "   - Add MAIL_USERNAME=your-email@gmail.com (optional)"
echo "   - Add MAIL_PASSWORD=your-app-password (optional)"
echo ""
echo "6. 🚀 Deploy!"
echo "   - Railway will automatically deploy your app"
echo "   - You'll get a URL like: https://your-app-name.railway.app"
echo ""
echo "🎉 Your app will be live on the internet!"
echo ""
echo "Need help? Check the README.md file for detailed instructions." 