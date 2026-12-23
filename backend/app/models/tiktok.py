from datetime import datetime

from app import db


class TikTokAccount(db.Model):
    __tablename__ = 'tiktok_accounts'

    id = db.Column(db.Integer, primary_key=True)
    open_id = db.Column(db.String(255), nullable=False)
    username = db.Column(db.String(255))
    access_token = db.Column(db.Text, nullable=False)
    refresh_token = db.Column(db.Text, nullable=False)
    access_token_expires_at = db.Column(db.DateTime, nullable=False)
    refresh_token_expires_at = db.Column(db.DateTime, nullable=False)
    scopes = db.Column(db.Text, nullable=False, default='')
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class TikTokPost(db.Model):
    __tablename__ = 'tiktok_posts'

    id = db.Column(db.Integer, primary_key=True)
    song_id = db.Column(db.Integer, db.ForeignKey('songs.id'), nullable=False, index=True)
    audio_sha256 = db.Column(db.String(64), nullable=False, unique=True, index=True)
    publish_id = db.Column(db.String(255), unique=True)
    status = db.Column(db.String(32), nullable=False, default='processing', index=True)
    video_path = db.Column(db.Text)
    caption = db.Column(db.String(2200), nullable=False)
    error_message = db.Column(db.String(1000))
    posted_at = db.Column(db.DateTime)
    cleanup_after = db.Column(db.DateTime, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    song = db.relationship('Song')

    def to_dict(self):
        return {
            'id': self.id,
            'song_id': self.song_id,
            'audio_sha256': self.audio_sha256,
            'publish_id': self.publish_id,
            'status': self.status,
            'caption': self.caption,
            'error_message': self.error_message,
            'posted_at': self.posted_at.isoformat() if self.posted_at else None,
            'cleanup_after': self.cleanup_after.isoformat() if self.cleanup_after else None,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }
