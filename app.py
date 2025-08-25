from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, send_file
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from flask_mail import Mail, Message
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
import os
from dotenv import load_dotenv
import pandas as pd
from werkzeug.utils import secure_filename
import tempfile
import sys
from sqlalchemy import or_, text

load_dotenv()

app = Flask(__name__)
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'your-secret-key-here')

# Database Configuration for Railway
DATABASE_URL = os.getenv('DATABASE_URL')
if DATABASE_URL and DATABASE_URL.startswith('postgres://'):
    DATABASE_URL = DATABASE_URL.replace('postgres://', 'postgresql://', 1)

app.config['SQLALCHEMY_DATABASE_URI'] = DATABASE_URL or 'sqlite:///calibration_tracker.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Email Configuration (Simplified - Auto Gmail)
app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = os.getenv('MAIL_USERNAME', '')
app.config['MAIL_PASSWORD'] = os.getenv('MAIL_PASSWORD', '')
app.config['MAIL_DEFAULT_SENDER'] = os.getenv('MAIL_USERNAME', 'noreply@calibrationtracker.com')

# File Upload Configuration
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size
app.config['UPLOAD_FOLDER'] = tempfile.gettempdir()

db = SQLAlchemy(app)
mail = Mail(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# Database Models
class Company(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    company_name = db.Column(db.String(100), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    phone = db.Column(db.String(20))
    address = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    # Simple role for RBAC: 'admin' or 'user'
    devices = db.relationship('Device', backref='company', lazy=True)

class Device(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    instrument_name = db.Column(db.String(100), nullable=False)
    serial_number = db.Column(db.String(100), unique=True, nullable=False)
    machine_code = db.Column(db.String(100), nullable=False)
    location = db.Column(db.String(100), nullable=False)
    calibration_parameter = db.Column(db.String(100), nullable=False)
    frequency = db.Column(db.String(50), default='Annually')
    calibration_company = db.Column(db.String(100), nullable=False)
    company_phone = db.Column(db.String(20))
    calibration_date = db.Column(db.DateTime, nullable=False)
    due_date = db.Column(db.DateTime, nullable=False)
    comments = db.Column(db.Text)
    status = db.Column(db.String(20), default='Active')
    company_id = db.Column(db.Integer, db.ForeignKey('company.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

@login_manager.user_loader
def load_user(user_id):
    return Company.query.get(int(user_id))

# Routes
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        company_name = request.form['company_name']
        email = request.form['email']
        password = request.form['password']
        
        # Check if company name already exists
        if Company.query.filter_by(company_name=company_name).first():
            flash(f'Company name "{company_name}" is already registered. Please choose a different name.')
            return redirect(url_for('register'))
        
        # Check if email already exists
        if Company.query.filter_by(email=email).first():
            flash(f'Email "{email}" is already registered. Please use a different email or login.')
            return redirect(url_for('login'))
        
        company = Company(
            company_name=company_name,
            email=email,
            password_hash=generate_password_hash(password)
        )
        
        try:
            db.session.add(company)
            db.session.commit()
            flash('Registration successful! Please login.')
            return redirect(url_for('login'))
        except Exception as e:
            db.session.rollback()
            flash('Registration failed. Please try again with different information.')
            return redirect(url_for('register'))
    
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        company = Company.query.filter_by(email=email).first()
        
        if company and check_password_hash(company.password_hash, password):
            login_user(company)
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid email or password')
    
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))

@app.route('/dashboard')
@login_required
def dashboard():
    devices = Device.query.filter_by(company_id=current_user.id).all()
    today = datetime.now()
    
    # Calculate devices due within 90 days
    due_soon = []
    active_devices = 0
    lab_devices = 0
    
    for device in devices:
        if device.due_date and device.due_date <= today + timedelta(days=90):
            due_soon.append(device)
        
        if device.status == 'Active':
            active_devices += 1
        
        # Count lab devices
        if any(lab_location in device.location for lab_location in ['Laboratory', 'HPLC Lab', 'LC-MS/MS Lab', 'In-Vitro Preparation Lab', 'In-Vivo Preparation Lab']):
            lab_devices += 1
    
    return render_template('dashboard.html', 
                         devices=devices, 
                         due_soon=due_soon, 
                         now=today,
                         active_devices=active_devices,
                         lab_devices=lab_devices)

@app.route('/devices')
@login_required
def devices():
    devices = Device.query.filter_by(company_id=current_user.id).all()
    return render_template('devices.html', devices=devices, now=datetime.now())

@app.route('/devices/add', methods=['GET', 'POST'])
@login_required
def add_device():
    if request.method == 'POST':
        # Calculate due date based on frequency
        calibration_date = datetime.strptime(request.form['calibration_date'], '%Y-%m-%d')
        frequency = request.form['frequency']
        
        if frequency == 'Annually':
            due_date = calibration_date + timedelta(days=365)
        elif frequency == 'Semi-annually':
            due_date = calibration_date + timedelta(days=180)
        elif frequency == 'Quarterly':
            due_date = calibration_date + timedelta(days=90)
        elif frequency == 'Monthly':
            due_date = calibration_date + timedelta(days=30)
        else:
            due_date = calibration_date + timedelta(days=365)
        
        device = Device(
            instrument_name=request.form['instrument_name'],
            serial_number=request.form['serial_number'],
            machine_code=request.form['machine_code'],
            location=request.form['location'],
            calibration_parameter=request.form['calibration_parameter'],
            frequency=frequency,
            calibration_company=request.form['calibration_company'],
            company_phone=request.form['company_phone'],
            calibration_date=calibration_date,
            due_date=due_date,
            comments=request.form['comments'],
            company_id=current_user.id
        )
        
        db.session.add(device)
        db.session.commit()
        
        flash('Device added successfully!')
        return redirect(url_for('devices'))
    
    return render_template('add_device.html')

@app.route('/devices/<int:device_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_device(device_id):
    device = Device.query.get_or_404(device_id)
    
    # Ensure device belongs to current company
    if device.company_id != current_user.id:
        flash('Access denied')
        return redirect(url_for('devices'))
    
    if request.method == 'POST':
        device.instrument_name = request.form['instrument_name']
        device.serial_number = request.form['serial_number']
        device.machine_code = request.form['machine_code']
        device.location = request.form['location']
        device.calibration_parameter = request.form['calibration_parameter']
        device.frequency = request.form['frequency']
        device.calibration_company = request.form['calibration_company']
        device.company_phone = request.form['company_phone']
        device.calibration_date = datetime.strptime(request.form['calibration_date'], '%Y-%m-%d')
        device.comments = request.form['comments']
        
        # Recalculate due date
        if device.frequency == 'Annually':
            device.due_date = device.calibration_date + timedelta(days=365)
        elif device.frequency == 'Semi-annually':
            device.due_date = device.calibration_date + timedelta(days=180)
        elif device.frequency == 'Quarterly':
            device.due_date = device.calibration_date + timedelta(days=90)
        elif device.frequency == 'Monthly':
            device.due_date = device.calibration_date + timedelta(days=30)
        
        db.session.commit()
        flash('Device updated successfully!')
        return redirect(url_for('devices'))
    
    return render_template('edit_device.html', device=device, now=datetime.now())

@app.route('/devices/<int:device_id>/delete', methods=['POST'])
@login_required
def delete_device(device_id):
    device = Device.query.get_or_404(device_id)
    
    if device.company_id != current_user.id:
        flash('Access denied')
        return redirect(url_for('devices'))
    
    db.session.delete(device)
    db.session.commit()
    flash('Device deleted successfully!')
    return redirect(url_for('devices'))

@app.route('/devices/bulk-delete', methods=['POST'])
@login_required
def bulk_delete_devices():
    device_ids = request.form.getlist('device_ids')
    
    if not device_ids:
        flash('No devices selected for deletion', 'warning')
        return redirect(url_for('devices'))
    
    try:
        # Get devices that belong to the current company
        devices_to_delete = Device.query.filter(
            Device.id.in_(device_ids),
            Device.company_id == current_user.id
        ).all()
        
        if not devices_to_delete:
            flash('No valid devices found for deletion', 'warning')
            return redirect(url_for('devices'))
        
        # Store device names for the success message
        device_names = [device.instrument_name for device in devices_to_delete]
        
        # Delete all selected devices
        for device in devices_to_delete:
            db.session.delete(device)
        
        db.session.commit()
        
        # Show success message
        if len(device_names) == 1:
            flash(f'Successfully deleted device: {device_names[0]}', 'success')
        else:
            flash(f'Successfully deleted {len(device_names)} devices', 'success')
            flash(f'Deleted devices: {", ".join(device_names[:5])}{"..." if len(device_names) > 5 else ""}', 'info')
        
    except Exception as e:
        db.session.rollback()
        flash(f'Error during bulk deletion: {str(e)}', 'error')
        print(f"Bulk delete error: {e}")
    
    return redirect(url_for('devices'))

@app.route('/api/devices')
@login_required
def api_devices():
    devices = Device.query.filter_by(company_id=current_user.id).all()
    return jsonify([{
        'id': device.id,
        'instrument_name': device.instrument_name,
        'serial_number': device.serial_number,
        'machine_code': device.machine_code,
        'location': device.location,
        'calibration_parameter': device.calibration_parameter,
        'frequency': device.frequency,
        'calibration_company': device.calibration_company,
        'company_phone': device.company_phone,
        'calibration_date': device.calibration_date.strftime('%Y-%m-%d'),
        'due_date': device.due_date.strftime('%Y-%m-%d'),
        'comments': device.comments,
        'status': device.status
    } for device in devices])

@app.route('/reminders')
@login_required
def reminders():
    today = datetime.now()
    devices = Device.query.filter_by(company_id=current_user.id).all()
    
    lab_devices = []
    other_devices = []
    
    for device in devices:
        if device.due_date and device.due_date <= today + timedelta(days=90):
            device_dict = {
                'id': device.id,
                'instrument_name': device.instrument_name,
                'serial_number': device.serial_number,
                'machine_code': device.machine_code,
                'location': device.location,
                'calibration_parameter': device.calibration_parameter,
                'calibration_company': device.calibration_company,
                'due_date': device.due_date.strftime('%A, %B %d, %Y')
            }
            
            if 'lab' in device.location.lower():
                lab_devices.append(device_dict)
            else:
                other_devices.append(device_dict)
    
    return render_template('reminders.html', lab_devices=lab_devices, other_devices=other_devices)

@app.route('/devices/import', methods=['GET', 'POST'])
@login_required
def import_devices():
    if request.method == 'POST':
        if 'file' not in request.files:
            flash('No file selected')
            return redirect(request.url)
        
        file = request.files['file']
        if file.filename == '':
            flash('No file selected')
            return redirect(request.url)
        
        if not file.filename.endswith(('.xlsx', '.xls')):
            flash('Please upload an Excel file (.xlsx or .xls)')
            return redirect(request.url)
        
        try:
            # Read Excel file with more flexible options
            df = pd.read_excel(file, header=None)  # Read without assuming headers
            
            # Verify DataFrame was loaded correctly
            if df is None:
                flash('Error: Could not read the Excel file. Please check the file format.')
                return redirect(request.url)
            
            # Debug: Print raw DataFrame info
            print(f"DataFrame shape: {df.shape}")
            print(f"Raw data preview:")
            print(df.head())
            
            # Auto-detect headers and data structure
            try:
                # Look for the first row that has meaningful data (not all NaN)
                header_row = 0
                for i in range(min(5, len(df))):  # Check first 5 rows
                    row_data = df.iloc[i]
                    non_nan_count = row_data.notna().sum()
                    if non_nan_count >= 3:  # At least 3 non-empty cells
                        header_row = i
                        break
                
                # If we found a potential header row, use it
                if header_row > 0:
                    # Set the header row and reset the DataFrame
                    df.columns = df.iloc[header_row]
                    df = df.iloc[header_row + 1:].reset_index(drop=True)
                    print(f"Detected header at row {header_row + 1}")
                else:
                    # No clear header found, create generic column names
                    df.columns = [f"Column_{i}" for i in range(len(df.columns))]
                    print("No clear header found, using generic column names")
                
                # Clean column names
                cleaned_columns = []
                for i, col in enumerate(df.columns):
                    if col is None or pd.isna(col):
                        cleaned_columns.append(f"Column_{i}")
                    else:
                        cleaned_columns.append(str(col).strip())
                
                df.columns = cleaned_columns
                print(f"Cleaned columns: {cleaned_columns}")
                
                # Verify columns are now valid
                if len(df.columns) == 0:
                    flash('Error: No valid columns found in the Excel file.')
                    return redirect(request.url)
                    
            except Exception as clean_error:
                print(f"Error cleaning column names: {clean_error}")
                flash(f'Error cleaning column names: {str(clean_error)}')
                return redirect(request.url)
            
            # Convert all columns to string type to avoid type conflicts
            try:
                for col in df.columns:
                    if col is not None:  # Check for None columns
                        df[col] = df[col].astype(str)
                    else:
                        print(f"Warning: Found None column at index {list(df.columns).index(col)}")
            except Exception as col_error:
                print(f"Error converting columns to string: {col_error}")
                flash(f'Error processing columns: {str(col_error)}')
                return redirect(request.url)
            
            # Check if DataFrame has data
            if df.empty:
                flash('The Excel file appears to be empty. Please ensure it contains data.')
                return redirect(request.url)
            
            # Show what columns were found
            try:
                # Create a safe column list manually
                column_list = []
                for col in df.columns:
                    if col is not None:
                        column_list.append(str(col))
                    else:
                        column_list.append("Unknown_Column")
                
                flash(f'Found columns: {", ".join(column_list)}')
                flash(f'Total rows in file: {len(df)}')
            except Exception as col_error:
                print(f"Error getting column list: {col_error}")
                flash(f'Error reading column information: {str(col_error)}')
                return redirect(request.url)
            
            # Show data types and sample values for debugging
            try:
                debug_info = "Data types and sample values:\n"
                for col in df.columns:
                    if col is not None:
                        sample_value = df[col].iloc[0] if len(df) > 0 else "No data"
                        debug_info += f"- {col}: {type(sample_value).__name__} = {sample_value}\n"
                flash(debug_info)
            except Exception as debug_error:
                print(f"Error creating debug info: {debug_error}")
                flash(f'Error creating debug information: {str(debug_error)}')
                return redirect(request.url)
            
            # Try to map columns intelligently based on data content
            column_mapping = {}
            required_fields = {
                'instrument_name': ['instrument name', 'instrument', 'device name', 'device', 'name', 'equipment', 'equipment name', 'tool', 'apparatus'],
                'serial_number': ['serial number', 'serial', 'serial no', 'serial #', 'id', 'device id', 'model number', 'part number', 'asset tag'],
                'machine_code': ['machine code', 'machine', 'code', 'model', 'model number', 'part number', 'asset number', 'equipment code'],
                'location': ['location', 'place', 'department', 'unit', 'area', 'room', 'building', 'floor', 'section', 'lab', 'loaction'],  # Handle typo
                'calibration_parameter': ['calibration parameter', 'parameter', 'calibration', 'specification', 'test', 'measurement', 'range', 'accuracy'],
                'frequency': ['frequency', 'calibration frequency', 'interval', 'period', 'schedule', 'cycle', 'recurrence'],
                'calibration_company': ['calibration company', 'company', 'vendor', 'supplier', 'service provider', 'contractor', 'lab', 'service company'],
                'company_phone': ['company phone', 'phone', 'contact', 'telephone', 'mobile', 'phone number', 'contact number', 'company phone'],
                'calibration_date': ['calibration date', 'date', 'cal date', 'last calibration', 'calibrated on', 'service date', 'maintenance date'],
                'due_date': ['due date', 'next calibration', 'expiry date', 'deadline', 'due'],
                'comments': ['comments', 'comment', 'notes', 'note', 'description', 'remarks', 'details', 'additional info'],
                'status': ['status', 'condition', 'state', 'status']
            }
            
            # Smart column mapping based on content analysis
            try:
                # First, try to map based on column names
                for field, possible_names in required_fields.items():
                    for col in df.columns:
                        if col is not None and str(col).strip():
                            col_lower = str(col).lower().strip()
                            if any(name in col_lower for name in possible_names):
                                column_mapping[field] = col
                                break
                
                # If we still don't have essential fields, try content-based mapping
                essential_fields = ['instrument_name', 'serial_number', 'calibration_date']
                missing_essential = [field for field in essential_fields if field not in column_mapping]
                
                if missing_essential:
                    print("Trying content-based column mapping...")
                    
                    # Analyze first few rows to find patterns
                    sample_rows = df.head(10)
                    
                    # Look for serial number pattern (alphanumeric, usually longer than other fields)
                    if 'serial_number' not in column_mapping:
                        for col in df.columns:
                            if col not in column_mapping.values():
                                sample_values = sample_rows[col].dropna()
                                if len(sample_values) > 0:
                                    # Check if this looks like serial numbers
                                    avg_length = sample_values.astype(str).str.len().mean()
                                    if avg_length > 5:  # Serial numbers are usually longer
                                        column_mapping['serial_number'] = col
                                        print(f"Mapped serial_number to {col} based on content length")
                                        break
                    
                    # Look for instrument names (usually text, not too long)
                    if 'instrument_name' not in column_mapping:
                        for col in df.columns:
                            if col not in column_mapping.values():
                                sample_values = sample_rows[col].dropna()
                                if len(sample_values) > 0:
                                    # Check if this looks like instrument names
                                    avg_length = sample_values.astype(str).str.len().mean()
                                    if 3 < avg_length < 50:  # Reasonable length for names
                                        column_mapping['instrument_name'] = col
                                        print(f"Mapped instrument_name to {col} based on content length")
                                        break
                    
                    # Look for dates (try to parse as dates)
                    if 'calibration_date' not in column_mapping:
                        for col in df.columns:
                            if col not in column_mapping.values():
                                sample_values = sample_rows[col].dropna()
                                if len(sample_values) > 0:
                                    # Try to parse as dates
                                    try:
                                        test_date = pd.to_datetime(sample_values.iloc[0])
                                        column_mapping['calibration_date'] = col
                                        print(f"Mapped calibration_date to {col} based on date content")
                                        break
                                    except:
                                        continue
                
                # Fill in other fields with best guesses
                if 'machine_code' not in column_mapping:
                    for col in df.columns:
                        if col not in column_mapping.values():
                            column_mapping['machine_code'] = col
                            break
                
                if 'location' not in column_mapping:
                    # Look for the "S>N>" column or any other potential location column
                    for col in df.columns:
                        if col not in column_mapping.values():
                            # Skip the "S>N>" column as it's likely not a location
                            if col != 'S>N>' and not col.startswith('Unnamed'):
                                column_mapping['location'] = col
                                break
                    # If still no location, use the first available column
                    if 'location' not in column_mapping:
                        for col in df.columns:
                            if col not in column_mapping.values():
                                column_mapping['location'] = col
                                break
                
                if 'calibration_parameter' not in column_mapping:
                    for col in df.columns:
                        if col not in column_mapping.values():
                            column_mapping['calibration_parameter'] = col
                            break
                
                if 'frequency' not in column_mapping:
                    for col in df.columns:
                        if col not in column_mapping.values():
                            column_mapping['frequency'] = col
                            break
                
                if 'calibration_company' not in column_mapping:
                    for col in df.columns:
                        if col not in column_mapping.values():
                            column_mapping['calibration_company'] = col
                            break
                
                if 'company_phone' not in column_mapping:
                    for col in df.columns:
                        if col not in column_mapping.values():
                            column_mapping['company_phone'] = col
                            break
                
                if 'comments' not in column_mapping:
                    for col in df.columns:
                        if col not in column_mapping.values():
                            column_mapping['comments'] = col
                            break
                
                if 'status' not in column_mapping:
                    for col in df.columns:
                        if col not in column_mapping.values():
                            column_mapping['status'] = col
                            break
                
            except Exception as mapping_error:
                print(f"Error during column mapping: {mapping_error}")
                flash(f'Error mapping columns: {str(mapping_error)}')
                return redirect(request.url)
            
            # Show mapping for user confirmation
            mapping_info = "Column mapping detected:\n"
            for field, col in column_mapping.items():
                mapping_info += f"- {field}: {col}\n"
            flash(mapping_info)
            
            # Check if we have the essential fields
            essential_fields = ['instrument_name', 'serial_number', 'calibration_date']
            missing_essential = [field for field in essential_fields if field not in column_mapping]
            
            if missing_essential:
                flash(f'Could not find essential columns: {", ".join(missing_essential)}')
                flash('Please ensure your Excel has columns for Instrument Name, Serial Number, and Calibration Date')
                # Create safe column list for display
                safe_columns = []
                for col in df.columns:
                    if col is not None:
                        safe_columns.append(str(col))
                    else:
                        safe_columns.append("Unknown_Column")
                flash('Available columns in your file: ' + ", ".join(safe_columns))
                return redirect(request.url)
            
            # Process each row with intelligent data handling
            success_count = 0
            error_count = 0
            errors = []
            
            for index, row in df.iterrows():
                try:
                    # Skip completely empty rows
                    if row.isna().all():
                        continue
                    
                    # Get values with intelligent fallbacks and proper NaN handling
                    instrument_name = ""
                    if 'instrument_name' in column_mapping:
                        value = row[column_mapping['instrument_name']]
                        if not pd.isna(value) and str(value).strip() and str(value).strip().lower() != 'nan':
                            instrument_name = str(value).strip()
                    
                    # If no instrument name found, try to generate one
                    if not instrument_name:
                        # Look for any non-empty text field that could be a name
                        for col in df.columns:
                            if col not in column_mapping.values():
                                value = row[col]
                                if not pd.isna(value) and str(value).strip() and str(value).strip().lower() != 'nan':
                                    potential_name = str(value).strip()
                                    if len(potential_name) > 2 and len(potential_name) < 100:
                                        instrument_name = potential_name
                                        break
                    
                    # If still no name, create a generic one
                    if not instrument_name:
                        instrument_name = f"Device_{index + 1}"
                    
                    # Get serial number with intelligent detection
                    serial_number = ""
                    if 'serial_number' in column_mapping:
                        value = row[column_mapping['serial_number']]
                        if not pd.isna(value) and str(value).strip() and str(value).strip().lower() != 'nan':
                            serial_number = str(value).strip()
                    
                    # If no serial number, generate one based on instrument name
                    if not serial_number:
                        # Create a unique serial number
                        import hashlib
                        import time
                        unique_id = hashlib.md5(f"{instrument_name}_{index}_{time.time()}".encode()).hexdigest()[:8].upper()
                        serial_number = f"GEN_{unique_id}"
                    
                    # Get other fields with smart defaults and NaN handling
                    machine_code = ""
                    if 'machine_code' in column_mapping:
                        value = row[column_mapping['machine_code']]
                        if not pd.isna(value) and str(value).strip() and str(value).strip().lower() != 'nan':
                            machine_code = str(value).strip()
                    if not machine_code:
                        machine_code = f"CODE_{serial_number[-4:] if len(serial_number) >= 4 else serial_number}"
                    
                    location = "General"
                    if 'location' in column_mapping:
                        value = row[column_mapping['location']]
                        if not pd.isna(value) and str(value).strip() and str(value).strip().lower() != 'nan':
                            location = str(value).strip()
                    
                    # Auto-detect lab locations
                    if any(lab_word in location.lower() for lab_word in ['lab', 'laboratory', 'hplc', 'lc-ms', 'in-vitro', 'in-vivo']):
                        location = "Laboratory"
                    
                    calibration_parameter = "Standard Calibration"
                    if 'calibration_parameter' in column_mapping:
                        value = row[column_mapping['calibration_parameter']]
                        if not pd.isna(value) and str(value).strip() and str(value).strip().lower() != 'nan':
                            calibration_parameter = str(value).strip()
                    
                    frequency = "Annually"
                    if 'frequency' in column_mapping:
                        value = row[column_mapping['frequency']]
                        if not pd.isna(value) and str(value).strip() and str(value).strip().lower() != 'nan':
                            freq_text = str(value).strip().lower()
                            if any(word in freq_text for word in ['monthly', 'month']):
                                frequency = "Monthly"
                            elif any(word in freq_text for word in ['quarterly', 'quarter', '3 months']):
                                frequency = "Quarterly"
                            elif any(word in freq_text for word in ['semi-annually', 'semi annual', '6 months']):
                                frequency = "Semi-annually"
                            elif any(word in freq_text for word in ['annually', 'annual', 'yearly', 'year']):
                                frequency = "Annually"
                    
                    calibration_company = "Standard Service"
                    if 'calibration_company' in column_mapping:
                        value = row[column_mapping['calibration_company']]
                        if not pd.isna(value) and str(value).strip() and str(value).strip().lower() != 'nan':
                            calibration_company = str(value).strip()
                    
                    company_phone = None
                    if 'company_phone' in column_mapping:
                        value = row[column_mapping['company_phone']]
                        if not pd.isna(value) and str(value).strip() and str(value).strip().lower() != 'nan':
                            # Clean phone number - remove any non-digit characters
                            phone_clean = ''.join(filter(str.isdigit, str(value)))
                            if phone_clean and len(phone_clean) > 0:
                                company_phone = phone_clean
                            else:
                                company_phone = None
                        else:
                            company_phone = None
                    
                    comments = None
                    if 'comments' in column_mapping:
                        value = row[column_mapping['comments']]
                        if not pd.isna(value) and str(value).strip() and str(value).strip().lower() != 'nan':
                            comments = str(value).strip()
                    
                    # Handle status field if present
                    status = "Active"
                    if 'status' in column_mapping:
                        value = row[column_mapping['status']]
                        if not pd.isna(value) and str(value).strip() and str(value).strip().lower() != 'nan':
                            status_value = str(value).strip().lower()
                            if status_value in ['good', 'active', 'working', 'operational']:
                                status = "Active"
                            elif status_value in ['bad', 'inactive', 'broken', 'maintenance']:
                                status = "Inactive"
                            elif status_value in ['calibration due', 'overdue', 'expired']:
                                status = "Calibration Due"
                            else:
                                status = status_value.title()
                    
                    # Parse calibration date with multiple format support and better error handling
                    calibration_date = None
                    if 'calibration_date' in column_mapping:
                        date_col = column_mapping['calibration_date']
                        value = row[date_col]
                        if not pd.isna(value) and str(value).strip() and str(value).strip().lower() != 'nan':
                            try:
                                if isinstance(value, str):
                                    # Handle datetime format like "2025-06-24 00:00:00"
                                    if ' ' in value and ':' in value:
                                        try:
                                            calibration_date = datetime.strptime(value.strip(), '%Y-%m-%d %H:%M:%S')
                                        except ValueError:
                                            # Try just the date part
                                            calibration_date = datetime.strptime(value.split(' ')[0], '%Y-%m-%d')
                                    else:
                                        # Try multiple date formats
                                        date_formats = ['%Y-%m-%d', '%d/%m/%Y', '%m/%d/%Y', '%d-%m-%Y', '%m-%d-%Y', '%Y/%m/%d']
                                        for fmt in date_formats:
                                            try:
                                                calibration_date = datetime.strptime(value.strip(), fmt)
                                                break
                                            except ValueError:
                                                continue
                                    
                                    if not calibration_date:
                                        # Try pandas parsing as last resort
                                        try:
                                            calibration_date = pd.to_datetime(value).to_pydatetime()
                                        except:
                                            calibration_date = datetime.now()
                                else:
                                    # Handle numeric dates (Excel serial numbers)
                                    try:
                                        calibration_date = pd.to_datetime(value).to_pydatetime()
                                    except:
                                        calibration_date = datetime.now()
                            except Exception as e:
                                print(f"Date parsing error for row {index + 2}: {e}")
                                calibration_date = datetime.now()
                    
                    # If no date found, use today's date
                    if not calibration_date:
                        calibration_date = datetime.now()
                    
                    # Check if due date is provided in the Excel file
                    due_date = None
                    if 'due_date' in column_mapping:
                        due_date_col = column_mapping['due_date']
                        due_value = row[due_date_col]
                        if not pd.isna(due_value) and str(due_value).strip() and str(due_value).strip().lower() != 'nan':
                            try:
                                if isinstance(due_value, str):
                                    # Handle datetime format like "2025-06-24 00:00:00"
                                    if ' ' in due_value and ':' in due_value:
                                        try:
                                            due_date = datetime.strptime(due_value.strip(), '%Y-%m-%d %H:%M:%S')
                                        except ValueError:
                                            # Try just the date part
                                            due_date = datetime.strptime(due_value.split(' ')[0], '%Y-%m-%d')
                                    else:
                                        # Try pandas parsing
                                        due_date = pd.to_datetime(due_value).to_pydatetime()
                                else:
                                    due_date = pd.to_datetime(due_value).to_pydatetime()
                            except Exception as e:
                                print(f"Due date parsing error for row {index + 2}: {e}")
                                due_date = None
                    
                    # If no due date found, calculate based on frequency
                    if not due_date:
                        if frequency == "Monthly":
                            due_date = calibration_date + timedelta(days=30)
                        elif frequency == "Quarterly":
                            due_date = calibration_date + timedelta(days=90)
                        elif frequency == "Semi-annually":
                            due_date = calibration_date + timedelta(days=180)
                        else:  # Default to annually
                            due_date = calibration_date + timedelta(days=365)
                    
                    # Check if serial number already exists
                    existing_device = Device.query.filter_by(serial_number=serial_number).first()
                    if existing_device:
                        # Generate a new unique serial number
                        import hashlib
                        import time
                        unique_id = hashlib.md5(f"{instrument_name}_{index}_{time.time()}".encode()).hexdigest()[:8].upper()
                        serial_number = f"GEN_{unique_id}"
                    
                    # Validate all required fields before creating device
                    if not instrument_name or not serial_number:
                        errors.append(f"Row {index + 2}: Missing essential data (name: {instrument_name}, serial: {serial_number})")
                        error_count += 1
                        continue
                    
                    # Create device with all the smart defaults and proper data validation
                    try:
                        device = Device(
                            instrument_name=instrument_name,
                            serial_number=serial_number,
                            machine_code=machine_code,
                            location=location,
                            calibration_parameter=calibration_parameter,
                            frequency=frequency,
                            calibration_company=calibration_company,
                            company_phone=company_phone,
                            calibration_date=calibration_date,
                            due_date=due_date,
                            comments=comments,
                            status=status, # Assign the status value
                            company_id=current_user.id
                        )
                        
                        db.session.add(device)
                        success_count += 1
                        
                    except Exception as device_error:
                        print(f"Error creating device for row {index + 2}: {device_error}")
                        errors.append(f"Row {index + 2}: Database error - {str(device_error)}")
                        error_count += 1
                        continue
                        
                except Exception as row_error:
                    print(f"Error processing row {index + 2}: {row_error}")
                    errors.append(f"Row {index + 2}: Processing error - {str(row_error)}")
                    error_count += 1
                    continue
            
            # Commit all successful imports
            db.session.commit()
            
            # Show results with detailed information
            if success_count > 0:
                flash(f'Successfully imported {success_count} devices!', 'success')
                
                # Show what was automatically detected
                auto_summary = "Auto-detected mappings:\n"
                for field, col in column_mapping.items():
                    auto_summary += f"- {field.replace('_', ' ').title()}: {col}\n"
                flash(auto_summary, 'info')
                
                # Show specific Excel format detected
                if 'S>N>' in df.columns:
                    flash("Note: Detected 'S>N>' column - this appears to be a special identifier column", 'info')
                
                # Show smart defaults applied
                defaults_applied = "Smart defaults applied:\n"
                defaults_applied += "- Missing instrument names: Auto-generated\n"
                defaults_applied += "- Missing serial numbers: Auto-generated unique IDs\n"
                defaults_applied += "- Missing locations: Set to 'General' (auto-detected lab locations)\n"
                defaults_applied += "- Missing calibration dates: Set to today\n"
                defaults_applied += "- Missing frequencies: Set to 'Annually'\n"
                defaults_applied += "- Missing companies: Set to 'Standard Service'\n"
                defaults_applied += "- Phone numbers: Cleaned and formatted\n"
                defaults_applied += "- Status: Auto-detected from Excel values"
                flash(defaults_applied, 'info')
                
            if error_count > 0:
                flash(f'Failed to import {error_count} devices. Check the details below.', 'warning')
                for error in errors[:5]:  # Show first 5 errors
                    flash(error, 'warning')
                if len(errors) > 5:
                    flash(f'... and {len(errors) - 5} more errors', 'warning')
            
            return redirect(url_for('devices'))
            
        except Exception as e:
            import traceback
            error_details = traceback.format_exc()
            print(f"Import error details: {error_details}")
            flash(f'Error processing file: {str(e)}')
            flash('Please check your Excel file format and ensure all required columns are present.')
            return redirect(request.url)
    
    return render_template('import_devices.html')

@app.route('/download-template')
def download_template():
    """Download Excel template for device import"""
    try:
        # Create sample data for template
        sample_data = [
            ['Patient Monitor', 'Ma21050070056', 'CL-G12-PAM-Aurora-12/01', 'Clinical Unit', 'Full validation', 'Annually', 'Cairo Uni', '+20123456789', '2025-01-15', 'Critical device'],
            ['HPLC System', 'HPLC001', 'LB-F10-HPLC-SHI/01', 'HPLC Lab', 'HPLC Calibration', 'Annually', 'Medika Scientific', '+20123456790', '2025-02-20', ''],
            ['Centrifuge', 'CF001', 'LB-F09-CFU-SIG/05', 'Laboratory', 'RPM', 'Annually', 'Trust', '+20123456791', '2025-03-10', 'High-speed model'],
            ['pH Meter', 'PH001', 'LB-F10-PHM-THE/01', 'Laboratory', 'pH (4, 10)', 'Annually', 'Heinrich', '+20123456792', '2025-01-30', 'Digital display'],
            ['Balance', 'BL001', 'LB-F10-BAL-THE/01', 'Laboratory', 'Weight', 'Annually', 'Mehey', '+20123456793', '2025-02-15', 'Analytical balance']
        ]
        
        # Create DataFrame
        columns = [
            'Instrument Name', 'Serial Number', 'Machine Code', 'Location',
            'Calibration Parameter', 'Frequency', 'Calibration Company',
            'Company Phone', 'Calibration Date', 'Comments'
        ]
        
        df = pd.DataFrame(sample_data, columns=columns)
        
        # Create temporary file
        with tempfile.NamedTemporaryFile(delete=False, suffix='.xlsx') as tmp:
            df.to_excel(tmp.name, index=False, sheet_name='Devices Template')
            tmp_path = tmp.name
        
        # Read file and send as response
        with open(tmp_path, 'rb') as f:
            file_content = f.read()
        
        # Clean up temporary file
        os.unlink(tmp_path)
        
        from io import BytesIO
        return send_file(
            BytesIO(file_content),
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            as_attachment=True,
            download_name='calibration_devices_template.xlsx'
        )
        
    except Exception as e:
        flash(f'Error creating template: {str(e)}')
        return redirect(url_for('import_devices'))

def send_calibration_reminder_email(company, devices_due_soon):
    """Send simple email notification to company about devices due for calibration"""
    try:
        # Prepare simple email content
        subject = f"Calibration Reminders - {company.company_name}"
        
        # Create simple text content
        text_content = f"""
Calibration Reminders - {company.company_name}

Dear {company.company_name},

The following devices are due for calibration within the next 90 days:

"""
        
        today = datetime.now()
        for device in devices_due_soon:
            days_left = (device.due_date - today).days
            status = 'OVERDUE' if days_left < 0 else f'{days_left} days left'
            text_content += f"- {device.instrument_name} (SN: {device.serial_number}) - Due: {device.due_date.strftime('%B %d, %Y')} - {status}\n"
        
        text_content += """

Action Required: Please schedule calibration appointments for these devices.

This is an automated notification from your Calibration Tracker system.
        """
        
        # Send simple email
        msg = Message(
            subject=subject,
            recipients=[company.email],
            body=text_content
        )
        
        mail.send(msg)
        return True
        
    except Exception as e:
        print(f"Error sending email to {company.email}: {e}")
        return False

@app.route('/send-reminders')
@login_required
def send_reminders():
    """Send email reminders to all companies about devices due for calibration"""
    try:
        today = datetime.now()
        all_companies = Company.query.all()
        emails_sent = 0
        
        for company in all_companies:
            # Get devices due within 90 days for this company
            devices_due = Device.query.filter(
                Device.company_id == company.id,
                Device.due_date <= today + timedelta(days=90)
            ).all()
            
            if devices_due:
                if send_calibration_reminder_email(company, devices_due):
                    emails_sent += 1
        
        flash(f'Successfully sent {emails_sent} reminder emails!')
        
    except Exception as e:
        flash(f'Error sending reminders: {str(e)}', 'error')
    
    return redirect(url_for('reminders'))

@app.route('/admin/companies')
def admin_companies():
    """Simple admin view to see existing companies (for development purposes)"""
    companies = Company.query.all()
    return render_template('admin_companies.html', companies=companies)

@app.route('/admin/reset-db')
def reset_database():
    """Reset database - WARNING: This will delete all data!"""
    try:
        db.drop_all()
        db.create_all()
        flash('Database has been reset. All data has been deleted.')
        return redirect(url_for('index'))
    except Exception as e:
        flash(f'Error resetting database: {e}')
        return redirect(url_for('admin_companies'))

if __name__ == '__main__':
    try:
        with app.app_context():
            db.create_all()
            print("✅ Database initialized successfully")
        
        # For Railway deployment, don't run the development server
        # Railway will use gunicorn instead
        if os.getenv('RAILWAY_ENVIRONMENT'):
            # Production environment
            print("🚀 Running in Railway production environment")
            pass
        else:
            # Development environment
            print("🚀 Starting Calibration Tracker in development mode...")
            print("📱 Application will be available at: http://localhost:5000")
            print("⏹️  Press Ctrl+C to stop the application")
            print("-" * 50)
            app.run(debug=True, host='0.0.0.0', port=5000)
    except Exception as e:
        print(f"❌ Error starting application: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1) 