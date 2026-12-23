import tempfile
import subprocess
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from flask_jwt_extended import create_access_token
import imageio_ffmpeg
from PIL import Image

from app import create_app, db
from app.models.song import Song
from app.models.tiktok import TikTokAccount, TikTokPost
from app.models.user import User
from app.routes.tiktok import _convert_song, _encrypt_token, _publish_song, _transcode_video, cleanup_expired_videos


class TikTokPostingTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app('testing')
        self.app.config.update({
            'TIKTOK_CLIENT_KEY': 'test-client',
            'TIKTOK_CLIENT_SECRET': 'test-secret',
            'TIKTOK_REDIRECT_URI': 'https://api.example.test/api/admin/tiktok/oauth/callback',
            'TIKTOK_TOKEN_ENCRYPTION_KEY': 'test-only-encryption-secret',
            'R2_BUCKET_NAME': 'private-audio',
            'R2_ACCOUNT_ID': 'test-account',
            'R2_ACCESS_KEY_ID': 'test-access',
            'R2_SECRET_ACCESS_KEY': 'test-secret',
        })
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        self.client = self.app.test_client()
        admin = User(username='admin', email='admin@example.test', role='admin', is_active=True)
        admin.set_password('long-enough-password')
        db.session.add(admin)
        db.session.flush()
        self.admin_token = create_access_token(identity=str(admin.id))
        self.song = Song(title='Test song', artist='Test artist', audio_url='audio/test.mp3', duration=180)
        db.session.add(self.song)
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()

    def headers(self):
        return {'Authorization': f'Bearer {self.admin_token}'}

    def test_oauth_start_requires_admin_and_returns_authorization_url(self):
        response = self.client.get('/api/admin/tiktok/connect', headers=self.headers())

        self.assertEqual(response.status_code, 200)
        self.assertIn('video.publish', response.json['authorization_url'])
        self.assertIn('https%3A%2F%2Fapi.example.test', response.json['authorization_url'])

    def test_remote_admin_cannot_trigger_tiktok_post(self):
        response = self.client.post(
            f'/api/admin/tiktok/songs/{self.song.id}/publish',
            base_url='https://api.example.test',
            headers=self.headers(),
            environ_overrides={'REMOTE_ADDR': '203.0.113.10'},
        )

        self.assertEqual(response.status_code, 403)

    def test_publish_hash_dedup_skips_processing_second_time(self):
        db.session.add(TikTokAccount(
            id=1,
            open_id='test-open-id',
            access_token=_encrypt_token('access-token'),
            refresh_token=_encrypt_token('refresh-token'),
            access_token_expires_at=datetime.utcnow(),
            refresh_token_expires_at=datetime.utcnow(),
        ))
        db.session.commit()
        video_dir = tempfile.TemporaryDirectory(prefix='tiktok-test-')
        self.addCleanup(video_dir.cleanup)
        self.app.config['TIKTOK_VIDEO_DIR'] = video_dir.name
        creator = {
            'creator_username': 'test_creator',
            'privacy_level_options': ['SELF_ONLY'],
            'max_video_post_duration_sec': 300,
        }

        def create_video(_audio, _image, video, _song):
            Path(video).write_bytes(b'test-mp4')

        with patch('app.routes.tiktok._creator_info', return_value=creator), \
                patch('app.routes.tiktok._download_audio', return_value='a' * 64), \
                patch('app.routes.tiktok._account_image', return_value=Path('unused.png')), \
                patch('app.routes.tiktok._make_vertical_background'), \
                patch('app.routes.tiktok._transcode_video', side_effect=create_video), \
                patch('app.routes.tiktok._upload_video', return_value=('publish-id', 'caption')):
            first = _convert_song(self.song)
            duplicate = _convert_song(self.song)
            self.assertFalse(first['duplicate'])
            self.assertTrue(duplicate['duplicate'])
            self.assertEqual(duplicate['post'].status, 'converted')
            published = _publish_song(self.song)

        self.assertEqual(published['post'].status, 'uploaded')
        self.assertEqual(TikTokPost.query.count(), 1)

    def test_convert_endpoint_requires_admin_and_returns_ready_video(self):
        post = TikTokPost(song_id=self.song.id, audio_sha256='c' * 64, status='converted', caption='Test song')
        with patch('app.routes.tiktok._convert_song', return_value={'duplicate': False, 'post': post}):
            response = self.client.post(
                f'/api/admin/tiktok/songs/{self.song.id}/convert',
                headers=self.headers(),
            )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json['post']['status'], 'converted')

    def test_expired_mp4_cleanup_uses_posted_at_retention_window(self):
        video_dir = tempfile.TemporaryDirectory(prefix='tiktok-cleanup-test-')
        self.addCleanup(video_dir.cleanup)
        video_path = Path(video_dir.name) / 'posted.mp4'
        video_path.write_bytes(b'video')
        post = TikTokPost(
            song_id=self.song.id,
            audio_sha256='b' * 64,
            status='posted',
            caption='test',
            video_path=str(video_path),
            posted_at=datetime.utcnow() - timedelta(hours=25),
            cleanup_after=datetime.utcnow() - timedelta(hours=1),
        )
        db.session.add(post)
        db.session.commit()

        removed = cleanup_expired_videos()

        self.assertEqual(removed, 1)
        self.assertFalse(video_path.exists())
        self.assertIsNone(post.video_path)

    def test_transcode_creates_vertical_h264_aac_mp4(self):
        with tempfile.TemporaryDirectory(prefix='tiktok-transcode-test-') as temp_dir:
            root = Path(temp_dir)
            audio_path = root / 'tone.wav'
            image_path = root / 'brand.png'
            video_path = root / 'vertical.mp4'
            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
            subprocess.run([
                ffmpeg, '-hide_banner', '-loglevel', 'error',
                '-f', 'lavfi', '-i', 'sine=frequency=440:duration=1',
                '-c:a', 'pcm_s16le', str(audio_path),
            ], check=True)
            Image.new('RGB', (120, 120), 'purple').save(image_path)

            _transcode_video(
                audio_path,
                image_path,
                video_path,
                type('TestSong', (), {'title': 'Test song', 'artist': 'Test artist'})(),
            )
            probe = subprocess.run(
                [ffmpeg, '-hide_banner', '-i', str(video_path), '-f', 'null', '-'],
                capture_output=True,
                text=True,
            )

        self.assertIn('Video: h264', probe.stderr)
        self.assertIn('1080x1920', probe.stderr)
        self.assertIn('Audio: aac', probe.stderr)
        self.assertIn('stereo', probe.stderr)


if __name__ == '__main__':
    unittest.main()
