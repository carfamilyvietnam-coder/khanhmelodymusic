import array
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from datetime import datetime
from decimal import Decimal, InvalidOperation

from flask import Blueprint, current_app, jsonify, request, send_file
from flask_jwt_extended import jwt_required
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from app import db
from app.models.guest_download import GuestCustomer, GuestDownloadClaim
from app.models.song import Song
from app.models.transaction import Transaction
from app.models.wallet import Wallet
from app.streams import playlist_url, publish_stream_catalog
from app.security import admin_required, current_user, login_required

songs_bp = Blueprint('songs', __name__)
GUEST_DOWNLOAD_PRICE = Decimal('50000.00')


def normalize_guest_phone(value):
    if not isinstance(value, str):
        return None
    compact = re.sub(r'[\s().-]', '', value)
    if not re.fullmatch(r'\+?\d{9,15}', compact):
        return None
    digits = compact.lstrip('+')
    if digits.startswith('0'):
        digits = f'84{digits[1:]}'
    return digits


def has_paid(user_id, song_id):
    return Transaction.query.filter_by(
        user_id=user_id,
        song_id=song_id,
        transaction_type='purchase',
        status='completed',
    ).first() is not None


def can_access_song(user, song):
    return user.role == 'admin' or Decimal(str(song.price or 0)) <= 0 or has_paid(user.id, song.id)


def song_stream_url(song, as_attachment=False):
    from app.routes.upload import create_read_url
    if as_attachment:
        return create_read_url(song.audio_url, as_attachment=True)
    return playlist_url(song.audio_url)


def publish_catalog_response():
    try:
        publish_stream_catalog()
    except (RuntimeError, ValueError):
        current_app.logger.exception('Could not update the public HLS song catalog')
        return jsonify({
            'error': 'Song changes were saved, but the public catalog could not be updated. Retry catalog publishing.'
        }), 503
    return None


def estimate_audio_bpm(audio_path, ffmpeg):
    return analyze_audio_rhythm(audio_path, ffmpeg)[0]


def analyze_audio_rhythm(audio_path, ffmpeg):
    result = subprocess.run(
        [
            ffmpeg, '-nostdin', '-v', 'error', '-i', audio_path, '-vn',
            '-ac', '1', '-ar', '200', '-f', 's16le', 'pipe:1',
        ],
        capture_output=True,
        check=False,
        timeout=120,
    )
    if result.returncode:
        raise RuntimeError('Could not analyze the audio rhythm')

    samples = array.array('h')
    samples.frombytes(result.stdout[:len(result.stdout) - len(result.stdout) % 4])
    if sys.byteorder == 'big':
        samples.byteswap()
    if not samples:
        raise RuntimeError('The audio file contains no analyzable samples')

    envelope = []
    for index in range(0, len(samples) - 1, 2):
        envelope.append((abs(samples[index]) + abs(samples[index + 1])) / 2)
    onset = [max(0.0, value - envelope[index - 1]) for index, value in enumerate(envelope) if index]
    if len(onset) < 100:
        raise RuntimeError('The audio file is too short to analyze its rhythm')

    mean = sum(onset) / len(onset)
    onset = [value - mean for value in onset]
    best_lag = 0
    best_score = float('-inf')
    min_lag, max_lag = 25, min(150, len(onset) // 2)
    for lag in range(min_lag, max_lag + 1):
        score = sum(onset[index] * onset[index - lag] for index in range(lag, len(onset)))
        if score > best_score:
            best_lag, best_score = lag, score
    if best_lag == 0 or best_score <= 0:
        raise RuntimeError('Could not estimate a steady audio rhythm')
    phase_scores = [
        sum(onset[index] for index in range(phase, len(onset), best_lag))
        for phase in range(best_lag)
    ]
    beat_phase = phase_scores.index(max(phase_scores)) / 100
    return round(6000 / best_lag), beat_phase


def create_default_background(output_path):
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    width, height = 1280, 720
    image = Image.new('RGB', (width, height))
    draw = ImageDraw.Draw(image)
    for y in range(height):
        blend = y / height
        color = (
            int(48 - 32 * blend),
            int(37 - 20 * blend),
            int(63 - 46 * blend),
        )
        draw.line((0, y, width, y), fill=color)

    glow = Image.new('RGBA', (width, height))
    ImageDraw.Draw(glow).ellipse((590, 45, 1110, 565), fill=(169, 149, 255, 46))
    image = Image.alpha_composite(image.convert('RGBA'), glow.filter(ImageFilter.GaussianBlur(58)))
    draw = ImageDraw.Draw(image)

    center_x, center_y = 850, 315
    radius = 218
    draw.ellipse(
        (center_x - radius - 18, center_y - radius - 18,
         center_x + radius + 18, center_y + radius + 18),
        fill=(169, 149, 255, 15),
    )
    draw.ellipse(
        (center_x - radius, center_y - radius, center_x + radius, center_y + radius),
        fill=(13, 13, 20, 255),
        outline=(255, 255, 255, 45),
        width=2,
    )
    for ring_radius in (184, 151, 118):
        draw.ellipse(
            (center_x - ring_radius, center_y - ring_radius,
             center_x + ring_radius, center_y + ring_radius),
            outline=(255, 255, 255, 34),
            width=2,
        )
    draw.ellipse(
        (center_x - 58, center_y - 58, center_x + 58, center_y + 58),
        fill=(239, 157, 188, 255),
    )
    draw.ellipse(
        (center_x - 14, center_y - 14, center_x + 14, center_y + 14),
        fill=(37, 27, 43, 255),
    )

    font_path = os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'Fonts', 'arial.ttf')
    try:
        brand_font = ImageFont.truetype(font_path, 34)
        mark_font = ImageFont.truetype(font_path, 20)
    except OSError:
        brand_font = ImageFont.load_default()
        mark_font = ImageFont.load_default()
    draw.text((55, 45), 'KhanhMelody', font=brand_font, fill=(248, 248, 252, 255))
    draw.text((center_x - 16, center_y - 13), 'KM', font=mark_font, fill=(38, 26, 42, 255))

    equalizer = (24, 44, 66, 38, 72, 51, 32, 62, 42, 76, 48, 30, 58, 37, 69, 45)
    bar_width, gap, baseline = 9, 9, 625
    start_x = (width - len(equalizer) * (bar_width + gap)) // 2
    for index, bar_height in enumerate(equalizer):
        x = start_x + index * (bar_width + gap)
        draw.rounded_rectangle(
            (x, baseline - bar_height, x + bar_width, baseline),
            radius=4,
            fill=(211, 169, 237, 210),
        )
    image.save(output_path, format='PNG')


def validate_video_key(value):
    if value in (None, ''):
        return None
    if (
        not isinstance(value, str)
        or not value.startswith('video/')
        or '..' in value
        or value.startswith('/')
    ):
        raise ValueError('Video must reference an uploaded video object')
    return value


@songs_bp.route('/public/songs', methods=['GET'])
def get_public_songs():
    return jsonify([song.to_dict() for song in Song.query.order_by(Song.created_at.desc()).all()]), 200


@songs_bp.route('/public/catalog', methods=['GET'])
def get_public_catalog():
    catalog = []
    try:
        for song in Song.query.order_by(Song.created_at.desc()).all():
            item = song.to_dict()
            item.pop('audio_url', None)
            item['stream_url'] = playlist_url(song.audio_url)
            catalog.append(item)
    except (RuntimeError, ValueError):
        current_app.logger.exception('Could not build the public song catalog')
        return jsonify({'error': 'Song catalog is unavailable'}), 503
    return jsonify(catalog), 200


@songs_bp.route('/public/songs/<int:song_id>/stream', methods=['GET'])
def stream_public_song(song_id):
    song = db.session.get(Song, song_id)
    if not song:
        return jsonify({'error': 'Song not found'}), 404
    try:
        url = song_stream_url(song)
    except (RuntimeError, ValueError):
        current_app.logger.exception('Could not generate private song URL')
        return jsonify({'error': 'Song storage is unavailable'}), 503
    song.play_count = (song.play_count or 0) + 1
    db.session.commit()
    return jsonify({'stream_url': url}), 200


@songs_bp.route('/public/songs/<int:song_id>/download', methods=['POST'])
def submit_guest_download(song_id):
    song = db.session.get(Song, song_id)
    if not song:
        return jsonify({'error': 'Song not found'}), 404

    data = request.get_json(silent=True) or {}
    if Decimal(str(song.price or 0)) > 0:
        customer_name = data.get('customer_name')
        transfer_reference = data.get('transfer_reference')
        phone = normalize_guest_phone(data.get('phone'))
        try:
            amount = Decimal(str(data.get('amount')))
            if amount != GUEST_DOWNLOAD_PRICE:
                raise InvalidOperation
        except (InvalidOperation, TypeError, ValueError):
            return jsonify({'error': 'The transfer amount must be 50000 VND'}), 400
        if not isinstance(customer_name, str) or not customer_name.strip() or len(customer_name.strip()) > 100:
            return jsonify({'error': 'Customer name is required'}), 400
        if not isinstance(transfer_reference, str) or not transfer_reference.strip() or len(transfer_reference.strip()) > 120:
            return jsonify({'error': 'Transfer reference is required'}), 400
        if phone is None:
            return jsonify({'error': 'A valid phone number is required'}), 400

        customer = db.session.get(GuestCustomer, phone)
        if customer and customer.is_blocked:
            return jsonify({'error': 'This phone number is blocked from guest downloads'}), 403
        if customer is None:
            customer = GuestCustomer(phone=phone)
            db.session.add(customer)

    try:
        url = song_stream_url(song, as_attachment=True)
    except (RuntimeError, ValueError):
        current_app.logger.exception('Could not generate private song URL')
        return jsonify({'error': 'Song storage is unavailable'}), 503
    song.download_count = (song.download_count or 0) + 1
    if Decimal(str(song.price or 0)) > 0:
        db.session.add(GuestDownloadClaim(
            customer=customer,
            customer_name=customer_name.strip(),
            transfer_reference=transfer_reference.strip(),
            song_id=song.id,
            song_title=song.title,
            amount=GUEST_DOWNLOAD_PRICE,
        ))
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception('Could not save guest download request')
        return jsonify({'error': 'Could not save the download request'}), 503
    return jsonify({
        'stream_url': url,
        'payment_verified': False,
        'message': 'Transfer information was submitted but not verified.',
    }), 200


@songs_bp.route('/admin/guest-downloads', methods=['GET'])
@jwt_required()
@admin_required
def get_guest_downloads():
    claims = GuestDownloadClaim.query.order_by(GuestDownloadClaim.created_at.desc()).limit(500).all()
    counts = dict(
        db.session.query(
            GuestDownloadClaim.customer_phone,
            func.count(GuestDownloadClaim.id),
        )
        .group_by(GuestDownloadClaim.customer_phone)
        .all()
    )
    customers = GuestCustomer.query.order_by(GuestCustomer.created_at.desc()).limit(500).all()
    return jsonify({
        'claims': [claim.to_dict() for claim in claims],
        'customers': [
            {**customer.to_dict(), 'claims_count': counts.get(customer.phone, 0)}
            for customer in customers
        ],
    }), 200


@songs_bp.route('/admin/guest-customers/<string:phone>/block', methods=['POST'])
@jwt_required()
@admin_required
def block_guest_customer(phone):
    customer = db.session.get(GuestCustomer, phone)
    if customer is None:
        return jsonify({'error': 'Guest customer not found'}), 404
    data = request.get_json(silent=True) or {}
    reason = data.get('reason', '')
    if not isinstance(reason, str) or len(reason.strip()) > 255:
        return jsonify({'error': 'Block reason must be 255 characters or fewer'}), 400
    customer.is_blocked = True
    customer.blocked_at = datetime.utcnow()
    customer.block_reason = reason.strip() or None
    db.session.commit()
    return jsonify({'customer': customer.to_dict()}), 200


@songs_bp.route('/songs', methods=['GET'])
@jwt_required()
@login_required
def get_songs():
    return jsonify([song.to_dict() for song in Song.query.order_by(Song.created_at.desc()).all()]), 200


@songs_bp.route('/songs/<int:song_id>', methods=['GET'])
@jwt_required()
@login_required
def get_song(song_id):
    song = db.session.get(Song, song_id)
    if not song:
        return jsonify({'error': 'Song not found'}), 404
    return jsonify(song.to_dict()), 200


@songs_bp.route('/admin/songs', methods=['GET'])
@jwt_required()
@admin_required
def get_admin_songs():
    return jsonify([song.to_dict() for song in Song.query.order_by(Song.created_at.desc()).all()]), 200


@songs_bp.route('/admin/songs', methods=['POST'])
@jwt_required()
@admin_required
def create_song():
    data = request.get_json(silent=True) or {}
    title, artist, audio_key = data.get('title'), data.get('artist'), data.get('audio_url')
    if not all(isinstance(value, str) and value.strip() for value in (title, artist, audio_key)):
        return jsonify({'error': 'Title, artist, and an uploaded audio object key are required'}), 400
    if not audio_key.startswith('audio/') or '..' in audio_key or audio_key.startswith('/'):
        return jsonify({'error': 'Audio must reference an uploaded audio object'}), 400
    try:
        video_key = validate_video_key(data.get('video_url'))
    except ValueError as error:
        return jsonify({'error': str(error)}), 400
    try:
        price = Decimal(str(data.get('price', 0)))
        if not price.is_finite() or price < 0 or price > Decimal('99999999.99') or price != price.quantize(Decimal('0.01')):
            raise InvalidOperation
        duration = data.get('duration')
        duration = int(duration) if duration is not None else None
        if duration is not None and duration < 0:
            raise ValueError
    except (InvalidOperation, TypeError, ValueError):
        return jsonify({'error': 'Price and duration must be valid non-negative numbers'}), 400

    song = Song(
        title=title.strip(),
        artist=artist.strip(),
        album=data.get('album'),
        genre=data.get('genre'),
        price=price,
        audio_url=audio_key,
        video_url=video_key,
        duration=duration,
    )
    db.session.add(song)
    db.session.commit()
    catalog_error = publish_catalog_response()
    if catalog_error:
        return catalog_error
    return jsonify({'message': 'Song created successfully', 'song': song.to_dict()}), 201


@songs_bp.route('/admin/songs/<int:song_id>', methods=['PUT'])
@jwt_required()
@admin_required
def update_song(song_id):
    song = db.session.get(Song, song_id)
    if not song:
        return jsonify({'error': 'Song not found'}), 404
    data = request.get_json(silent=True) or {}
    if 'video_url' in data:
        try:
            song.video_url = validate_video_key(data['video_url'])
        except ValueError as error:
            return jsonify({'error': str(error)}), 400
    for field in ('title', 'artist', 'album', 'genre'):
        if field in data:
            if field in ('title', 'artist') and (not isinstance(data[field], str) or not data[field].strip()):
                return jsonify({'error': f'{field} cannot be empty'}), 400
            setattr(song, field, data[field].strip() if isinstance(data[field], str) else data[field])
    if 'price' in data:
        try:
            price = Decimal(str(data['price']))
            if not price.is_finite() or price < 0 or price > Decimal('99999999.99') or price != price.quantize(Decimal('0.01')):
                raise InvalidOperation
            song.price = price
        except (InvalidOperation, TypeError, ValueError):
            return jsonify({'error': 'Price must be a non-negative number'}), 400
    if 'duration' in data:
        try:
            duration = int(data['duration'])
            if duration < 0:
                raise ValueError
            song.duration = duration
        except (TypeError, ValueError):
            return jsonify({'error': 'Duration must be a non-negative integer'}), 400
    db.session.commit()
    catalog_error = publish_catalog_response()
    if catalog_error:
        return catalog_error
    return jsonify({'message': 'Song updated successfully', 'song': song.to_dict()}), 200


@songs_bp.route('/admin/songs/<int:song_id>/export', methods=['POST'])
@jwt_required()
@admin_required
def export_song_mp4(song_id):
    song = db.session.get(Song, song_id)
    if song is None:
        return jsonify({'error': 'Song not found'}), 404

    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg:
        return jsonify({'error': 'MP4 export is unavailable: FFmpeg is not installed on the server'}), 503
    ffprobe = shutil.which('ffprobe')
    if not ffprobe:
        ffprobe_name = 'ffprobe.exe' if os.name == 'nt' else 'ffprobe'
        ffprobe = os.path.join(os.path.dirname(ffmpeg), ffprobe_name)
    if not os.path.isfile(ffprobe):
        return jsonify({'error': 'MP4 export is unavailable: FFprobe is not installed on the server'}), 503

    data = request.get_json(silent=True) or {}
    bpm_value = data.get('bpm')
    try:
        bpm = float(bpm_value) if bpm_value not in (None, '') else None
        if bpm is not None and (not math.isfinite(bpm) or not 40 <= bpm <= 240):
            raise ValueError
    except (TypeError, ValueError):
        return jsonify({'error': 'BPM must be between 40 and 240, or omitted for automatic analysis'}), 400

    try:
        video_key = validate_video_key(data['video_url']) if 'video_url' in data else validate_video_key(song.video_url)
    except ValueError as error:
        return jsonify({'error': str(error)}), 400

    from app.routes.upload import create_read_url

    temp_dir = tempfile.mkdtemp(prefix='khanhmelody-export-')
    audio_path = os.path.join(temp_dir, 'audio')
    video_path = os.path.join(temp_dir, 'background')
    default_background_path = os.path.join(temp_dir, 'default-background.png')
    output_path = os.path.join(temp_dir, 'khanhmelody.mp4')
    try:
        with urllib.request.urlopen(
            song_stream_url(song, as_attachment=True),
            timeout=60,
        ) as response:
            with open(audio_path, 'wb') as output:
                shutil.copyfileobj(response, output)

        probe = subprocess.run(
            [
                ffprobe, '-v', 'error', '-show_entries', 'format=duration',
                '-of', 'default=noprint_wrappers=1:nokey=1', audio_path,
            ],
            capture_output=True,
            check=False,
            text=True,
            timeout=60,
        )
        try:
            duration = float(probe.stdout.strip()) if probe.returncode == 0 else 0
        except ValueError:
            duration = 0
        if not math.isfinite(duration) or duration <= 0:
            current_app.logger.error('Could not read uploaded audio duration: %s', probe.stderr[-2000:])
            shutil.rmtree(temp_dir, ignore_errors=True)
            return jsonify({'error': 'Could not determine the audio duration for MP4 export'}), 422

        beat_phase = 0
        if bpm is None:
            bpm, beat_phase = analyze_audio_rhythm(audio_path, ffmpeg)
        zoom = (
            f"1+0.025*(1+cos(2*PI*(on*{bpm:.3f}/(60*30)"
            f"-{beat_phase:.3f}*{bpm:.3f}/60)))/2"
        )
        if video_key:
            with urllib.request.urlopen(create_read_url(video_key), timeout=60) as response:
                with open(video_path, 'wb') as output:
                    shutil.copyfileobj(response, output)
            background_input = [ffmpeg, '-nostdin', '-y', '-stream_loop', '-1', '-i', video_path]
            background_filter = 'scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,setsar=1,fps=30'
        else:
            create_default_background(default_background_path)
            background_input = [
                ffmpeg, '-nostdin', '-y', '-loop', '1', '-framerate', '30',
                '-i', default_background_path,
            ]
            background_filter = 'scale=1280:720,setsar=1,fps=30'

        filter_complex = (
            f"[0:v]{background_filter},zoompan=z='{zoom}':x='iw/2-(iw/zoom/2)':"
            "y='ih/2-(ih/zoom/2)':d=1:s=1280x720:fps=30[base];"
            "[1:a]showwaves=s=1280x160:mode=cline:rate=30:colors=0xf5a1bc@0.9:"
            "scale=sqrt,format=rgba[wave];"
            "[base][wave]overlay=0:H-h-40:shortest=1,format=yuv420p[v]"
        )
        command = [
            *background_input, '-i', audio_path,
            '-filter_complex', filter_complex, '-map', '[v]', '-map', '1:a:0',
            '-t', f'{duration:.3f}', '-r', '30', '-c:v', 'libx264',
            '-preset', 'medium', '-pix_fmt', 'yuv420p', '-c:a', 'aac',
            '-b:a', '192k', '-movflags', '+faststart', output_path,
        ]

        completed = subprocess.run(
            command,
            capture_output=True,
            check=False,
            text=True,
            timeout=max(1800, int(duration * 3)),
        )
        if completed.returncode or not os.path.isfile(output_path):
            current_app.logger.error('MP4 render failed: %s', completed.stderr[-4000:])
            shutil.rmtree(temp_dir, ignore_errors=True)
            return jsonify({'error': 'FFmpeg could not render the MP4'}), 500

        safe_title = re.sub(r'[^\w.-]+', '-', song.title).strip('-') or 'khanhmelody'
        response = send_file(
            output_path,
            mimetype='video/mp4',
            as_attachment=True,
            download_name=f'{safe_title}.mp4',
        )
        response.headers['X-Audio-BPM'] = str(bpm)
        response.headers['X-Audio-Duration'] = f'{duration:.3f}'
        response.call_on_close(lambda: shutil.rmtree(temp_dir, ignore_errors=True))
        return response
    except (OSError, RuntimeError, subprocess.SubprocessError, ValueError):
        shutil.rmtree(temp_dir, ignore_errors=True)
        current_app.logger.exception('MP4 export failed')
        return jsonify({'error': 'Could not export the MP4'}), 500


@songs_bp.route('/admin/songs/<int:song_id>', methods=['DELETE'])
@jwt_required()
@admin_required
def delete_song(song_id):
    song = db.session.get(Song, song_id)
    if not song:
        return jsonify({'error': 'Song not found'}), 404
    from app.routes.upload import delete_object
    if song.audio_url:
        try:
            delete_object(song.audio_url)
        except (RuntimeError, ValueError):
            current_app.logger.exception('Failed to delete song object from R2')
            return jsonify({'error': 'Could not remove song from storage'}), 503
    if song.video_url:
        try:
            delete_object(song.video_url)
        except (RuntimeError, ValueError):
            current_app.logger.exception('Failed to delete video object from R2')
            return jsonify({'error': 'Could not remove video from storage'}), 503
    db.session.delete(song)
    db.session.commit()
    catalog_error = publish_catalog_response()
    if catalog_error:
        return catalog_error
    return jsonify({'message': 'Song deleted successfully'}), 200


@songs_bp.route('/songs/<int:song_id>/stream', methods=['GET'])
@jwt_required()
@login_required
def stream_song(song_id):
    song = db.session.get(Song, song_id)
    if not song:
        return jsonify({'error': 'Song not found'}), 404
    user = current_user()
    if not can_access_song(user, song):
        return jsonify({'error': 'Purchase is required to listen to this song'}), 403
    try:
        url = song_stream_url(song)
    except (RuntimeError, ValueError):
        current_app.logger.exception('Could not generate private song URL')
        return jsonify({'error': 'Song storage is unavailable'}), 503
    song.play_count = (song.play_count or 0) + 1
    db.session.commit()
    return jsonify({'stream_url': url}), 200


@songs_bp.route('/songs/<int:song_id>/play', methods=['POST'])
@jwt_required()
@login_required
def increment_play_count(song_id):
    return stream_song(song_id)


@songs_bp.route('/songs/<int:song_id>/download', methods=['POST'])
@jwt_required()
@login_required
def download_song(song_id):
    song = db.session.get(Song, song_id)
    if not song:
        return jsonify({'error': 'Song not found'}), 404
    user = current_user()

    if can_access_song(user, song):
        try:
            url = song_stream_url(song, as_attachment=True)
        except (RuntimeError, ValueError):
            current_app.logger.exception('Could not generate private song URL')
            return jsonify({'error': 'Song storage is unavailable'}), 503
        song.download_count = (song.download_count or 0) + 1
        db.session.commit()
        return jsonify({'stream_url': url, 'already_purchased': True}), 200

    wallet = Wallet.query.filter_by(user_id=user.id).with_for_update().first()
    if has_paid(user.id, song.id):
        try:
            url = song_stream_url(song, as_attachment=True)
        except (RuntimeError, ValueError):
            current_app.logger.exception('Could not generate private song URL')
            return jsonify({'error': 'Song storage is unavailable'}), 503
        song.download_count = (song.download_count or 0) + 1
        db.session.commit()
        return jsonify({'stream_url': url, 'already_purchased': True}), 200
    price = Decimal(str(song.price or 0))
    if not wallet or not wallet.is_active:
        return jsonify({'error': 'An active wallet is required to purchase this song'}), 400
    if Decimal(str(wallet.balance or 0)) < price:
        return jsonify({'error': 'Insufficient wallet balance'}), 409

    try:
        url = song_stream_url(song, as_attachment=True)
    except (RuntimeError, ValueError):
        current_app.logger.exception('Could not generate private song URL')
        return jsonify({'error': 'Song storage is unavailable'}), 503

    wallet.balance = Decimal(str(wallet.balance)) - price
    song.download_count = (song.download_count or 0) + 1
    db.session.add(Transaction(
        user_id=user.id,
        song_id=song.id,
        amount=price,
        transaction_type='purchase',
        status='completed',
    ))
    db.session.commit()
    return jsonify({'stream_url': url, 'already_purchased': False}), 200


@songs_bp.route('/my-downloads', methods=['GET'])
@jwt_required()
@login_required
def get_my_downloads():
    user = current_user()
    purchases = db.session.execute(
        select(Transaction.song_id)
        .where(
            Transaction.user_id == user.id,
            Transaction.transaction_type == 'purchase',
            Transaction.status == 'completed',
            Transaction.song_id.is_not(None),
        )
        .distinct()
    ).scalars().all()
    songs = Song.query.filter(Song.id.in_(purchases)).all() if purchases else []
    return jsonify([song.to_dict() for song in songs]), 200
