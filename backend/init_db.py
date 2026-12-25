import os
import secrets

from dotenv import load_dotenv
from sqlalchemy import inspect

load_dotenv()

from app import create_app, db
from app.models.user import User
from app.models.wallet import Wallet


def init_database():
    app = create_app(os.getenv('FLASK_ENV', 'production'))
    with app.app_context():
        db.create_all()
        columns = {column['name'] for column in inspect(db.engine).get_columns('songs')}
        if 'video_url' not in columns:
            db.session.execute(db.text('ALTER TABLE songs ADD COLUMN video_url TEXT'))
            db.session.commit()

        username = os.getenv('INITIAL_ADMIN_USERNAME')
        email = os.getenv('INITIAL_ADMIN_EMAIL')
        password = os.getenv('INITIAL_ADMIN_PASSWORD')
        if not username and not email:
            print('Database initialized. No administrator was created; configure INITIAL_ADMIN_* to bootstrap one.')
            return
        if not username or not email:
            raise RuntimeError('Set INITIAL_ADMIN_USERNAME and INITIAL_ADMIN_EMAIL together to bootstrap an administrator.')
        if password and not 16 <= len(password) <= 72:
            raise RuntimeError('INITIAL_ADMIN_PASSWORD must be between 16 and 72 characters when provided.')

        existing_admin = User.query.filter_by(role='admin').first()
        if existing_admin:
            if existing_admin.username != username.strip() or existing_admin.email.lower() != email.strip().lower():
                raise RuntimeError('An administrator already exists. Its username and email cannot be changed by this script.')
            if password:
                existing_admin.set_password(password)
                db.session.commit()
                print('Existing administrator password updated. Remove INITIAL_ADMIN_* variables now.')
            else:
                print('Administrator already exists. No password was changed.')
            return
        if User.query.filter(
                (User.username == username) | (User.email == email.lower())).first():
            raise RuntimeError('The requested initial administrator username or email is already in use.')

        admin = User(username=username.strip(), email=email.strip().lower(), role='admin', is_active=True)
        admin.set_password(password or secrets.token_urlsafe(48))
        db.session.add(admin)
        db.session.flush()
        db.session.add(Wallet(user_id=admin.id, balance=0))
        db.session.commit()
        if password:
            print('Initial administrator created. Remove INITIAL_ADMIN_* variables now.')
        else:
            print('Initial administrator created without a usable password. Set INITIAL_ADMIN_PASSWORD to enable remote login.')


if __name__ == '__main__':
    init_database()
