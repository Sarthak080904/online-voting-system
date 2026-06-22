from flask import Flask, request, jsonify, send_from_directory
from flask_jwt_extended import JWTManager, create_access_token, jwt_required, get_jwt_identity
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy import create_engine, text, Column, Integer, String, Text, Boolean, DateTime, ForeignKey, func
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.exc import IntegrityError
from flask_cors import CORS
import schedule
import time
import threading
from datetime import datetime
from dotenv import load_dotenv
import os
import logging
from functools import wraps
import psycopg2
from psycopg2 import sql
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT

load_dotenv()

app = Flask(__name__, static_folder='static', static_url_path='')
app.config['JWT_SECRET_KEY'] = os.getenv('JWT_SECRET', 'change-this-secret')
app.config['JWT_ACCESS_TOKEN_EXPIRES'] = int(os.getenv('JWT_ACCESS_TOKEN_EXPIRES', '3600'))
jwt = JWTManager(app)
CORS(app, resources={r"/api/*": {"origins": os.getenv('CORS_ORIGINS', '*')}})

# Database configuration
DB_NAME = os.getenv('DB_NAME', 'voting_db')
DB_USER = os.getenv('DB_USER', 'postgres')
DB_PASSWORD = os.getenv('DB_PASSWORD', 'postgres')
DB_HOST = os.getenv('DB_HOST', 'localhost')
DB_PORT = os.getenv('DB_PORT', '5432')
DATABASE_URL = os.getenv(
    'DATABASE_URL',
    os.getenv(
        'DB_URL',
        f'postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}'
    )
)

# Initialize database and create if not exists
def create_database():
    # Skip on managed providers (Neon, Supabase, Render, etc.) where the
    # target database already exists and CREATE DATABASE isn't permitted.
    if os.getenv('DATABASE_URL') or os.getenv('DB_URL'):
        logging.info("Using managed DATABASE_URL - skipping CREATE DATABASE step")
        return
    try:
        conn = psycopg2.connect(
            dbname='postgres',
            user=DB_USER,
            password=DB_PASSWORD,
            host=DB_HOST,
            port=DB_PORT
        )
        conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM pg_database WHERE datname = %s", (DB_NAME,))
        exists = cursor.fetchone()
        if not exists:
            cursor.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(DB_NAME)))
            logging.info(f"Database {DB_NAME} created")
        cursor.close()
        conn.close()
    except Exception as e:
        logging.error(f"Failed to create database: {e}")
        raise

# SQLAlchemy setup
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# Models
class User(Base):
    __tablename__ = 'users'
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, nullable=False)
    password = Column(String(255), nullable=False)
    email = Column(String(100), unique=True, nullable=False)
    role = Column(String(10), nullable=False)
    approved = Column(Boolean, default=False)
    created_at = Column(DateTime, default=func.current_timestamp())

class Election(Base):
    __tablename__ = 'elections'
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(100), nullable=False)
    description = Column(Text)
    start_date = Column(DateTime(timezone=True), nullable=False)
    end_date = Column(DateTime(timezone=True), nullable=False)
    status = Column(String(20), nullable=False)
    created_by = Column(Integer, ForeignKey('users.id'))
    created_at = Column(DateTime(timezone=True), default=func.current_timestamp())

class Candidate(Base):
    __tablename__ = 'candidates'
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    bio = Column(Text)
    election_id = Column(Integer, ForeignKey('elections.id'), nullable=False)
    votes = Column(Integer, default=0)
    created_at = Column(DateTime, default=func.current_timestamp())

class Vote(Base):
    __tablename__ = 'votes'
    id = Column(Integer, primary_key=True, index=True)
    voter_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    election_id = Column(Integer, ForeignKey('elections.id'), nullable=False)
    candidate_id = Column(Integer, ForeignKey('candidates.id'), nullable=False)
    voted_at = Column(DateTime, default=func.current_timestamp())

class CandidateApplication(Base):
    __tablename__ = 'candidate_applications'
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    election_id = Column(Integer, ForeignKey('elections.id'), nullable=False)
    name = Column(String(100), nullable=False)
    bio = Column(Text)
    status = Column(String(20), default='pending')
    applied_at = Column(DateTime, default=func.current_timestamp())

# Initialize database and tables
def init_db():
    try:
        create_database()
        with engine.connect() as conn:
            if not engine.dialect.has_table(conn, 'users'):
                Base.metadata.create_all(bind=engine)
                conn.execute(text("""
                    INSERT INTO users (username, password, email, role, approved)
                    VALUES ('admin', :password, 'admin@example.com', 'admin', TRUE)
                    ON CONFLICT (username) DO NOTHING
                """), {'password': generate_password_hash('admin123', method='scrypt')})
                conn.commit()
                logging.info('Tables created and admin user inserted')
            else:
                result = conn.execute(text("""
                    SELECT character_maximum_length 
                    FROM information_schema.columns 
                    WHERE table_name = 'users' AND column_name = 'password'
                """)).fetchone()
                if result and result[0] < 255:
                    conn.execute(text("ALTER TABLE users ALTER COLUMN password TYPE VARCHAR(255)"))
                    conn.commit()
                    logging.info('Updated users.password column to VARCHAR(255)')
                admin = conn.execute(text("SELECT username, password FROM users WHERE username = 'admin'")).fetchone()
                if not admin:
                    conn.execute(text("""
                        INSERT INTO users (username, password, email, role, approved)
                        VALUES ('admin', :password, 'admin@example.com', 'admin', TRUE)
                    """), {'password': generate_password_hash('admin123', method='scrypt')})
                    conn.commit()
                    logging.info('Admin user inserted')
                else:
                    # Verify admin password hash (defensive: a malformed or
                    # legacy hash format should not crash startup)
                    try:
                        valid = check_password_hash(admin.password, 'admin123')
                    except Exception as hash_err:
                        logging.warning(f'Could not verify admin password hash ({hash_err}), resetting...')
                        valid = False
                    if not valid:
                        logging.warning('Admin password hash invalid, updating...')
                        conn.execute(text("""
                            UPDATE users SET password = :password WHERE username = 'admin'
                        """), {'password': generate_password_hash('admin123', method='scrypt')})
                        conn.commit()
                        logging.info('Admin password hash updated')
    except Exception as e:
        logging.error(f'Failed to initialize database: {e}')
        raise

init_db()

# Scheduled task for election status updates
def update_election_status():
    with SessionLocal() as db:
        try:
            db.query(Election).filter(
                Election.start_date <= func.now(),
                Election.end_date >= func.now(),
                Election.status != 'ongoing'
            ).update({Election.status: 'ongoing'}, synchronize_session=False)
            db.query(Election).filter(
                Election.end_date < func.now(),
                Election.status != 'completed'
            ).update({Election.status: 'completed'}, synchronize_session=False)
            db.commit()
            logging.info('Election statuses updated')
        except Exception as e:
            db.rollback()
            logging.error(f'Error updating election statuses: {e}')

schedule.every(1).minutes.do(update_election_status)

def run_schedule():
    while True:
        schedule.run_pending()
        time.sleep(1)

threading.Thread(target=run_schedule, daemon=True).start()

# Admin decorator
def is_admin(f):
    @wraps(f)
    @jwt_required()
    def wrapper(*args, **kwargs):
        current_user = get_jwt_identity()
        if current_user['role'] != 'admin':
            return jsonify({'error': 'Access denied'}), 403
        return f(*args, **kwargs)
    wrapper.__name__ = f.__name__
    return wrapper

# Routes
@app.route('/')
def index():
    return app.send_static_file('index.html')

@app.route('/api/login', methods=['POST'])
def login():
    data = request.json
    logging.info(f'Login attempt with data: {data}')
    username = data.get('username')
    password = data.get('password')
    if not all([username, password]):
        logging.error('Missing username or password in login request')
        return jsonify({'error': 'Missing username or password'}), 400
    with SessionLocal() as db:
        user = db.query(User).filter_by(username=username).first()
        if not user:
            logging.error(f'No user found with username: {username}')
            return jsonify({'error': 'Invalid username or password'}), 400
        logging.info(f'Stored hash for {username}: {user.password}')
        if not check_password_hash(user.password, password):
            logging.error(f'Password hash mismatch for username: {username}')
            return jsonify({'error': 'Invalid username or password'}), 400
        if user.role == 'voter' and not user.approved:
            logging.info(f'Voter {username} not approved')
            return jsonify({'error': 'Your account is pending approval'}), 403
        access_token = create_access_token(identity={'id': user.id, 'username': user.username, 'role': user.role})
        logging.info(f'Login successful for username: {username}')
        return jsonify({'token': access_token, 'role': user.role})

@app.route('/api/register', methods=['POST'])
def register():
    data = request.json
    logging.info(f'Received registration data: {data}')
    username = data.get('username')
    password = data.get('password')
    email = data.get('email')
    role = data.get('role', 'voter')
    if not all([username, password, email]):
        logging.error('Missing required fields in registration')
        return jsonify({'error': 'Missing username, password, or email'}), 400
    if role == 'admin':
        return jsonify({'error': 'Admin registration not allowed'}), 403
    password_hash = generate_password_hash(password, method='scrypt')
    with SessionLocal() as db:
        try:
            new_user = User(username=username, password=password_hash, email=email, role=role)
            db.add(new_user)
            db.commit()
            logging.info(f'User {username} registered successfully')
            return jsonify({'message': 'Registered successfully'}), 201
        except IntegrityError as e:
            db.rollback()
            logging.error(f'IntegrityError during registration: {e}')
            return jsonify({'error': 'Username or email already exists'}), 400
        except Exception as e:
            db.rollback()
            logging.error(f'Unexpected error during registration: {e}')
            return jsonify({'error': 'Server error'}), 500

@app.route('/api/track-application', methods=['POST'])
def track_application():
    data = request.json
    email = data.get('email')
    if not email:
        return jsonify({'error': 'Email is required'}), 400
    with SessionLocal() as db:
        user = db.query(User).filter_by(email=email).first()
        if not user:
            return jsonify({'error': 'User not found'}), 404
        return jsonify({'approved': user.approved})

@app.route('/api/apply-candidate', methods=['POST'])
@jwt_required()
def apply_candidate():
    current_user = get_jwt_identity()
    data = request.json
    election_id = data.get('election_id')
    name = data.get('name')
    bio = data.get('bio')
    if not all([election_id, name]):
        return jsonify({'error': 'Missing required fields'}), 400
    with SessionLocal() as db:
        try:
            app = CandidateApplication(user_id=current_user['id'], election_id=election_id, name=name, bio=bio)
            db.add(app)
            db.commit()
            return jsonify({'message': 'Application submitted'}), 201
        except Exception as e:
            db.rollback()
            return jsonify({'error': 'Failed to submit application'}), 500

@app.route('/api/vote', methods=['POST'])
@jwt_required()
def vote():
    current_user = get_jwt_identity()
    if current_user['role'] != 'voter':
        return jsonify({'error': 'Access denied'}), 403
    data = request.json
    election_id = data.get('election_id')
    candidate_id = data.get('candidate_id')
    if not all([election_id, candidate_id]):
        return jsonify({'error': 'Missing required fields'}), 400
    with SessionLocal() as db:
        try:
            election = db.query(Election).filter_by(id=election_id, status='ongoing').first()
            if not election:
                return jsonify({'error': 'Election not active'}), 400
            existing_vote = db.query(Vote).filter_by(voter_id=current_user['id'], election_id=election_id).first()
            if existing_vote:
                return jsonify({'error': 'Already voted'}), 400
            new_vote = Vote(voter_id=current_user['id'], election_id=election_id, candidate_id=candidate_id)
            db.add(new_vote)
            candidate = db.query(Candidate).filter_by(id=candidate_id).first()
            candidate.votes += 1
            db.commit()
            return jsonify({'message': 'Vote recorded'}), 201
        except Exception as e:
            db.rollback()
            return jsonify({'error': 'Server error'}), 500

@app.route('/api/elections', methods=['GET'])
@jwt_required(optional=True)
def get_elections():
    with SessionLocal() as db:
        elections = db.query(Election).all()
        return jsonify([{
            'id': e.id,
            'title': e.title,
            'description': e.description,
            'start_date': e.start_date.isoformat(),
            'end_date': e.end_date.isoformat(),
            'status': e.status
        } for e in elections])

@app.route('/api/elections/<int:id>', methods=['GET'])
@jwt_required()
def get_election(id):
    with SessionLocal() as db:
        election = db.query(Election).filter_by(id=id).first()
        if not election:
            return jsonify({'error': 'Election not found'}), 404
        return jsonify({
            'id': election.id,
            'title': election.title,
            'description': election.description,
            'start_date': election.start_date.isoformat(),
            'end_date': election.end_date.isoformat(),
            'status': election.status
        })

@app.route('/api/elections/<int:id>/candidates', methods=['GET'])
@jwt_required()
def get_candidates(id):
    with SessionLocal() as db:
        candidates = db.query(Candidate).filter_by(election_id=id).all()
        return jsonify([{
            'id': c.id,
            'name': c.name,
            'bio': c.bio,
            'votes': c.votes
        } for c in candidates])

@app.route('/api/elections/<int:id>/results', methods=['GET'])
def get_results(id):
    with SessionLocal() as db:
        election = db.query(Election).filter_by(id=id).first()
        if not election:
            return jsonify({'error': 'Election not found'}), 404
        candidates = db.query(Candidate).filter_by(election_id=id).all()
        total_votes = sum(c.votes for c in candidates)
        results = [{
            'id': c.id,
            'name': c.name,
            'votes': c.votes,
            'percentage': round((c.votes / total_votes * 100) if total_votes > 0 else 0, 2)
        } for c in candidates]
        return jsonify({'election': {'title': election.title}, 'totalVotes': total_votes, 'candidates': results})

@app.route('/api/admin/pending-voters', methods=['GET'])
@is_admin
def get_pending_voters():
    with SessionLocal() as db:
        voters = db.query(User).filter_by(role='voter', approved=False).all()
        return jsonify([{
            'id': v.id,
            'username': v.username,
            'email': v.email,
            'created_at': v.created_at.isoformat()
        } for v in voters])

@app.route('/api/admin/approve-voter/<int:voter_id>', methods=['PUT'])
@is_admin
def approve_voter(voter_id):
    with SessionLocal() as db:
        try:
            voter = db.query(User).filter_by(id=voter_id).first()
            if not voter:
                return jsonify({'error': 'Voter not found'}), 404
            voter.approved = True
            db.commit()
            return jsonify({'message': 'Voter approved'})
        except Exception as e:
            db.rollback()
            return jsonify({'error': 'Failed to approve voter'}), 500

@app.route('/api/admin/all-voters', methods=['GET'])
@is_admin
def get_all_voters():
    with SessionLocal() as db:
        voters = db.query(User).filter_by(role='voter').all()
        return jsonify([{
            'id': v.id,
            'username': v.username,
            'email': v.email,
            'approved': v.approved,
            'created_at': v.created_at.isoformat()
        } for v in voters])

@app.route('/api/admin/elections', methods=['GET'])
@is_admin
def get_admin_elections():
    return get_elections()

@app.route('/api/admin/elections', methods=['POST'])
@is_admin
def create_election():
    data = request.json
    title = data.get('title')
    description = data.get('description')
    start_date = data.get('start_date')
    end_date = data.get('end_date')
    if not all([title, start_date, end_date]):
        return jsonify({'error': 'Missing required fields'}), 400
    current_user = get_jwt_identity()
    with SessionLocal() as db:
        try:
            new_election = Election(
                title=title,
                description=description,
                start_date=datetime.fromisoformat(start_date),
                end_date=datetime.fromisoformat(end_date),
                status='upcoming',
                created_by=current_user['id']
            )
            db.add(new_election)
            db.commit()
            return jsonify({'id': new_election.id, 'message': 'Election created'}), 201
        except Exception as e:
            db.rollback()
            return jsonify({'error': 'Failed to create election'}), 500

@app.route('/api/admin/elections/<int:id>', methods=['DELETE'])
@is_admin
def delete_election(id):
    with SessionLocal() as db:
        try:
            db.query(Vote).filter_by(election_id=id).delete()
            db.query(Candidate).filter_by(election_id=id).delete()
            db.query(CandidateApplication).filter_by(election_id=id).delete()
            election = db.query(Election).filter_by(id=id).delete()
            db.commit()
            if election == 0:
                return jsonify({'error': 'Election not found'}), 404
            return jsonify({'message': 'Election deleted'})
        except Exception as e:
            db.rollback()
            return jsonify({'error': 'Server error'}), 500

@app.route('/api/admin/candidates', methods=['GET'])
@is_admin
def get_admin_candidates():
    with SessionLocal() as db:
        candidates = db.execute(text("""
            SELECT c.id, c.name, c.bio, c.votes, c.election_id, e.title as election_title
            FROM candidates c
            JOIN elections e ON c.election_id = e.id
        """)).fetchall()
        return jsonify([{
            'id': c.id,
            'name': c.name,
            'bio': c.bio,
            'votes': c.votes,
            'election_id': c.election_id,
            'election_title': c.election_title
        } for c in candidates])

@app.route('/api/admin/candidates', methods=['POST'])
@is_admin
def create_candidate():
    data = request.json
    election_id = data.get('election_id')
    name = data.get('name')
    bio = data.get('bio')
    if not all([election_id, name]):
        return jsonify({'error': 'Missing required fields'}), 400
    with SessionLocal() as db:
        try:
            new_candidate = Candidate(election_id=election_id, name=name, bio=bio)
            db.add(new_candidate)
            db.commit()
            return jsonify({'message': 'Candidate added'}), 201
        except Exception as e:
            db.rollback()
            return jsonify({'error': 'Failed to add candidate'}), 500

@app.route('/api/admin/candidates/<int:id>', methods=['DELETE'])
@is_admin
def delete_candidate(id):
    with SessionLocal() as db:
        try:
            candidate = db.query(Candidate).filter_by(id=id).delete()
            db.commit()
            if candidate == 0:
                return jsonify({'error': 'Candidate not found'}), 404
            return jsonify({'message': 'Candidate deleted'})
        except Exception as e:
            db.rollback()
            return jsonify({'error': 'Server error'}), 500

@app.route('/api/admin/candidate-applications', methods=['GET'])
@is_admin
def get_candidate_applications():
    with SessionLocal() as db:
        apps = db.execute(text("""
            SELECT ca.id, ca.user_id, ca.election_id, ca.name, ca.bio, ca.status, ca.applied_at, e.title as election_title
            FROM candidate_applications ca
            JOIN elections e ON ca.election_id = e.id
        """)).fetchall()
        return jsonify([{
            'id': a.id,
            'election_id': a.election_id,
            'election_title': a.election_title,
            'name': a.name,
            'bio': a.bio,
            'status': a.status,
            'applied_at': a.applied_at.isoformat()
        } for a in apps])

@app.route('/api/admin/candidate-applications/<int:id>/approve', methods=['PUT'])
@is_admin
def approve_candidate(id):
    with SessionLocal() as db:
        try:
            app = db.query(CandidateApplication).filter_by(id=id).first()
            if not app:
                return jsonify({'error': 'Application not found'}), 404
            app.status = 'approved'
            new_candidate = Candidate(election_id=app.election_id, name=app.name, bio=app.bio)
            db.add(new_candidate)
            db.commit()
            return jsonify({'message': 'Application approved'})
        except Exception as e:
            db.rollback()
            return jsonify({'error': 'Failed to approve'}), 500

@app.route('/api/admin/candidate-applications/<int:id>/reject', methods=['PUT'])
@is_admin
def reject_candidate(id):
    with SessionLocal() as db:
        try:
            app = db.query(CandidateApplication).filter_by(id=id).first()
            if not app:
                return jsonify({'error': 'Application not found'}), 404
            app.status = 'rejected'
            db.commit()
            return jsonify({'message': 'Application rejected'})
        except Exception as e:
            db.rollback()
            return jsonify({'error': 'Failed to reject'}), 500

@app.route('/api/me', methods=['GET'])
@jwt_required()
def me():
    current_user = get_jwt_identity()
    return jsonify(current_user)

if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    app.run(
        host='0.0.0.0',
        debug=os.getenv('FLASK_DEBUG', 'false').lower() == 'true',
        port=int(os.getenv('PORT', '5000'))
    )
