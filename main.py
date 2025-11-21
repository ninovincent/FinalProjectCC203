from flask import Flask, render_template, request, redirect, session, url_for, abort, flash
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import inspect as sql_inspect, func
from datetime import datetime
import os

app = Flask(__name__, static_folder='.', static_url_path='/static')
app.secret_key = "aries_vincent_secret"

# Set up database path - use instance folder
basedir = os.path.abspath(os.path.dirname(__file__))
instance_folder = os.path.join(basedir, 'instance')
os.makedirs(instance_folder, exist_ok=True)

# Set up upload folder for images
UPLOAD_FOLDER = os.path.join(basedir, 'static', 'uploads')
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

# Database configuration - use absolute path with proper formatting
db_path = os.path.join(instance_folder, 'Sharkwatch.db')
# Convert Windows backslashes to forward slashes for SQLite URI
db_uri = db_path.replace('\\', '/')
app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{db_uri}"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)

# Ensure database tables exist with correct schema
def ensure_tables():
    """Ensure database tables exist with correct schema"""
    try:
        with app.app_context():
            inspector = sql_inspect(db.engine)
            tables = inspector.get_table_names()
            
            required_tables = {'user', 'booking', 'room'}
            schema_ok = required_tables.issubset(set(tables))

            if schema_ok:
                user_columns = [col['name'] for col in inspector.get_columns('user')]
                booking_columns = [col['name'] for col in inspector.get_columns('booking')]
                room_columns = [col['name'] for col in inspector.get_columns('room')]

                if 'is_admin' not in user_columns or 'role' not in user_columns:
                    schema_ok = False
                if ('duration_minutes' not in booking_columns or
                        'payment_status' not in booking_columns or
                        'room_id' not in booking_columns):
                    schema_ok = False
                if 'hourly_rate' not in room_columns or 'room_number' not in room_columns:
                    schema_ok = False

            # If old transportation table still exists or schema is missing, recreate everything
            if 'transportation' in tables:
                schema_ok = False

            if not schema_ok:
                print("Database schema is outdated. Recreating tables...")
                db.drop_all()
                db.create_all()
                print("Database tables recreated successfully.")
            else:
                db.create_all()
    except Exception as e:
        print(f"Warning: Could not create database tables: {e}")
        # If inspection fails, try to recreate everything
        try:
            with app.app_context():
                db.drop_all()
                db.create_all()
                print("Database recreated after error.")
        except:
            pass


def seed_default_rooms():
    """Seed initial rooms so the hotel always has bookable options."""
    try:
        with app.app_context():
            existing_count = Room.query.count()
            if existing_count > 0:
                return

            sample_rooms = [
                {
                    "name": "Executive Suite",
                    "room_number": "101",
                    "room_type": "Suite",
                    "hourly_rate": 65.0,
                    "capacity": 4,
                    "description": "Spacious suite with living area, workstation, and skyline view.",
                    "image_url": "https://images.unsplash.com/photo-1505693416388-ac5ce068fe85?auto=format&fit=crop&w=800&q=80"
                },
                {
                    "name": "Deluxe King Room",
                    "room_number": "202",
                    "room_type": "Deluxe",
                    "hourly_rate": 45.0,
                    "capacity": 2,
                    "description": "Modern king room featuring premium bedding and smart lighting.",
                    "image_url": "https://images.unsplash.com/photo-1505692794400-24548c59b1b4?auto=format&fit=crop&w=800&q=80"
                },
                {
                    "name": "City View Loft",
                    "room_number": "305",
                    "room_type": "Loft",
                    "hourly_rate": 55.0,
                    "capacity": 3,
                    "description": "Loft-style room with floor-to-ceiling windows and city skyline views.",
                    "image_url": "https://images.unsplash.com/photo-1470246973918-29a93221c455?auto=format&fit=crop&w=800&q=80"
                },
                {
                    "name": "Pool Villa",
                    "room_number": "B12",
                    "room_type": "Villa",
                    "hourly_rate": 80.0,
                    "capacity": 5,
                    "description": "Private villa with plunge pool, outdoor lounge, and butler service.",
                    "image_url": "https://images.unsplash.com/photo-1505691938895-1758d7feb511?auto=format&fit=crop&w=800&q=80"
                },
                {
                    "name": "Night Spa Retreat",
                    "room_number": "S07",
                    "room_type": "Spa",
                    "hourly_rate": 70.0,
                    "capacity": 2,
                    "description": "Relaxing spa room with aromatherapy, soaking tub, and mood lighting.",
                    "image_url": "https://images.unsplash.com/photo-1505691723518-36a5ac3be353?auto=format&fit=crop&w=800&q=80"
                },
            ]

            for data in sample_rooms:
                if Room.query.filter_by(room_number=data["room_number"]).first():
                    continue
                room = Room(**data)
                db.session.add(room)

            db.session.commit()
            print("Default rooms seeded successfully.")
    except Exception as e:
        print(f"Warning: Unable to seed default rooms: {e}")

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    is_admin = db.Column(db.Boolean, default=False, nullable=False)
    role = db.Column(db.String(20), default='user', nullable=False)  # 'user', 'admin', or 'staff'
    posts = db.relationship('Post', backref='author', lazy=True)
    bookings = db.relationship('Booking', backref='user', lazy=True)
    
    def is_staff(self):
        return self.role == 'staff' or self.is_admin

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Post(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.Text, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)

class Room(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    room_number = db.Column(db.String(20), unique=True, nullable=False)
    room_type = db.Column(db.String(100), nullable=True)
    hourly_rate = db.Column(db.Float, nullable=False)
    capacity = db.Column(db.Integer, nullable=True, default=1)
    description = db.Column(db.Text, nullable=True)
    image_url = db.Column(db.String(500), nullable=True)
    bookings = db.relationship('Booking', backref='room', lazy=True)


class Booking(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    room_id = db.Column(db.Integer, db.ForeignKey('room.id'), nullable=False)
    duration_minutes = db.Column(db.Integer, nullable=False, default=60)
    total_price = db.Column(db.Float, nullable=False)
    payment_status = db.Column(db.String(20), default='pending', nullable=False)  # 'pending', 'paid', 'cancelled'
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    @property
    def hours_booked(self):
        return self.duration_minutes / 60


@app.route('/')
def index():
    # Get featured rooms for homepage (limit to 5 most recent)
    featured_rooms = Room.query.order_by(Room.id.desc()).limit(5).all()
    return render_template('Homepage.html', featured_rooms=featured_rooms)

@app.route('/loginpage')
def loginpage():
    return render_template('Loginpage.html')

@app.route('/about')
def aboutpage():
    return render_template('Aboutpage.html')

@app.route('/registerpage')
def registerpage():
    return render_template('Register.html')

@app.route('/dashboard')
def dashboard():
    if 'username' not in session:
        return redirect(url_for('index'))

    current_user = User.query.filter_by(username=session['username']).first()
    if not current_user:
        # User doesn't exist in database, clear session and redirect
        session.pop('username', None)
        return redirect(url_for('index'))
    
    user_bookings = Booking.query.filter_by(user_id=current_user.id).order_by(Booking.created_at.desc()).all()
    rooms = Room.query.order_by(Room.id.desc()).all()
    
    # Get all users for admin management
    all_users = []
    if current_user.is_admin:
        all_users = User.query.order_by(User.username).all()

    return render_template(
        'Dashboard.html',
        username=current_user.username,
        is_admin=current_user.is_admin,
        is_staff=current_user.is_staff(),
        bookings=user_bookings,
        rooms=rooms,
        all_users=all_users,
    )

@app.route('/login', methods=['POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        user = User.query.filter_by(username=username).first()

        if user and user.check_password(password):
            session['username'] = username
            return redirect(url_for('dashboard'))

    return render_template('Homepage.html', error="Invalid username or password.")

@app.route('/register', methods=['POST'])
def register():
    if request.method == 'POST':
        try:
            username = request.form.get('new_username', '').strip()
            password = request.form.get('new_password', '').strip()
            
            if not username or not password:
                return render_template('Register.html', error="Username and password are required.")
            
            # Check if user already exists
            existing_user = User.query.filter_by(username=username).first()
            if existing_user:
                return render_template('Register.html', error="Username already exists. Please choose a different username.")
            
            # Check if this is the first user (make them admin)
            is_first_user = User.query.first() is None
            
            # Create new user
            new_user = User(username=username, is_admin=is_first_user, role='admin' if is_first_user else 'user')
            new_user.set_password(password)
            
            # Add to database
            db.session.add(new_user)
            db.session.commit()
            
            # Set session and redirect
            session['username'] = username
            return redirect(url_for('dashboard'))
            
        except Exception as e:
            db.session.rollback()
            error_msg = str(e)
            # Provide more user-friendly error messages
            if 'no such table' in error_msg.lower() or 'no such column' in error_msg.lower():
                # Tables don't exist or schema is outdated, try to recreate them
                try:
                    with app.app_context():
                        db.drop_all()
                        db.create_all()
                    return render_template('Register.html', error="Database schema was updated. Please try registering again.")
                except Exception as recreate_error:
                    return render_template('Register.html', error=f"Database error: {str(recreate_error)}. Please contact support.")
            return render_template('Register.html', error=f"Registration failed: {error_msg}. Please try again.")

@app.route('/logout')
def logout():
    session.pop('username', None)
    return redirect(url_for('index'))

@app.route('/post', methods=['POST'])
def post():
    if 'username' not in session:
        return redirect(url_for('index'))

    user = User.query.filter_by(username=session['username']).first()
    if not user:
        session.pop('username', None)
        return redirect(url_for('index'))
    
    content = request.form['content']
    new_post = Post(content=content, user_id=user.id)
    db.session.add(new_post)
    db.session.commit()

    return redirect(url_for('dashboard'))

@app.route('/post/delete/<int:post_id>')
def delete_post(post_id):
    if 'username' not in session:
        return redirect(url_for('index'))

    user = User.query.filter_by(username=session['username']).first()
    if not user:
        session.pop('username', None)
        return redirect(url_for('index'))
    
    post = Post.query.get(post_id)
    if not post or post.user_id != user.id:
        abort(404)

    db.session.delete(post)
    db.session.commit()

    return redirect(url_for('dashboard'))


@app.route('/rooms')
@app.route('/transportations')
def rooms():
    # Filter by room type if provided
    selected_type = request.args.get('type', 'all')
    if selected_type is None or selected_type.strip() == '':
        selected_type = 'all'
    else:
        selected_type = selected_type.strip()
    room_query = Room.query
    if selected_type.lower() != 'all' and selected_type != '':
        room_query = room_query.filter(Room.room_type == selected_type)

    room_list = room_query.order_by(Room.id.desc()).all()

    # Distinct room types for filter dropdown
    room_types = [rt[0] for rt in db.session.query(Room.room_type)
                  .filter(Room.room_type.isnot(None))
                  .distinct()
                  .order_by(Room.room_type.asc())]

    # Suggested room (cheapest hourly rate)
    suggested_room = Room.query.order_by(Room.hourly_rate.asc()).first()

    # Build room type cards with pricing info
    type_stats = (
        db.session.query(
            Room.room_type,
            func.min(Room.hourly_rate).label('min_rate')
        )
        .group_by(Room.room_type)
        .all()
    )
    room_type_cards = []
    for room_type_value, min_rate in type_stats:
        sample_room = (
            Room.query.filter(Room.room_type == room_type_value)
            .order_by(Room.hourly_rate.asc())
            .first()
        )
        if sample_room:
            room_type_cards.append({
                'label': room_type_value or 'Standard',
                'min_rate': min_rate,
                'room_id': sample_room.id,
                'room_number': sample_room.room_number,
                'capacity': sample_room.capacity or 1,
                'description': sample_room.description,
                'image_url': sample_room.image_url
            })

    is_admin = False
    is_staff = False
    if 'username' in session:
        current_user = User.query.filter_by(username=session['username']).first()
        if current_user:
            is_admin = current_user.is_admin
            is_staff = current_user.is_staff()
    return render_template(
        'Transportation.html',
        rooms=room_list,
        is_admin=is_admin,
        is_staff=is_staff,
        room_types=room_types,
        selected_type=selected_type,
        suggested_room=suggested_room,
        room_type_cards=room_type_cards
    )


@app.route('/book/<int:room_id>', methods=['POST'])
def book_room(room_id):
    if 'username' not in session:
        return redirect(url_for('index'))

    room = Room.query.get_or_404(room_id)
    current_user = User.query.filter_by(username=session['username']).first()
    if not current_user:
        session.pop('username', None)
        return redirect(url_for('index'))
    
    try:
        hours = int(request.form.get('hours', '1'))
    except ValueError:
        hours = 0
    try:
        minutes = int(request.form.get('minutes', '0'))
    except ValueError:
        minutes = 0

    if hours < 0:
        hours = 0
    if minutes < 0:
        minutes = 0
    if minutes >= 60:
        minutes = minutes % 60

    duration_minutes = hours * 60 + minutes
    if duration_minutes <= 0:
        duration_minutes = 60  # default to 1 hour if nothing selected
        hours = 1
        minutes = 0

    total_price = room.hourly_rate * (duration_minutes / 60)

    # Store booking info in session for payment page
    session['pending_booking'] = {
        'room_id': room.id,
        'hours': hours,
        'minutes': minutes,
        'duration_minutes': duration_minutes,
        'total_price': total_price
    }

    return redirect(url_for('payment'))


@app.route('/payment')
def payment():
    if 'username' not in session:
        return redirect(url_for('index'))
    
    if 'pending_booking' not in session:
        return redirect(url_for('rooms'))
    
    current_user = User.query.filter_by(username=session['username']).first()
    if not current_user:
        session.pop('username', None)
        return redirect(url_for('index'))
    
    pending = session['pending_booking']
    room = Room.query.get_or_404(pending['room_id'])
    pending_minutes = pending.get('duration_minutes', pending.get('hours', 1) * 60)
    pending_hours = pending.get('hours', pending_minutes // 60)
    pending_extra_minutes = pending.get('minutes', pending_minutes % 60)
    
    return render_template('Payment.html', 
                         room=room, 
                         hours=pending_hours,
                         minutes=pending_extra_minutes,
                         total_price=pending['total_price'],
                         user=current_user)

@app.route('/process_payment', methods=['POST'])
def process_payment():
    if 'username' not in session:
        return redirect(url_for('index'))
    
    if 'pending_booking' not in session:
        return redirect(url_for('rooms'))
    
    current_user = User.query.filter_by(username=session['username']).first()
    if not current_user:
        session.pop('username', None)
        return redirect(url_for('index'))
    
    pending = session['pending_booking']
    
    # Create booking with payment status
    booking = Booking(
        user_id=current_user.id,
        room_id=pending['room_id'],
        duration_minutes=pending.get('duration_minutes', max(60, pending.get('hours', 1) * 60)),
        total_price=pending['total_price'],
        payment_status='paid'
    )
    db.session.add(booking)
    db.session.commit()
    
    # Clear pending booking from session
    session.pop('pending_booking', None)
    
    return redirect(url_for('receipt', booking_id=booking.id))

@app.route('/receipt/<int:booking_id>')
def receipt(booking_id):
    if 'username' not in session:
        return redirect(url_for('index'))

    booking = Booking.query.get_or_404(booking_id)
    current_user = User.query.filter_by(username=session['username']).first()
    if not current_user:
        session.pop('username', None)
        return redirect(url_for('index'))
    
    if booking.user_id != current_user.id and not current_user.is_admin:
        abort(404)

    return render_template('Receipt.html', booking=booking, user=current_user)


@app.route('/change_password', methods=['POST'])
def change_password():
    if 'username' not in session:
        return redirect(url_for('index'))
    current_user = User.query.filter_by(username=session['username']).first()
    if not current_user:
        session.pop('username', None)
        return redirect(url_for('index'))
    
    current_password = request.form.get('current_password', '')
    new_password = request.form.get('new_password', '')
    if not current_user.check_password(current_password):
        return redirect(url_for('dashboard'))
    if not new_password:
        return redirect(url_for('dashboard'))
    current_user.set_password(new_password)
    db.session.commit()
    return redirect(url_for('dashboard'))


def require_admin(user: User):
    if not user or not user.is_admin:
        abort(404)

def require_admin_or_staff(user: User):
    if not user or (not user.is_admin and user.role != 'staff'):
        abort(404)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


@app.route('/admin/room/add', methods=['POST'])
def admin_add_room():
    if 'username' not in session:
        return redirect(url_for('index'))
    current_user = User.query.filter_by(username=session['username']).first()
    if not current_user:
        session.pop('username', None)
        return redirect(url_for('index'))
    require_admin_or_staff(current_user)
    
    try:
        name = request.form.get('name', '').strip()
        room_number = request.form.get('room_number', '').strip()
        room_type = request.form.get('room_type', '').strip()
        capacity_raw = request.form.get('capacity', '').strip()
        hourly_rate_raw = request.form.get('hourly_rate', '0').strip()
        description = request.form.get('description', '').strip()
        image_url = request.form.get('image_url', '').strip()
        
        # Handle file upload
        if 'image_file' in request.files:
            file = request.files['image_file']
            if file and file.filename != '' and allowed_file(file.filename):
                filename = secure_filename(file.filename)
                # Add timestamp to make filename unique
                timestamp = datetime.now().strftime('%Y%m%d_%H%M%S_')
                filename = timestamp + filename
                filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                file.save(filepath)
                # Store relative URL for the image
                image_url = url_for('static', filename=f'uploads/{filename}')
        
        # Validate inputs
        if not name:
            flash('Room name is required.', 'error')
            return redirect(url_for('rooms'))

        if not room_number:
            flash('Room number is required.', 'error')
            return redirect(url_for('rooms'))

        number_exists = Room.query.filter_by(room_number=room_number).first()
        if number_exists:
            flash('Room number already exists. Please choose a different number.', 'error')
            return redirect(url_for('rooms'))
        
        try:
            hourly_rate = float(hourly_rate_raw)
            if hourly_rate <= 0:
                flash('Hourly rate must be greater than 0.', 'error')
                return redirect(url_for('rooms'))
        except ValueError:
            flash('Invalid hourly rate format.', 'error')
            return redirect(url_for('rooms'))

        capacity = None
        if capacity_raw:
            try:
                capacity_val = int(capacity_raw)
                if capacity_val > 0:
                    capacity = capacity_val
            except ValueError:
                flash('Invalid capacity format.', 'error')
                return redirect(url_for('rooms'))
        
        # Create and save room to database
        room = Room(
            name=name,
            room_number=room_number,
            room_type=room_type or None,
            hourly_rate=hourly_rate,
            capacity=capacity,
            description=description or None,
            image_url=image_url if image_url else None
        )
        db.session.add(room)
        
        # Force flush to get the ID before commit
        db.session.flush()
        room_id = room.id
        
        # Commit to database
        db.session.commit()
        
        # Verify it was saved by querying the database
        saved_room = Room.query.get(room_id)
        if saved_room:
            flash(f'Room "{name}" added successfully!', 'success')
            print(f"Room saved: ID={room_id}, Name={name}, Hourly Rate={hourly_rate}")
        else:
            flash('Error: Room was not saved to database.', 'error')
            print(f"ERROR: Room was not found after commit. ID={room_id}")
        
        return redirect(url_for('rooms'))
    except Exception as e:
        db.session.rollback()
        flash(f'Error adding room: {str(e)}', 'error')
        return redirect(url_for('rooms'))


@app.route('/admin/room/<int:room_id>/edit', methods=['POST'])
def admin_edit_room(room_id):
    if 'username' not in session:
        return redirect(url_for('index'))
    current_user = User.query.filter_by(username=session['username']).first()
    if not current_user:
        session.pop('username', None)
        return redirect(url_for('index'))
    require_admin(current_user)
    room = Room.query.get_or_404(room_id)
    name = request.form.get('name', '').strip()
    room_type = request.form.get('room_type', '').strip()
    capacity_raw = request.form.get('capacity', '').strip()
    hourly_rate_raw = request.form.get('hourly_rate', '').strip()
    description = request.form.get('description', '').strip()
    image_url = request.form.get('image_url', '').strip()
    room_number = request.form.get('room_number', '').strip()
    if name:
        room.name = name
    if room_number:
        existing_number = Room.query.filter(Room.room_number == room_number, Room.id != room.id).first()
        if existing_number:
            flash('Room number already in use.', 'error')
            return redirect(url_for('dashboard'))
        room.room_number = room_number
    if room_type:
        room.room_type = room_type
    if hourly_rate_raw:
        try:
            rate = float(hourly_rate_raw)
            if rate > 0:
                room.hourly_rate = rate
        except ValueError:
            pass
    if capacity_raw:
        try:
            capacity_val = int(capacity_raw)
            if capacity_val > 0:
                room.capacity = capacity_val
        except ValueError:
            pass
    if description:
        room.description = description
    if image_url is not None:
        room.image_url = image_url or None
    db.session.commit()
    return redirect(url_for('dashboard'))


@app.route('/admin/room/<int:room_id>/delete', methods=['POST'])
def admin_delete_room(room_id):
    if 'username' not in session:
        return redirect(url_for('index'))
    current_user = User.query.filter_by(username=session['username']).first()
    if not current_user:
        session.pop('username', None)
        return redirect(url_for('index'))
    require_admin(current_user)
    room = Room.query.get_or_404(room_id)
    db.session.delete(room)
    db.session.commit()
    return redirect(url_for('dashboard'))


@app.route('/admin/user/<int:user_id>/update_role', methods=['POST'])
def admin_update_user_role(user_id):
    if 'username' not in session:
        return redirect(url_for('index'))
    current_user = User.query.filter_by(username=session['username']).first()
    if not current_user:
        session.pop('username', None)
        return redirect(url_for('index'))
    require_admin(current_user)
    
    user = User.query.get_or_404(user_id)
    new_role = request.form.get('role', 'user').strip()
    
    # Validate role
    if new_role not in ['user', 'admin', 'staff']:
        return redirect(url_for('dashboard'))
    
    # Update role and is_admin flag
    user.role = new_role
    user.is_admin = (new_role == 'admin')
    
    db.session.commit()
    return redirect(url_for('dashboard'))


# Initialize database when app starts
def init_db():
    """Initialize the database and create all tables"""
    try:
        ensure_tables()
        # Update existing users without role field
        with app.app_context():
            try:
                all_users = User.query.all()
                users_updated = 0
                for user in all_users:
                    if not hasattr(user, 'role') or user.role is None or user.role == '':
                        if user.is_admin:
                            user.role = 'admin'
                        else:
                            user.role = 'user'
                        users_updated += 1
                if users_updated > 0:
                    db.session.commit()
                    print(f"Updated {users_updated} users with role field")
            except Exception as e:
                # Role column might not exist yet, that's okay
                pass
        print(f"Database initialized at: {app.config['SQLALCHEMY_DATABASE_URI']}")
        seed_default_rooms()
    except Exception as e:
        print(f"Error initializing database: {e}")

# Initialize database on startup
init_db()

if __name__ == '__main__':
    app.run(debug=True)