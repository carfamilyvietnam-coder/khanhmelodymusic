# TikTok posting setup

Admin follows an explicit two-step workflow for each song:

1. Select **Chuyển sang MP4**. The backend downloads the saved source audio, computes its SHA-256 digest, and creates a 1080×1920 H.264/AAC MP4 using the KhanhMelody brand image. Existing hashes are checked first to avoid repeating work or posting the same source twice.
2. Select exactly one action: **Đăng lên TikTok** or **Tải về thiết bị**, then click **Thực thi**. The TikTok choice requires an explicit confirmation and uses TikTok Content Posting API Direct Post with `SELF_ONLY`; use TikTok to review the private post and change its visibility to Public when ready. The download choice saves the converted MP4 to the Admin user's device and does not send anything to TikTok.

## TikTok developer setup

Create a TikTok for Developers app, add the Content Posting API product, enable Direct Post, request `video.publish` and `user.info.basic`, and configure the exact callback URL below. TikTok requires an authorized user account. Posts from an app that has not passed TikTok's Content Posting API audit are restricted to private viewing; this workflow deliberately uses the private privacy level regardless.

Set these backend environment variables (never frontend `VITE_*` variables):

```text
TIKTOK_CLIENT_KEY=<TikTok app client key>
TIKTOK_CLIENT_SECRET=<TikTok app secret>
TIKTOK_REDIRECT_URI=https://api.khanhmelodymussic.com/api/admin/tiktok/oauth/callback
TIKTOK_TOKEN_ENCRYPTION_KEY=<a long random server-only secret>
TIKTOK_ADMIN_RETURN_URL=http://127.0.0.1:8882/admin-ui/
```

`TIKTOK_TOKEN_ENCRYPTION_KEY` encrypts the saved access and refresh tokens in the database; it must remain stable across restarts and backups. Access tokens are refreshed by the backend and refresh-token rotation is saved. The OAuth return URL should point to the server's local Admin address so the account connection flow ends back in Admin.

After restarting the backend, open Admin on the server, choose **Kết nối TikTok**, and authorize the target account. For each song, choose **Đăng riêng tư** and confirm the account and action. The MP4 is stored under `backend/instance/tiktok-videos` by default (or `TIKTOK_VIDEO_DIR`) and retained for 24 hours after TikTok reports `PUBLISH_COMPLETE`.

## Periodic cleanup

The cleanup command also checks pending TikTok publish statuses and removes successful-post MP4s after their 24-hour retention period:

```powershell
Set-Location D:\khanhmelody\backend
.\venv\Scripts\flask.exe --app run:app cleanup-tiktok-videos
```

Register an hourly Windows Task Scheduler task with:

| Setting | Value |
|---|---|
| Program | `D:\khanhmelody\backend\venv\Scripts\flask.exe` |
| Arguments | `--app run:app cleanup-tiktok-videos` |
| Start in | `D:\khanhmelody\backend` |
| Trigger | Daily, repeat every 1 hour |

Run it under the same Windows account that can access the backend virtual environment and `.env`; configure it to run only while that account is logged on. `install_tiktok_cleanup_task.ps1` can register the same task on systems that permit PowerShell scripts. Do not remove the persistent TikTok video directory while posts are still being processed. Failed or incomplete posts remain in the database for retry/status review; failed MP4s are removed when the failure is detected.

## API requirements

TikTok's Direct Post flow requires the app to query creator info, present the target creator and obtain explicit confirmation, initialize a post, upload the video in chunks, and check its processing status. See [TikTok Content Posting API](https://developers.tiktok.com/doc/content-posting-api-get-started) and [OAuth token management](https://developers.tiktok.com/doc/oauth-user-access-token-management).
