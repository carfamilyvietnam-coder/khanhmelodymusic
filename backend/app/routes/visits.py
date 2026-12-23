import hashlib
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import jwt_required
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from app import db
from app.models.site_visit import SiteVisit
from app.security import admin_required

visits_bp = Blueprint('visits', __name__)
VIETNAM_TIMEZONE = ZoneInfo('Asia/Ho_Chi_Minh')


@visits_bp.route('/public/visits', methods=['POST'])
def record_public_visit():
    data = request.get_json(silent=True) or {}
    visitor_id = data.get('visitor_id')
    if not isinstance(visitor_id, str) or not re.fullmatch(
        r'[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[1-8][0-9a-fA-F]{3}-[89abAB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}',
        visitor_id,
    ):
        return jsonify({'error': 'A valid visitor ID is required'}), 400

    visitor_hash = hashlib.sha256(visitor_id.lower().encode('ascii')).hexdigest()
    visit_date = datetime.now(VIETNAM_TIMEZONE).date()
    db.session.add(SiteVisit(visitor_hash=visitor_hash, visit_date=visit_date))
    try:
        db.session.commit()
        return jsonify({'recorded': True, 'date': visit_date.isoformat()}), 201
    except IntegrityError:
        db.session.rollback()
        return jsonify({'recorded': False, 'date': visit_date.isoformat()}), 200
    except Exception:
        db.session.rollback()
        current_app.logger.exception('Could not record public website visit')
        return jsonify({'error': 'Could not record website visit'}), 500


@visits_bp.route('/admin/visits', methods=['GET'])
@jwt_required()
@admin_required
def get_visit_summary():
    today = datetime.now(VIETNAM_TIMEZONE).date()
    week_start = today - timedelta(days=today.weekday())
    month_start = today.replace(day=1)
    year_start = today.replace(month=1, day=1)
    history_start = today - timedelta(days=29)

    def count_from(start_date):
        return SiteVisit.query.filter(SiteVisit.visit_date >= start_date).count()

    daily_counts = dict(
        db.session.query(SiteVisit.visit_date, func.count(SiteVisit.id))
        .filter(SiteVisit.visit_date >= history_start, SiteVisit.visit_date <= today)
        .group_by(SiteVisit.visit_date)
        .all()
    )
    daily_history = [
        {
            'date': (history_start + timedelta(days=offset)).isoformat(),
            'visits': daily_counts.get(history_start + timedelta(days=offset), 0),
        }
        for offset in range(30)
    ]

    return jsonify({
        'today': SiteVisit.query.filter_by(visit_date=today).count(),
        'week_to_date': count_from(week_start),
        'month_to_date': count_from(month_start),
        'year_to_date': count_from(year_start),
        'all_time': SiteVisit.query.count(),
        'daily_history': daily_history,
    }), 200
