import json
import os
import unittest
from decimal import Decimal
from io import BytesIO
from unittest.mock import MagicMock, patch

from flask_jwt_extended import create_access_token, decode_token

from app import create_app, db
from app.models.song import Song
from app.models.transaction import Transaction
from app.models.user import User
from app.models.wallet import Wallet
from app.routes.upload import delete_object, normalize_audio_key
from app.streams import playlist_url, publish_stream_catalog, stream_prefix
from init_db import init_database


class AccessControlTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app('testing')
        self.app.config['R2_STREAM_BUCKET_NAME'] = 'public-streams'
        self.app.config['R2_STREAM_PUBLIC_URL'] = 'https://stream.example.test'
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        self.client = self.app.test_client()
        self.member = self.make_user('member', 'member@example.test', 'member')
        self.admin = self.make_user('admin', 'admin@example.test', 'admin')
        self.member_token = self.token_for(self.member)
        self.admin_token = self.token_for(self.admin)

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()

    def make_user(self, username, email, role):
        user = User(username=username, email=email, role=role, is_active=True)
        user.set_password('long-enough-password')
        db.session.add(user)
        db.session.flush()
        db.session.add(Wallet(user_id=user.id, balance=Decimal('100.00')))
        db.session.commit()
        return user

    def token_for(self, user):
        return create_access_token(identity=str(user.id))

    def headers(self, token):
        return {'Authorization': f'Bearer {token}'}

    def test_public_registration_cannot_create_admin_and_hides_password_hash(self):
        response = self.client.post('/api/register', json={
            'username': 'newmember',
            'email': 'newmember@example.test',
            'password': 'long-enough-password',
            'role': 'admin',
        })

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json['user']['role'], 'member')
        self.assertNotIn('password_hash', response.json['user'])
        self.assertIsNotNone(Wallet.query.filter_by(user_id=response.json['user']['id']).first())

    def test_member_cannot_read_admin_resources_or_other_wallet(self):
        self.assertEqual(self.client.get(
            '/api/admin/users', headers=self.headers(self.member_token)).status_code, 403)
        self.assertEqual(self.client.get(
            f'/api/admin/wallets/user/{self.admin.id}',
            headers=self.headers(self.member_token)).status_code, 403)

    def test_admin_can_read_admin_resources(self):
        response = self.client.get('/api/admin/users', headers=self.headers(self.admin_token))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json), 2)

    def test_remote_admin_api_access_is_rejected(self):
        response = self.client.get(
            '/api/admin/users',
            base_url='https://api.example.test',
            headers=self.headers(self.admin_token),
            environ_overrides={'REMOTE_ADDR': '203.0.113.10'},
        )

        self.assertEqual(response.status_code, 403)

    def test_remote_requests_with_admin_token_are_rejected_on_member_routes(self):
        response = self.client.get(
            f'/api/admin/users/{self.member.id}',
            base_url='https://api.example.test',
            headers=self.headers(self.admin_token),
            environ_overrides={'REMOTE_ADDR': '203.0.113.10'},
        )

        self.assertEqual(response.status_code, 403)

    def test_remote_admin_profile_and_password_routes_are_rejected(self):
        headers = self.headers(self.admin_token)
        remote = {
            'base_url': 'https://api.example.test',
            'environ_overrides': {'REMOTE_ADDR': '203.0.113.10'},
        }
        profile = self.client.get('/api/me', headers=headers, **remote)
        password_change = self.client.post(
            '/api/change-password',
            headers=headers,
            json={
                'current_password': 'long-enough-password',
                'new_password': 'another-long-admin-password',
            },
            **remote,
        )

        self.assertEqual(profile.status_code, 403)
        self.assertEqual(password_change.status_code, 403)

    def test_public_visit_is_counted_once_per_browser_per_day(self):
        visitor_id = 'e56a9bd0-31aa-4ca6-8377-a3e0a550e325'
        first = self.client.post('/api/public/visits', json={'visitor_id': visitor_id})
        duplicate = self.client.post('/api/public/visits', json={'visitor_id': visitor_id})

        self.assertEqual(first.status_code, 201)
        self.assertTrue(first.json['recorded'])
        self.assertEqual(duplicate.status_code, 200)
        self.assertFalse(duplicate.json['recorded'])

        summary = self.client.get(
            '/api/admin/visits',
            headers=self.headers(self.admin_token),
        )
        self.assertEqual(summary.status_code, 200)
        self.assertEqual(summary.json['today'], 1)
        self.assertEqual(summary.json['week_to_date'], 1)
        self.assertEqual(summary.json['month_to_date'], 1)
        self.assertEqual(summary.json['year_to_date'], 1)
        self.assertEqual(summary.json['all_time'], 1)

    def test_visit_summary_requires_admin(self):
        response = self.client.get(
            '/api/admin/visits',
            headers=self.headers(self.member_token),
        )

        self.assertEqual(response.status_code, 403)

    def test_public_visit_rejects_malformed_visitor_id(self):
        response = self.client.post('/api/public/visits', json={'visitor_id': 'not-a-uuid'})

        self.assertEqual(response.status_code, 400)

    def test_local_admin_page_is_served_on_server_loopback(self):
        response = self.client.get('/admin-ui/', base_url='http://127.0.0.1:8882')

        self.assertEqual(response.status_code, 200)
        self.assertIn(b'<div id="app">', response.data)

    def test_local_admin_page_is_hidden_from_public_clients(self):
        response = self.client.get(
            '/admin-ui/',
            base_url='http://127.0.0.1:8882',
            environ_overrides={'REMOTE_ADDR': '203.0.113.10'},
        )

        self.assertEqual(response.status_code, 404)

    def test_local_admin_shortcut_redirects_to_admin_ui(self):
        response = self.client.get('/admin', base_url='http://127.0.0.1:8882')

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers['Location'], '/admin-ui/#/admin')

    def test_local_admin_shortcut_is_hidden_from_remote_clients(self):
        response = self.client.get(
            '/admin',
            base_url='http://127.0.0.1:8882',
            environ_overrides={'REMOTE_ADDR': '203.0.113.10'},
        )

        self.assertEqual(response.status_code, 404)

    def test_local_admin_session_grants_full_admin_api_access(self):
        response = self.client.post(
            '/api/admin/local-session',
            base_url='http://127.0.0.1:8882',
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotIn('exp', decode_token(response.json['access_token']))
        admin_response = self.client.get(
            '/api/admin/users',
            headers=self.headers(response.json['access_token']),
        )
        self.assertEqual(admin_response.status_code, 200)

    def test_local_admin_session_rejects_non_loopback_clients(self):
        response = self.client.post(
            '/api/admin/local-session',
            base_url='http://127.0.0.1:8882',
            environ_overrides={'REMOTE_ADDR': '203.0.113.10'},
        )

        self.assertEqual(response.status_code, 403)

    def test_local_admin_session_rejects_cloudflare_requests(self):
        response = self.client.post(
            '/api/admin/local-session',
            base_url='http://127.0.0.1:8882',
            headers={'CF-Connecting-IP': '203.0.113.10'},
        )

        self.assertEqual(response.status_code, 403)

    def test_local_admin_session_allows_local_file_origin(self):
        response = self.client.options(
            '/api/admin/local-session',
            base_url='http://127.0.0.1:8882',
            headers={
                'Origin': 'null',
                'Access-Control-Request-Method': 'POST',
                'Access-Control-Request-Headers': 'content-type',
            },
        )

        self.assertEqual(response.headers.get('Access-Control-Allow-Origin'), 'null')

    def test_local_admin_password_login_issues_expiring_token(self):
        response = self.client.post(
            '/api/login',
            json={'username': 'admin', 'password': 'long-enough-password'},
            base_url='http://127.0.0.1:8882',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json['user']['role'], 'admin')
        self.assertIn('exp', decode_token(response.json['access_token']))
        admin_response = self.client.get(
            '/api/admin/users',
            headers=self.headers(response.json['access_token']),
        )
        self.assertEqual(admin_response.status_code, 200)

    def test_remote_admin_password_login_is_rejected(self):
        response = self.client.post(
            '/api/login',
            json={'username': 'admin', 'password': 'long-enough-password'},
            base_url='https://api.example.test',
            environ_overrides={'REMOTE_ADDR': '203.0.113.10'},
        )

        self.assertEqual(response.status_code, 403)

    def test_admin_can_change_password_and_revokes_old_token(self):
        response = self.client.post(
            '/api/change-password',
            headers=self.headers(self.admin_token),
            json={
                'current_password': 'long-enough-password',
                'new_password': 'another-long-admin-password',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(self.admin.check_password('another-long-admin-password'))
        protected_response = self.client.get(
            '/api/admin/users',
            headers=self.headers(self.admin_token),
        )
        self.assertEqual(protected_response.status_code, 401)

    def test_bootstrap_sets_existing_admin_password(self):
        with patch.dict(os.environ, {
            'INITIAL_ADMIN_USERNAME': 'admin',
            'INITIAL_ADMIN_EMAIL': 'admin@example.test',
            'INITIAL_ADMIN_PASSWORD': 'a-new-strong-admin-password',
        }), patch('init_db.create_app', return_value=self.app):
            init_database()

        db.session.expire_all()
        updated_admin = db.session.get(User, self.admin.id)
        self.assertTrue(updated_admin.check_password('a-new-strong-admin-password'))
        self.assertFalse(updated_admin.check_password('long-enough-password'))

    def test_member_token_is_invalidated_when_member_password_changes(self):
        response = self.client.post(
            '/api/login',
            json={'username': 'member', 'password': 'long-enough-password'},
        )
        token = response.json['access_token']

        password_change = self.client.post(
            '/api/change-password',
            headers=self.headers(token),
            json={
                'current_password': 'long-enough-password',
                'new_password': 'another-long-password',
            },
        )
        self.assertEqual(password_change.status_code, 200)

        protected_response = self.client.get(
            '/api/me',
            headers=self.headers(token),
        )
        self.assertEqual(protected_response.status_code, 401)

    def test_member_login_token_keeps_configured_expiration(self):
        response = self.client.post(
            '/api/login',
            json={'username': 'member', 'password': 'long-enough-password'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn('exp', decode_token(response.json['access_token']))

    def test_authenticated_user_can_change_password(self):
        response = self.client.post(
            '/api/change-password',
            headers=self.headers(self.member_token),
            json={
                'current_password': 'long-enough-password',
                'new_password': 'easy-to-remember',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(self.member.check_password('easy-to-remember'))
        self.assertFalse(self.member.check_password('long-enough-password'))

    def test_change_password_rejects_wrong_current_and_short_new_password(self):
        wrong_current = self.client.post(
            '/api/change-password',
            headers=self.headers(self.member_token),
            json={
                'current_password': 'incorrect-password',
                'new_password': 'easy-to-remember',
            },
        )
        short_new = self.client.post(
            '/api/change-password',
            headers=self.headers(self.member_token),
            json={
                'current_password': 'long-enough-password',
                'new_password': '123456',
            },
        )

        self.assertEqual(wrong_current.status_code, 400)
        self.assertEqual(short_new.status_code, 400)
        self.assertTrue(self.member.check_password('long-enough-password'))

    def test_admin_balance_edits_are_validated_and_ledgered_as_adjustments(self):
        response = self.client.put(
            f'/api/admin/users/{self.member.id}',
            json={'wallet_balance': 125.0},
            headers=self.headers(self.admin_token),
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Wallet.query.filter_by(user_id=self.member.id).first().balance, Decimal('125.00'))
        adjustment = Transaction.query.filter_by(
            user_id=self.member.id,
            transaction_type='adjustment',
        ).one()
        self.assertEqual(adjustment.amount, Decimal('25.00'))
        self.assertEqual(self.client.get(
            '/api/admin/revenue', headers=self.headers(self.admin_token)
        ).json['total_revenue'], 0)

    def test_only_admin_can_delete_songs_and_purchase_history_is_preserved(self):
        song = Song(title='Track', artist='Artist', price=Decimal('25.00'), audio_url='audio/track.mp3')
        db.session.add(song)
        db.session.flush()
        purchase = Transaction(
            user_id=self.member.id,
            song_id=song.id,
            amount=Decimal('25.00'),
            transaction_type='purchase',
            status='completed',
        )
        db.session.add(purchase)
        db.session.commit()

        denied = self.client.delete(
            f'/api/admin/songs/{song.id}',
            headers=self.headers(self.member_token),
        )
        self.assertEqual(denied.status_code, 403)
        self.assertIsNotNone(db.session.get(Song, song.id))

        with patch('app.routes.upload.delete_object'), \
                patch('app.routes.songs.publish_stream_catalog'):
            deleted = self.client.delete(
                f'/api/admin/songs/{song.id}',
                headers=self.headers(self.admin_token),
            )
        self.assertEqual(deleted.status_code, 200)
        preserved_purchase = db.session.get(Transaction, purchase.id)
        self.assertIsNotNone(preserved_purchase)
        self.assertIsNone(preserved_purchase.song_id)

    def test_r2_upload_requires_admin(self):
        upload = {'file': (BytesIO(b'audio'), 'track.mp3', 'audio/mpeg')}
        denied = self.client.post(
            '/api/upload/r2',
            data=upload,
            headers=self.headers(self.member_token),
            content_type='multipart/form-data',
        )
        self.assertEqual(denied.status_code, 403)

        uploaded_content = []

        def capture_upload(stream, bucket, key, ExtraArgs):
            uploaded_content.append((bucket, key, stream.read(), ExtraArgs))

        with patch('app.routes.upload.get_r2_client') as get_client, \
                patch('app.routes.upload.transcode_and_publish') as transcode:
            get_client.return_value = MagicMock()
            get_client.return_value.upload_fileobj.side_effect = capture_upload
            admin_upload = {'file': (BytesIO(b'audio'), 'track.mp3', 'audio/mpeg')}
            response = self.client.post(
                '/api/upload/r2',
                data=admin_upload,
                headers=self.headers(self.admin_token),
                content_type='multipart/form-data',
            )
        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.json['objectKey'].startswith('audio/'))
        self.assertEqual(transcode.call_count, 1)
        self.assertEqual(uploaded_content[0][0], 'khanhmelody')
        self.assertEqual(uploaded_content[0][2], b'audio')

    def test_public_stream_uses_hls_and_paid_download_keeps_private_original(self):
        song = Song(title='Track', artist='Artist', price=Decimal('50000.00'), audio_url='audio/track.mp3')
        db.session.add(song)
        db.session.commit()

        with patch('app.routes.songs.playlist_url', return_value='https://stream.example.test/index.m3u8'), \
                patch('app.routes.upload.create_read_url', return_value='https://private.example.test/signed-original'):
            stream = self.client.get(f'/api/public/songs/{song.id}/stream')
            download = self.client.post(
                f'/api/public/songs/{song.id}/download',
                json={
                    'customer_name': 'Customer',
                    'phone': '0912345678',
                    'transfer_reference': 'BANK123',
                    'amount': 50000,
                },
            )

        self.assertEqual(stream.status_code, 200)
        self.assertEqual(stream.json['stream_url'], 'https://stream.example.test/index.m3u8')
        self.assertEqual(download.status_code, 200)
        self.assertEqual(download.json['stream_url'], 'https://private.example.test/signed-original')

    def test_create_song_updates_public_stream_catalog(self):
        with patch('app.routes.songs.publish_stream_catalog', return_value='https://stream.example.test/catalog/songs.json') as publish:
            response = self.client.post(
                '/api/admin/songs',
                headers=self.headers(self.admin_token),
                json={
                    'title': 'Track',
                    'artist': 'Artist',
                    'price': 50000,
                    'audio_url': 'audio/track.mp3',
                },
            )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json['song']['title'], 'Track')
        publish.assert_called_once_with()

    def test_update_song_updates_public_stream_catalog(self):
        song = Song(
            title='Old title',
            artist='Artist',
            price=Decimal('50000.00'),
            audio_url='audio/track.mp3',
        )
        db.session.add(song)
        db.session.commit()

        with patch(
            'app.routes.songs.publish_stream_catalog',
            return_value='https://stream.example.test/catalog/songs.json',
        ) as publish:
            response = self.client.put(
                f'/api/admin/songs/{song.id}',
                headers=self.headers(self.admin_token),
                json={'title': 'Updated title', 'price': 0},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json['song']['title'], 'Updated title')
        self.assertEqual(response.json['song']['price'], 0)
        publish.assert_called_once_with()

    def test_delete_song_updates_public_stream_catalog(self):
        song = Song(
            title='Track',
            artist='Artist',
            price=Decimal('50000.00'),
            audio_url='audio/track.mp3',
        )
        db.session.add(song)
        db.session.commit()

        with patch('app.routes.upload.delete_object'), patch(
            'app.routes.songs.publish_stream_catalog',
            return_value='https://stream.example.test/catalog/songs.json',
        ) as publish:
            response = self.client.delete(
                f'/api/admin/songs/{song.id}',
                headers=self.headers(self.admin_token),
            )

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(db.session.get(Song, song.id))
        publish.assert_called_once_with()

    def test_delete_removes_public_stream_before_private_original(self):
        events = []
        client = MagicMock()
        client.delete_object.side_effect = lambda **kwargs: events.append('private-original')

        with patch('app.routes.upload.get_r2_client', return_value=client), \
                patch('app.routes.upload.delete_hls', side_effect=lambda *args, **kwargs: events.append('public-hls')):
            delete_object('audio/track.mp3')

        self.assertEqual(events, ['public-hls', 'private-original'])

    def test_stream_url_uses_hls_bucket_and_private_bucket_is_separate(self):
        self.assertEqual(
            playlist_url('audio/track.mp3'),
            'https://stream.example.test/streams/track/index.m3u8',
        )
        self.assertEqual(stream_prefix('audio/track.mp3'), 'streams/track')
        self.app.config['R2_STREAM_BUCKET_NAME'] = 'KHANHMELODY'
        with self.assertRaises(RuntimeError):
            playlist_url('audio/track.mp3')

    def test_stream_catalog_exposes_metadata_and_hls_but_not_original_object_key(self):
        song = Song(
            id=5,
            title='Track',
            artist='Artist',
            price=Decimal('50000.00'),
            audio_url='audio/track.mp3',
        )
        client = MagicMock()
        with patch('app.routes.upload.get_r2_client', return_value=client):
            catalog_url = publish_stream_catalog([song])

        self.assertEqual(catalog_url, 'https://stream.example.test/catalog/songs.json')
        payload = client.put_object.call_args.kwargs
        self.assertEqual(payload['Bucket'], 'public-streams')
        self.assertEqual(payload['Key'], 'catalog/songs.json')
        self.assertEqual(payload['CacheControl'], 'no-cache, no-store, must-revalidate')
        catalog = json.loads(payload['Body'])
        self.assertEqual(catalog[0]['stream_url'], 'https://stream.example.test/streams/track/index.m3u8')
        self.assertNotIn('audio_url', catalog[0])

    def test_purchase_uses_server_price_and_is_idempotent(self):
        song = Song(title='Track', artist='Artist', price=Decimal('25.00'), audio_url='audio/track.mp3')
        db.session.add(song)
        db.session.commit()

        with patch('app.routes.songs.song_stream_url', return_value='https://storage.example/signed'):
            denied = self.client.get(
                f'/api/songs/{song.id}/stream',
                headers=self.headers(self.member_token),
            )
            first = self.client.post(
                f'/api/songs/{song.id}/download',
                headers=self.headers(self.member_token),
                json={'price': 0},
            )
            second = self.client.post(
                f'/api/songs/{song.id}/download',
                headers=self.headers(self.member_token),
                json={'price': 0},
            )

        wallet = Wallet.query.filter_by(user_id=self.member.id).first()
        self.assertEqual(denied.status_code, 403)
        self.assertEqual(first.status_code, 200)
        self.assertFalse(first.json['already_purchased'])
        self.assertEqual(second.status_code, 200)
        self.assertTrue(second.json['already_purchased'])
        self.assertEqual(wallet.balance, Decimal('75.00'))
        self.assertEqual(Transaction.query.filter_by(
            user_id=self.member.id, song_id=song.id, status='completed').count(), 1)

    def test_public_catalog_and_stream_do_not_require_login(self):
        song = Song(title='Public Track', artist='Artist', price=Decimal('50000.00'), audio_url='audio/track.mp3')
        db.session.add(song)
        db.session.commit()

        with patch('app.routes.songs.song_stream_url', return_value='https://storage.example/signed'):
            catalog = self.client.get('/api/public/songs')
            stream = self.client.get(f'/api/public/songs/{song.id}/stream')

        self.assertEqual(catalog.status_code, 200)
        self.assertEqual(catalog.json[0]['title'], 'Public Track')
        self.assertEqual(stream.status_code, 200)
        self.assertEqual(stream.json['stream_url'], 'https://storage.example/signed')
        self.assertEqual(song.play_count, 1)

    def test_local_public_catalog_reads_current_database_and_exposes_only_hls_url(self):
        song = Song(
            title='Database Track',
            artist='Artist',
            price=Decimal('50000.00'),
            audio_url='audio/database-track.mp3',
        )
        db.session.add(song)
        db.session.commit()

        with patch(
            'app.routes.songs.playlist_url',
            return_value='https://stream.example.test/streams/database-track/index.m3u8',
        ):
            response = self.client.get('/api/public/catalog')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json[0]['title'], 'Database Track')
        self.assertEqual(
            response.json[0]['stream_url'],
            'https://stream.example.test/streams/database-track/index.m3u8',
        )
        self.assertNotIn('audio_url', response.json[0])

    def test_guest_download_accepts_transfer_claim_but_does_not_mark_payment_verified(self):
        song = Song(title='Public Track', artist='Artist', price=Decimal('50000.00'), audio_url='audio/track.mp3')
        db.session.add(song)
        db.session.commit()

        invalid_amount = self.client.post(
            f'/api/public/songs/{song.id}/download',
            json={
                'customer_name': 'Customer',
                'phone': '0912345678',
                'transfer_reference': 'BANK123',
                'amount': 100,
            },
        )
        self.assertEqual(invalid_amount.status_code, 400)

        with patch('app.routes.songs.song_stream_url', return_value='https://storage.example/download'):
            response = self.client.post(
                f'/api/public/songs/{song.id}/download',
                json={
                    'customer_name': 'Customer',
                    'phone': '0912345678',
                    'transfer_reference': 'BANK123',
                    'amount': 50000,
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json['stream_url'], 'https://storage.example/download')
        self.assertFalse(response.json['payment_verified'])
        self.assertEqual(song.download_count, 1)
        self.assertEqual(Transaction.query.filter_by(song_id=song.id).count(), 0)

    def test_admin_can_review_and_block_guest_by_phone(self):
        song = Song(title='Public Track', artist='Artist', price=Decimal('50000.00'), audio_url='audio/track.mp3')
        db.session.add(song)
        db.session.commit()
        phone = '0912345678'

        with patch('app.routes.songs.song_stream_url', return_value='https://storage.example/download'):
            submitted = self.client.post(
                f'/api/public/songs/{song.id}/download',
                json={
                    'customer_name': 'Customer',
                    'phone': phone,
                    'transfer_reference': 'BANK123',
                    'amount': 50000,
                },
            )
        self.assertEqual(submitted.status_code, 200)

        denied = self.client.get('/api/admin/guest-downloads', headers=self.headers(self.member_token))
        self.assertEqual(denied.status_code, 403)
        review = self.client.get('/api/admin/guest-downloads', headers=self.headers(self.admin_token))
        self.assertEqual(review.status_code, 200)
        self.assertEqual(review.json['claims'][0]['customer_phone'], '84912345678')
        self.assertEqual(review.json['customers'][0]['claims_count'], 1)

        locked = self.client.post(
            '/api/admin/guest-customers/84912345678/block',
            json={'reason': 'Admin review'},
            headers=self.headers(self.admin_token),
        )
        self.assertEqual(locked.status_code, 200)
        self.assertTrue(locked.json['customer']['is_blocked'])
        blocked_download = self.client.post(
            f'/api/public/songs/{song.id}/download',
            json={
                'customer_name': 'Customer',
                'phone': phone,
                'transfer_reference': 'BANK124',
                'amount': 50000,
            },
        )
        self.assertEqual(blocked_download.status_code, 403)

    def test_legacy_r2_url_is_reduced_to_a_valid_object_key(self):
        self.app.config['R2_PUBLIC_URL'] = 'https://khanhmelody.r2.dev'
        self.assertEqual(
            normalize_audio_key('https://khanhmelody.r2.dev/songs/old-track.mp3'),
            'songs/old-track.mp3',
        )
        with self.assertRaises(ValueError):
            normalize_audio_key('https://untrusted.example/audio/track.mp3')


if __name__ == '__main__':
    unittest.main()
