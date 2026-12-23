from datetime import date

from sqlalchemy import UniqueConstraint

from app import db


class SiteVisit(db.Model):
    __tablename__ = 'site_visits'
    __table_args__ = (
        UniqueConstraint('visitor_hash', 'visit_date', name='uq_site_visit_visitor_date'),
    )

    id = db.Column(db.Integer, primary_key=True)
    visitor_hash = db.Column(db.String(64), nullable=False, index=True)
    visit_date = db.Column(db.Date, nullable=False, index=True, default=date.today)
