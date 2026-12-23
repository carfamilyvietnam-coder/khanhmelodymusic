import hashlib
import json
import math
import os
import subprocess
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

import imageio_ffmpeg
from botocore.exceptions import BotoCoreError, ClientError
from cryptography.fernet import Fernet, InvalidToken
from flask import Blueprint, current_app, jsonify, redirect, request, send_file
from flask_jwt_extended import jwt_required
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
from sqlalchemy.exc import IntegrityError
from werkzeug.utils import secure_filename

from app import db
from app.models.song import Song
from app.models.tiktok import TikTokAccount, TikTokPost
from app.routes.upload import get_r2_client, normalize_audio_key
from app.security import admin_required

tiktok_bp = Blueprint('tiktok', __name__)
API_BASE = 'https://open.tiktokapis.com'
VIDEO_CHUNK_SIZE = 10 * 1024 * 1024
VIDEO_MAX_CHUNK_SIZE = 64 * 1024 * 1024
VIDEO_MAX_SIZE = 4 * 1024 * 1024 * 1024


class TikTokError(RuntimeError):
    pass


def _fernet():
    key = current_app.config.get('TIKTOK_TOKEN_ENCRYPTION_KEY')
    if not key:
        raise TikTokError('TikTok token encryption is not configured.')
    import base64
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(key.encode('utf-8')).digest()))


def _encrypt_token(value):
    return _fernet().encrypt(value.encode('utf-8')).decode('ascii')


def _decrypt_token(value):
    try:
        return _fernet().decrypt(value.encode('ascii')).decode('utf-8')
    except (InvalidToken, ValueError, UnicodeError) as error:
        raise TikTokError('Stored TikTok credentials cannot be decrypted; reconnect the account.') from error


def _required_settings(*names):
    missing = [name for name in names if not current_app.config.get(name)]
    if missing:
        raise TikTokError(f'Configure TikTok settings on the backend first: {", ".join(missing)}.')


def _request_json(url, payload=None, token=None, form=False, timeout=30):
    headers = {'Accept': 'application/json'}
    data = None
    if payload is not None:
        if form:
            data = urlencode(payload).encode('utf-8')
            headers['Content-Type'] = 'application/x-www-form-urlencoded'
        else:
            data = json.dumps(payload).encode('utf-8')
            headers['Content-Type'] = 'application/json; charset=UTF-8'
    if token:
        headers['Authorization'] = f'Bearer {token}'
    req = Request(url, data=data, headers=headers, method='POST')
    try:
        with urlopen(req, timeout=timeout) as response:
            parsed = json.loads(response.read().decode('utf-8'))
    except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError) as error:
        current_app.logger.warning('TikTok API request failed: %s', error)
        raise TikTokError('TikTok API is temporarily unavailable; try again later.') from error
    error = parsed.get('error', {})
    if isinstance(error, dict) and error.get('code') not in ('ok', 'success', None):
        message = error.get('message') or error.get('code')
        raise TikTokError(f'TikTok rejected the request: {message}')
    if isinstance(error, str) and error not in ('', 'ok', 'success'):
        raise TikTokError(f'TikTok rejected the request: {parsed.get("error_description") or error}')
    return parsed.get('data', parsed)


def _save_tokens(token_data):
    if not all(token_data.get(field) for field in ('open_id', 'access_token', 'refresh_token')):
        raise TikTokError('TikTok did not return the required account tokens.')
    now = datetime.utcnow()
    account = db.session.get(TikTokAccount, 1)
    if account is None:
        account = TikTokAccount(id=1, open_id=token_data['open_id'])
        db.session.add(account)
    account.open_id = token_data['open_id']
    account.access_token = _encrypt_token(token_data['access_token'])
    account.refresh_token = _encrypt_token(token_data['refresh_token'])
    account.access_token_expires_at = now + timedelta(seconds=int(token_data.get('expires_in', 7200)))
    account.refresh_token_expires_at = now + timedelta(seconds=int(token_data.get('refresh_expires_in', 15552000)))
    account.scopes = token_data.get('scope', '')
    db.session.commit()
    return account


def _access_token(account):
    if account.access_token_expires_at <= datetime.utcnow() + timedelta(minutes=5):
        _required_settings('TIKTOK_CLIENT_KEY', 'TIKTOK_CLIENT_SECRET')
        if account.refresh_token_expires_at <= datetime.utcnow():
            raise TikTokError('TikTok authorization expired; reconnect the account.')
        token_data = _request_json(
            f'{API_BASE}/v2/oauth/token/',
            {
                'client_key': current_app.config['TIKTOK_CLIENT_KEY'],
                'client_secret': current_app.config['TIKTOK_CLIENT_SECRET'],
                'grant_type': 'refresh_token',
                'refresh_token': _decrypt_token(account.refresh_token),
            },
            form=True,
        )
        _save_tokens(token_data)
        account = db.session.get(TikTokAccount, 1)
    return _decrypt_token(account.access_token)


def _creator_info(account):
    return _request_json(
        f'{API_BASE}/v2/post/publish/creator_info/query/',
        {},
        token=_access_token(account),
    )


def _account_image():
    configured = current_app.config.get('TIKTOK_BACKGROUND_IMAGE')
    if configured:
        path = Path(configured)
    else:
        path = Path(__file__).resolve().parents[3] / 'frontend' / 'public-app' / 'public' / 'social-preview.png'
    if not path.is_file():
        raise TikTokError('The KhanhMelody TikTok background image is missing.')
    return path


def _make_vertical_background(source_path, output_path, song):
    image = Image.open(source_path).convert('RGB')
    background = ImageOps.fit(image, (1080, 1920), method=Image.Resampling.LANCZOS)
    background = background.filter(ImageFilter.GaussianBlur(18))
    overlay = Image.new('RGBA', background.size, (12, 12, 20, 145))
    canvas = Image.alpha_composite(background.convert('RGBA'), overlay)
    draw = ImageDraw.Draw(canvas)
    font_dir = Path(os.environ.get('WINDIR', 'C:\\Windows')) / 'Fonts'
    font_path = font_dir / 'arial.ttf'
    title_font = ImageFont.truetype(str(font_path), 72) if font_path.is_file() else ImageFont.load_default()
    artist_font = ImageFont.truetype(str(font_path), 42) if font_path.is_file() else ImageFont.load_default()
    draw.rounded_rectangle((70, 650, 1010, 1280), radius=42, fill=(15, 15, 24, 178), outline=(255, 255, 255, 55), width=2)
    title = str(song.title or 'KhanhMelody')
    artist = str(song.artist or '')
    draw.text((120, 830), title[:180], font=title_font, fill=(255, 255, 255, 255), spacing=18)
    draw.text((120, 1040), artist[:180], font=artist_font, fill=(232, 213, 244, 255))
    draw.text((120, 1160), 'KhanhMelody', font=artist_font, fill=(245, 161, 188, 255))
    canvas.convert('RGB').save(output_path, format='PNG')


def _download_audio(song, path):
    key = normalize_audio_key(song.audio_url)
    try:
        with Path(path).open('wb') as output:
            get_r2_client().download_fileobj(
                current_app.config['R2_BUCKET_NAME'],
                key,
                output,
            )
    except (BotoCoreError, ClientError, OSError) as error:
        current_app.logger.exception('Could not download song audio for TikTok conversion.')
        raise TikTokError('Could not read the original song from storage.') from error
    digest = hashlib.sha256()
    with Path(path).open('rb') as audio:
        for chunk in iter(lambda: audio.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _transcode_video(audio_path, image_path, video_path, song):
    command = [
        imageio_ffmpeg.get_ffmpeg_exe(), '-nostdin', '-hide_banner', '-loglevel', 'error', '-y',
        '-loop', '1', '-framerate', '30', '-i', os.fspath(image_path),
        '-i', os.fspath(audio_path),
        '-map', '0:v:0', '-map', '1:a:0',
        '-vf', 'scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920',
        '-c:v', 'libx264', '-preset', 'veryfast', '-tune', 'stillimage', '-pix_fmt', 'yuv420p',
        '-c:a', 'aac', '-b:a', '192k', '-ac', '2', '-ar', '44100', '-shortest', '-movflags', '+faststart',
        '-metadata', f'title={song.title}', '-metadata', f'artist={song.artist}',
        '-f', 'mp4', os.fspath(video_path),
    ]
    try:
        subprocess.run(
            command,
            check=True,
            capture_output=True,
            text=True,
            timeout=current_app.config.get('TIKTOK_TRANSCODE_TIMEOUT', 1800),
        )
    except (OSError, subprocess.SubprocessError) as error:
        current_app.logger.error('TikTok video transcoding failed: %s', getattr(error, 'stderr', None) or error)
        raise TikTokError('Could not convert the song to a TikTok video.') from error
    if not Path(video_path).is_file() or Path(video_path).stat().st_size == 0:
        raise TikTokError('Video conversion did not create an MP4 file.')


def _upload_video(account, video_path, song, creator):
    size = Path(video_path).stat().st_size
    if not 0 < size <= VIDEO_MAX_SIZE:
        raise TikTokError('The generated video is empty or exceeds TikTok’s 4 GB limit.')
    if size <= VIDEO_MAX_CHUNK_SIZE:
        chunk_size = size
    else:
        chunk_size = VIDEO_CHUNK_SIZE
        total_chunks = math.ceil(size / chunk_size)
        if size - (total_chunks - 1) * chunk_size < 5 * 1024 * 1024:
            total_chunks -= 1
            chunk_size = math.ceil(size / total_chunks)
    total_chunks = math.ceil(size / chunk_size)
    caption = f'{song.title} — {song.artist} | KhanhMelody'
    access_token = _access_token(account)
    initialized = _request_json(
        f'{API_BASE}/v2/post/publish/video/init/',
        {
            'post_info': {
                'title': caption[:2200],
                'privacy_level': 'SELF_ONLY',
                'disable_duet': bool(creator.get('duet_disabled', False)),
                'disable_comment': bool(creator.get('comment_disabled', False)),
                'disable_stitch': bool(creator.get('stitch_disabled', False)),
                'video_cover_timestamp_ms': 1000,
            },
            'source_info': {
                'source': 'FILE_UPLOAD',
                'video_size': size,
                'chunk_size': chunk_size,
                'total_chunk_count': total_chunks,
            },
        },
        token=access_token,
    )
    publish_id, upload_url = initialized.get('publish_id'), initialized.get('upload_url')
    parsed_upload_url = urlparse(upload_url or '')
    upload_host = parsed_upload_url.hostname or ''
    if (
        not publish_id
        or parsed_upload_url.scheme != 'https'
        or not upload_host.endswith('.tiktokapis.com')
    ):
        raise TikTokError('TikTok returned an invalid video upload response.')

    with Path(video_path).open('rb') as video:
        for chunk_index in range(total_chunks):
            start = chunk_index * chunk_size
            chunk = video.read(chunk_size)
            end = start + len(chunk) - 1
            req = Request(
                upload_url,
                data=chunk,
                headers={
                    'Content-Type': 'video/mp4',
                    'Content-Length': str(len(chunk)),
                    'Content-Range': f'bytes {start}-{end}/{size}',
                },
                method='PUT',
            )
            try:
                with urlopen(req, timeout=120) as response:
                    if response.status not in (200, 201, 206):
                        raise TikTokError('TikTok did not accept a video upload chunk.')
            except (HTTPError, URLError, TimeoutError, OSError) as error:
                raise TikTokError('TikTok video upload failed; retry the post from Admin.') from error
    return publish_id, caption


def _update_post_status(post, account):
    if not post.publish_id:
        return post
    result = _request_json(
        f'{API_BASE}/v2/post/publish/status/fetch/',
        {'publish_id': post.publish_id},
        token=_access_token(account),
    )
    remote_status = result.get('status')
    if remote_status == 'PUBLISH_COMPLETE':
        post.status = 'posted'
        post.posted_at = datetime.utcnow()
        post.cleanup_after = post.posted_at + timedelta(hours=24)
        post.error_message = None
        db.session.commit()
    elif remote_status in ('FAILED', 'PUBLISH_FAILED'):
        post.status = 'failed'
        post.error_message = (result.get('fail_reason') or 'TikTok could not publish this video.')[:1000]
        if post.video_path:
            path = Path(post.video_path)
            try:
                if path.is_file():
                    path.unlink()
                post.video_path = None
            except OSError:
                current_app.logger.exception('Could not remove failed TikTok MP4 %s', post.id)
        db.session.commit()
    return post


def _video_directory():
    video_dir = current_app.config.get('TIKTOK_VIDEO_DIR')
    if not video_dir:
        video_dir = Path(current_app.instance_path) / 'tiktok-videos'
    video_dir = Path(video_dir)
    video_dir.mkdir(parents=True, exist_ok=True)
    return video_dir


def _convert_song(song):
    _required_settings('R2_BUCKET_NAME', 'R2_ACCOUNT_ID', 'R2_ACCESS_KEY_ID', 'R2_SECRET_ACCESS_KEY')
    post = None
    video_path = None
    try:
        with tempfile.TemporaryDirectory(prefix='khanhmelody-tiktok-') as temp_dir:
            audio_path = Path(temp_dir) / 'source-audio'
            background_path = Path(temp_dir) / 'background.png'
            digest = _download_audio(song, audio_path)
            post = TikTokPost.query.filter_by(audio_sha256=digest).with_for_update().first()
            if post and post.status in ('processing', 'converted', 'uploaded', 'posted'):
                return {'duplicate': True, 'post': post}
            video_dir = _video_directory()
            video_path = video_dir / f'{digest}.mp4'
            if post and post.status == 'downloaded' and video_path.is_file():
                post.status = 'converted'
                post.cleanup_after = datetime.utcnow() + timedelta(hours=24)
                post.error_message = None
                db.session.commit()
                return {'duplicate': False, 'post': post}
            if post:
                post.song_id = song.id
                post.caption = f'{song.title} — {song.artist} | KhanhMelody'
                post.status = 'processing'
                post.error_message = None
                post.publish_id = None
                post.posted_at = None
                post.cleanup_after = None
                if post.video_path and Path(post.video_path).is_file():
                    Path(post.video_path).unlink()
            else:
                post = TikTokPost(
                    song_id=song.id,
                    audio_sha256=digest,
                    status='processing',
                    caption=f'{song.title} — {song.artist} | KhanhMelody',
                )
                db.session.add(post)
                try:
                    db.session.commit()
                except IntegrityError:
                    db.session.rollback()
                    existing = TikTokPost.query.filter_by(audio_sha256=digest).first()
                    return {'duplicate': True, 'post': existing}
            db.session.commit()

            _make_vertical_background(_account_image(), background_path, song)
            _transcode_video(audio_path, background_path, video_path, song)
            post.video_path = os.fspath(video_path)
            post.status = 'converted'
            post.cleanup_after = datetime.utcnow() + timedelta(hours=24)
            post.error_message = None
            db.session.commit()
    except Exception as error:
        if post is not None:
            post.status = 'failed'
            post.error_message = str(error)[:1000]
            db.session.commit()
        if video_path and video_path.is_file() and (post is None or post.status == 'failed'):
            try:
                video_path.unlink()
            except OSError:
                current_app.logger.exception('Could not remove failed TikTok MP4')
        raise
    return {'duplicate': False, 'post': post}


def _publish_song(song):
    _required_settings(
        'TIKTOK_CLIENT_KEY', 'TIKTOK_CLIENT_SECRET', 'TIKTOK_TOKEN_ENCRYPTION_KEY',
    )
    account = db.session.get(TikTokAccount, 1)
    if account is None:
        raise TikTokError('Connect a TikTok account before posting.')
    creator = _creator_info(account)
    if 'SELF_ONLY' not in creator.get('privacy_level_options', []):
        raise TikTokError('TikTok does not allow private posts for the connected account.')
    max_duration = creator.get('max_video_post_duration_sec')
    if song.duration and max_duration and song.duration > max_duration:
        raise TikTokError(f'This song exceeds the connected TikTok account’s {max_duration}-second video limit.')

    post = TikTokPost.query.filter_by(song_id=song.id, status='converted').order_by(TikTokPost.created_at.desc()).first()
    if post is None or not post.video_path or not Path(post.video_path).is_file():
        raise TikTokError('Convert this song to MP4 before choosing the TikTok action.')
    publish_id, caption = _upload_video(account, post.video_path, song, creator)
    account.username = creator.get('creator_username')
    post.publish_id = publish_id
    post.caption = caption
    post.status = 'uploaded'
    post.error_message = None
    db.session.commit()
    return {'duplicate': False, 'post': post, 'creator': creator}


def cleanup_expired_videos():
    account = db.session.get(TikTokAccount, 1)
    pending = TikTokPost.query.filter_by(status='uploaded').all()
    if pending and account is not None:
        for post in pending:
            try:
                _update_post_status(post, account)
            except TikTokError:
                current_app.logger.exception('Could not check TikTok post status during cleanup')
    now = datetime.utcnow()
    expired = TikTokPost.query.filter(
        TikTokPost.status.in_(('posted', 'converted', 'downloaded')),
        TikTokPost.cleanup_after <= now,
        TikTokPost.video_path.is_not(None),
    ).all()
    removed = 0
    for post in expired:
        path = Path(post.video_path)
        try:
            if path.is_file():
                path.unlink()
                removed += 1
            post.video_path = None
            db.session.commit()
        except OSError:
            db.session.rollback()
            current_app.logger.exception('Could not remove expired TikTok video %s', post.id)
    return removed


@tiktok_bp.get('/connect')
@jwt_required()
@admin_required
def connect_tiktok():
    try:
        _required_settings('TIKTOK_CLIENT_KEY', 'TIKTOK_CLIENT_SECRET', 'TIKTOK_REDIRECT_URI', 'TIKTOK_TOKEN_ENCRYPTION_KEY')
    except TikTokError as error:
        return jsonify({'error': str(error)}), 503
    state = URLSafeTimedSerializer(current_app.config['SECRET_KEY'], salt='tiktok-oauth-state').dumps({
        'nonce': os.urandom(24).hex(),
    })
    authorization_url = 'https://www.tiktok.com/v2/auth/authorize/?' + urlencode({
        'client_key': current_app.config['TIKTOK_CLIENT_KEY'],
        'scope': 'user.info.basic,video.publish',
        'response_type': 'code',
        'redirect_uri': current_app.config['TIKTOK_REDIRECT_URI'],
        'state': state,
    })
    return jsonify({'authorization_url': authorization_url}), 200


@tiktok_bp.get('/oauth/callback')
def tiktok_oauth_callback():
    try:
        state = URLSafeTimedSerializer(current_app.config['SECRET_KEY'], salt='tiktok-oauth-state')
        state.loads(request.args.get('state', ''), max_age=600)
        code = request.args.get('code')
        if not code:
            raise TikTokError('TikTok authorization was cancelled or failed.')
        _required_settings('TIKTOK_CLIENT_KEY', 'TIKTOK_CLIENT_SECRET', 'TIKTOK_REDIRECT_URI', 'TIKTOK_TOKEN_ENCRYPTION_KEY')
        token_data = _request_json(
            f'{API_BASE}/v2/oauth/token/',
            {
                'client_key': current_app.config['TIKTOK_CLIENT_KEY'],
                'client_secret': current_app.config['TIKTOK_CLIENT_SECRET'],
                'code': code,
                'grant_type': 'authorization_code',
                'redirect_uri': current_app.config['TIKTOK_REDIRECT_URI'],
            },
            form=True,
        )
        account = _save_tokens(token_data)
        try:
            creator = _creator_info(account)
            account.username = creator.get('creator_username')
            db.session.commit()
        except TikTokError:
            current_app.logger.exception('TikTok connected, but creator profile could not be loaded yet.')
        target = current_app.config['TIKTOK_ADMIN_RETURN_URL']
        separator = '&' if '?' in target else '?'
        return redirect(f'{target}{separator}tiktok=connected', code=302)
    except (BadSignature, SignatureExpired):
        return 'TikTok authorization state expired or invalid. Return to Admin and reconnect.', 400
    except TikTokError as error:
        current_app.logger.warning('TikTok OAuth callback failed: %s', error)
        return str(error), 400


@tiktok_bp.get('/status')
@jwt_required()
@admin_required
def tiktok_status():
    account = db.session.get(TikTokAccount, 1)
    posts = TikTokPost.query.order_by(TikTokPost.created_at.desc()).limit(200).all()
    return jsonify({
        'connected': account is not None,
        'username': account.username if account else None,
        'posts': [post.to_dict() for post in posts],
    }), 200


@tiktok_bp.post('/songs/<int:song_id>/publish')
@jwt_required()
@admin_required
def publish_tiktok_song(song_id):
    song = db.session.get(Song, song_id)
    if song is None:
        return jsonify({'error': 'Song not found'}), 404
    try:
        result = _publish_song(song)
    except TikTokError as error:
        current_app.logger.warning('TikTok post failed for song %s: %s', song_id, error)
        return jsonify({'error': str(error)}), 503
    post = result['post']
    return jsonify({
        'duplicate': result['duplicate'],
        'status': post.status,
        'post': post.to_dict(),
        'creator': {
            'username': result['creator'].get('creator_username'),
            'nickname': result['creator'].get('creator_nickname'),
        },
    }), 200 if result['duplicate'] else 202


@tiktok_bp.post('/songs/<int:song_id>/convert')
@jwt_required()
@admin_required
def convert_tiktok_song(song_id):
    song = db.session.get(Song, song_id)
    if song is None:
        return jsonify({'error': 'Song not found'}), 404
    try:
        result = _convert_song(song)
    except TikTokError as error:
        current_app.logger.warning('Could not convert song %s for TikTok: %s', song_id, error)
        return jsonify({'error': str(error)}), 503
    return jsonify({
        'duplicate': result['duplicate'],
        'post': result['post'].to_dict(),
    }), 200 if result['duplicate'] else 201


@tiktok_bp.get('/posts/<int:post_id>/download')
@jwt_required()
@admin_required
def download_tiktok_video(post_id):
    post = db.session.get(TikTokPost, post_id)
    if post is None:
        return jsonify({'error': 'TikTok video not found'}), 404
    if post.status not in ('converted', 'downloaded') or not post.video_path:
        return jsonify({'error': 'Convert the song to MP4 before downloading it.'}), 409
    video_path = Path(post.video_path).resolve()
    video_dir = _video_directory().resolve()
    try:
        video_path.relative_to(video_dir)
    except ValueError:
        current_app.logger.error('TikTok download path escaped configured video directory for post %s', post.id)
        return jsonify({'error': 'TikTok video storage path is invalid.'}), 500
    if not video_path.is_file():
        return jsonify({'error': 'The converted MP4 has expired; convert the song again.'}), 404
    song = db.session.get(Song, post.song_id)
    filename = secure_filename(f'{song.title if song else "KhanhMelody"}.mp4') or 'KhanhMelody.mp4'
    post.status = 'downloaded'
    if post.cleanup_after is None:
        post.cleanup_after = datetime.utcnow() + timedelta(hours=24)
    db.session.commit()
    return send_file(
        video_path,
        mimetype='video/mp4',
        as_attachment=True,
        download_name=filename,
        conditional=False,
        max_age=0,
    )


@tiktok_bp.post('/posts/<int:post_id>/status')
@jwt_required()
@admin_required
def refresh_tiktok_post_status(post_id):
    post = db.session.get(TikTokPost, post_id)
    if post is None:
        return jsonify({'error': 'TikTok post not found'}), 404
    account = db.session.get(TikTokAccount, 1)
    if account is None:
        return jsonify({'error': 'Connect a TikTok account first'}), 409
    try:
        _update_post_status(post, account)
    except TikTokError as error:
        current_app.logger.warning('Could not refresh TikTok status for post %s: %s', post_id, error)
        return jsonify({'error': str(error)}), 503
    return jsonify({'post': post.to_dict()}), 200
