import hashlib
import hmac
from ipaddress import ip_address
from functools import wraps
from urllib.parse import urlsplit

from flask import current_app, jsonify, request
from flask_jwt_extended import get_jwt_identity

from app import db
from app.models.user import User


def is_local_server_request():
    remote_addr = request.remote_addr
    try:
        return (
            remote_addr is not None
            and ip_address(remote_addr).is_loopback
            and urlsplit(f'http://{request.host}').hostname in ('localhost', '127.0.0.1')
            and not request.headers.get('CF-Connecting-IP')
        )
    except ValueError:
        return False


def password_token_version(user):
    secret = current_app.config['JWT_SECRET_KEY']
    return hmac.new(
        secret.encode('utf-8'),
        user.password_hash.encode('utf-8'),
        hashlib.sha256,
    ).hexdigest()


def current_user():
    identity = get_jwt_identity()
    if identity is None:
        return None
    try:
        user_id = int(identity)
    except (TypeError, ValueError):
        return None
    user = db.session.get(User, user_id)
    if user is None or not user.is_active:
        return None
    return user


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = current_user()
        if user is None:
            return jsonify({'error': 'Active account required'}), 401
        if user.role == 'admin' and not is_local_server_request():
            return jsonify({'error': 'Admin access is available only on the server'}), 403
        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = current_user()
        if user is None:
            return jsonify({'error': 'Active account required'}), 401
        if user.role != 'admin':
            return jsonify({'error': 'Admin access required'}), 403
        if not is_local_server_request():
            return jsonify({'error': 'Admin access is available only on the server'}), 403
        return view(*args, **kwargs)

    return wrapped
