# KhanhMelody Backend API

Backend API cho dự án KhanhMelody - Ứng dụng nghe nhạc bản quyền. Xây dựng với Flask (Python), PostgreSQL database, và Cloudflare R2 storage.

## 📋 Mục Lục

- [Tổng Quan](#tổng-quan)
- [Tính Năng](#tính-năng)
- [Cấu Trúc Dự Án](#cấu-trúc-dự-án)
- [Yêu Cầu Hệ Thống](#yêu-cầu-hệ-thống)
- [Cài Đặt](#cài-đặt)
- [Cấu Hình](#cấu-hình)
- [Khởi Tạo Database](#khởi-tạo-database)
- [Chạy Ứng Dụng](#chạy-ứng-dụng)
- [API Documentation](#api-documentation)
- [Kiểm Thử API](#kiểm-thử-api)
- [Deployment](#deployment)

## 🎯 Tổng Quan

Backend API cung cấp các endpoint cho:
- Xác thực người dùng (Authentication)
- Quản lý bài hát (Songs CRUD)
- Quản lý người dùng (Users CRUD)
- Quản lý ví tiền (Wallet Management)
- Theo dõi doanh thu (Revenue Tracking)
- Upload file lên Cloudflare R2

Khách có thể xem danh sách và nghe bài hát qua `/api/public/songs` và các endpoint public tương ứng mà không cần JWT. Endpoint tải bài hát trả phí nhận tên người chuyển, mã giao dịch và số tiền do khách khai báo rồi cấp URL tải ngay; **endpoint này không xác minh tiền đã vào tài khoản và không ghi nhận doanh thu**. Không dùng xác nhận này làm bằng chứng thanh toán hoặc để tự động khóa khách gian lận.

Yêu cầu tải của khách được lưu cùng số điện thoại để Admin xem tại `/api/admin/guest-downloads`; Admin có thể khóa vĩnh viễn số điện thoại qua `/api/admin/guest-customers/<phone>/block`. Sau khi thêm các bảng `guest_customers` và `guest_download_claims`, chạy `python init_db.py` trong môi trường backend để tạo schema mới trước khi dùng các endpoint này. Khóa số điện thoại chặn các yêu cầu tải tiếp theo có khai báo cùng số; khách có thể dùng số khác và link tải đã cấp trước đó vẫn có hiệu lực đến khi hết hạn.

## ✨ Tính Năng

- **JWT Authentication**: Xác thực bảo mật với JWT tokens
- **Role-based Access Control**: Phân quyền Admin/User
- **RESTful API**: Thiết kế API RESTful chuẩn
- **PostgreSQL Database**: Cơ sở dữ liệu quan hệ mạnh mẽ
- **Cloudflare R2 Integration**: Lưu trữ file trên R2
- **MP4 Music Export**: Chọn nền đồ họa KhanhMelody hoặc video tải lên, tự lặp theo độ dài bài hát và đồng bộ chuyển động tới pha nhịp BPM được phân tích cùng sóng âm theo thời gian thực
- **TikTok Content Posting API**: Admin tạo video dọc từ bài hát, chống đăng trùng theo SHA-256, đăng riêng tư và tự dọn MP4 sau 24 giờ (cần cấu hình ứng dụng TikTok trước; xem [hướng dẫn tích hợp](README_TIKTOK.md))
- **CORS Support**: Hỗ trợ cross-origin requests
- **Database Migrations**: Quản lý schema với Flask-Migrate

## 📁 Cấu Trúc Dự Án

```
khanhmelody-backend/
├── app/
│   ├── __init__.py          # Flask app initialization
│   ├── config.py            # Configuration settings
│   ├── models/              # Database models
│   │   ├── __init__.py
│   │   ├── user.py          # User model
│   │   ├── song.py          # Song model
│   │   ├── wallet.py        # Wallet model
│   │   └── transaction.py   # Transaction model
│   └── routes/              # API routes
│       ├── __init__.py
│       ├── auth.py          # Authentication endpoints
│       ├── songs.py         # Song management endpoints
│       ├── users.py         # User management endpoints
│       ├── revenue.py       # Revenue tracking endpoints
│       ├── wallets.py       # Wallet management endpoints
│       └── upload.py        # File upload endpoints
├── init_db.py               # Database initialization script
├── run.py                   # Application entry point
├── requirements.txt         # Python dependencies
├── .env.example            # Environment variables template
└── README.md               # This file
```

## 💻 Yêu Cầu Hệ Thống

- **Python**: 3.9 hoặc cao hơn
- **PostgreSQL**: 12 hoặc cao hơn
- **pip**: Python package manager
- **Virtual Environment** (khuyến nghị)

## 🚀 Cài Đặt

### 1. Clone dự án

```bash
cd D:\khanhmelody\backend
```

### 2. Tạo virtual environment

```bash
# Windows
python -m venv venv
venv\Scripts\activate

# Linux/Mac
python3 -m venv venv
source venv/bin/activate
```

### 3. Cài đặt dependencies

```bash
pip install -r requirements.txt
```

### 4. Cài đặt PostgreSQL

**Windows:**
- Download từ: https://www.postgresql.org/download/windows/
- Cài đặt với password: `postgres` (hoặc thay đổi trong .env)

**Linux (Ubuntu/Debian):**
```bash
sudo apt update
sudo apt install postgresql postgresql-contrib
sudo service postgresql start
```

**Mac:**
```bash
brew install postgresql
brew services start postgresql
```

### 5. Tạo database

```bash
# Đăng nhập vào PostgreSQL
psql -U postgres

# Tạo database
CREATE DATABASE khanhmelody;

# Thoát
\q
```

## ⚙️ Cấu Hình

### 1. Copy file environment template

```bash
copy .env.example .env
```

### 2. Cập nhật file .env

Tạo khóa bí mật riêng cho Flask và JWT (mỗi khóa tối thiểu 32 ký tự), cấu hình `DATABASE_URL` và thông tin truy cập R2 trong `.env`. Đặt bucket R2 ở chế độ riêng tư; backend dùng URL ký tạm thời để nghe/tải. `R2_PUBLIC_URL` chỉ dùng để nhận diện các URL cũ trong database. Trong production, đặt `FLASK_ENV=production` và cấu hình `CORS_ORIGINS` thành danh sách origin được phép, phân cách bằng dấu phẩy.

Để phát nhạc không phụ thuộc backend, cấu hình bucket công khai riêng chỉ chứa HLS bằng `R2_STREAM_BUCKET_NAME` và hostname R2 riêng tại `R2_STREAM_PUBLIC_URL`. Với cấu hình hiện tại, dùng bucket `khanhmelody-v2` và URL phát triển công khai R2 `https://pub-914b2d328ae64b248b1057dc9e8aad33.r2.dev`. Bật quyền truy cập công khai cho riêng bucket này trong R2; không dùng hostname website/Pages làm URL kho nhạc và không dùng bucket riêng tư `R2_BUCKET_NAME`. Backend cần quyền đọc/ghi cả hai bucket. Khi Admin tải bài mới, backend giữ file gốc trong bucket riêng tư, chuyển mã HLS rồi đăng playlist lên bucket công khai; thao tác tải xuống vẫn cấp URL ký cho file gốc.

Sau khi xác minh cấu hình backend và quyền truy cập cả hai bucket, chạy `python publish_hls_catalog.py` từ thư mục `backend` một lần để chuyển các bài cũ và tạo `catalog/songs.json`. Sau đó, mọi thao tác thêm, sửa hoặc xóa bài hát qua API Admin đều xuất bản lại toàn bộ catalog từ database lên cùng object R2 trước khi trả thành công. Nếu R2 lỗi, API ghi log và trả lỗi đồng bộ; thay đổi database đã lưu, nên kiểm tra cấu hình R2 rồi chạy lại `python publish_hls_catalog.py` để đồng bộ lại catalog. Catalog được đánh dấu không cache để tránh người dùng nhận bản cũ. Cài dependencies từ `requirements.txt` để có FFmpeg đóng gói cùng `imageio-ffmpeg`. Frontend mặc định dùng URL R2 công khai ở trên cho HLS; chỉ cần đặt `VITE_STREAM_PUBLIC_URL` trong môi trường build nếu URL đổi. Cấu hình CORS của bucket chỉ cho GET/HEAD từ origin website `https://khanhmelodymussic.com` và expose các header range của media. Website công khai trên các thiết bị từ xa đọc catalog và HLS trực tiếp từ R2; giao diện chạy trên localhost tải catalog mới nhất từ `/api/public/catalog` của database để phản ánh ngay dữ liệu Admin.

## 🗄️ Khởi Tạo Database

```bash
python init_db.py
```

Lệnh này tạo schema nhưng không tạo tài khoản mẫu. Để tạo Admin đầu tiên, đặt `INITIAL_ADMIN_USERNAME`, `INITIAL_ADMIN_EMAIL` và `INITIAL_ADMIN_PASSWORD` trong môi trường; mật khẩu phải dài 16–72 ký tự. Nếu chạy lại với đúng username/email và mật khẩu, script cập nhật mật khẩu Admin. Nếu không đặt mật khẩu, tài khoản mới nhận mật khẩu ngẫu nhiên không thể dùng để đăng nhập từ xa; có thể đặt lại bằng cách chạy script với đủ ba biến. Sau khi chạy, xóa các biến này.

Trên chính máy chủ, mở `http://127.0.0.1:8882/admin-ui/` để dùng Admin không cần mật khẩu. Trên thiết bị khác, bấm **Quản trị** trên website để đăng nhập bằng tài khoản và mật khẩu Admin. Đặt website/API ở HTTPS khi cho phép đăng nhập từ xa. Phiên đăng nhập bằng mật khẩu hết hạn theo `JWT_ACCESS_TOKEN_EXPIRES`; đổi mật khẩu sẽ thu hồi các phiên cũ. Endpoint cấp phiên không mật khẩu chỉ chấp nhận kết nối loopback đến localhost và từ chối yêu cầu có `CF-Connecting-IP`.

Trên Windows, chạy `.\install_backend_startup.ps1` trong PowerShell một lần để đăng ký backend chạy nền và khởi động backend ngay. Tác vụ dùng Waitress, tự thử lại nếu server lỗi. Chạy PowerShell bằng **Run as administrator** để backend bắt đầu ngay khi Windows khởi động; nếu quyền Windows không cho phép, script dùng tác vụ hiện có để khởi động sau khi tài khoản đăng nhập. Dùng `.\stop_backend.ps1` để dừng; backend sẽ chạy lại ở lần khởi động Windows kế tiếp hoặc đăng nhập kế tiếp.

Tab **Khách truy cập** hiển thị lượt khách hôm nay, lũy kế từ đầu tuần/tháng/năm, tổng lượt từ trước đến nay và lịch sử 30 ngày. Mỗi trình duyệt được tính một lượt mỗi ngày; backend chỉ lưu mã trình duyệt đã băm cùng ngày ghé, không lưu địa chỉ IP. Bảng `site_visits` được tạo tự động khi khởi động backend.

## 🏃 Chạy Ứng Dụng

### Development Mode

```bash
python run.py
```

Server sẽ chạy tại: `http://0.0.0.0:8882`

### Production Mode với Gunicorn

```bash
gunicorn -w 4 -b 0.0.0.0:8882 run:app
```

## 📚 API Documentation

### Authentication Endpoints

#### POST /api/login
Đăng nhập thành viên hoặc Admin bằng mật khẩu để nhận JWT token có thời hạn.

**Request Body:**
```json
{
  "username": "admin",
  "password": "<admin-password>"
}
```

**Response:**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "user": {
    "id": 1,
    "username": "admin",
    "email": "admin@khanhmelody.com",
    "role": "admin"
  }
}
```

Không cần gọi endpoint này khi dùng giao diện Admin trên localhost; giao diện tự lấy phiên nội bộ.

#### POST /api/register
Đăng ký user mới

**Request Body:**
```json
{
  "username": "newuser",
  "email": "newuser@example.com",
  "password": "password123"
}
```

#### GET /api/me
Lấy thông tin user hiện tại

**Headers:**
```
Authorization: Bearer <token>
```

#### POST /api/change-password
Đổi mật khẩu tài khoản đã đăng nhập; mật khẩu mới phải dài 8–72 ký tự.

**Request Body:**
```json
{
  "current_password": "current-password",
  "new_password": "easy-to-remember-passphrase"
}
```

### Songs Endpoints

#### GET /api/admin/songs
Lấy danh sách tất cả bài hát

**Headers:**
```
Authorization: Bearer <token>
```

**Response:**
```json
[
  {
    "id": 1,
    "title": "Em Của Ngày Hôm Qua",
    "artist": "Sơn Tùng M-TP",
    "album": "m-tp",
    "genre": "Pop",
    "price": 50000,
    "audio_url": "https://khanhmelody.r2.dev/songs/song1.mp3",
    "play_count": 1500000,
    "download_count": 50000,
    "duration": 240,
    "created_at": "2024-01-15T10:30:00",
    "updated_at": "2024-01-15T10:30:00"
  }
]
```

#### POST /api/admin/songs
Thêm bài hát mới (Admin only)

**Headers:**
```
Authorization: Bearer <token>
```

**Request Body:**
```json
{
  "title": "Bài Hát Mới",
  "artist": "Ca Sĩ",
  "album": "Album",
  "genre": "Pop",
  "price": 50000,
  "audio_url": "https://khanhmelody.r2.dev/songs/new-song.mp3",
  "duration": 240
}
```

#### PUT /api/admin/songs/:id
Cập nhật bài hát (Admin only)

**Headers:**
```
Authorization: Bearer <token>
```

**Request Body:**
```json
{
  "title": "Title Updated",
  "artist": "Artist Updated",
  "price": 60000
}
```

#### POST /api/admin/songs/:id/export
Xuất bài hát thành MP4 (Admin only). Có thể chọn nền mặc định bằng `video_url: null`, dùng video đã gắn với bài hát bằng cách bỏ qua `video_url`, hoặc truyền object key `video/...` của video nền đã tải lên. Video nền ngắn hơn bài hát sẽ tự lặp đến hết thời lượng; để `bpm` là `null` hoặc bỏ qua để backend phân tích nhịp và pha nhịp tự động. Sóng âm phản ứng theo đúng tín hiệu âm thanh trong suốt video.

**Request Body:**
```json
{
  "video_url": null,
  "bpm": null
}
```

#### DELETE /api/admin/songs/:id
Xóa bài hát (Admin only)

**Headers:**
```
Authorization: Bearer <token>
```

### Users Endpoints

#### GET /api/admin/users
Lấy danh sách tất cả users (Admin only)

**Headers:**
```
Authorization: Bearer <token>
```

#### POST /api/admin/users
Thêm user mới (Admin only)

**Headers:**
```
Authorization: Bearer <token>
```

**Request Body:**
```json
{
  "username": "newuser",
  "email": "newuser@example.com",
  "password": "password123",
  "role": "user",
  "is_active": true,
  "wallet_balance": 100000
}
```

#### PUT /api/admin/users/:id
Cập nhật user (Admin only)

**Headers:**
```
Authorization: Bearer <token>
```

**Request Body:**
```json
{
  "username": "updated_username",
  "role": "admin",
  "is_active": false
}
```

#### DELETE /api/admin/users/:id
Xóa user (Admin only)

**Headers:**
```
Authorization: Bearer <token>
```

### Revenue Endpoints

#### GET /api/admin/revenue
Lấy thống kê doanh thu (Admin only)

**Headers:**
```
Authorization: Bearer <token>
```

**Response:**
```json
{
  "total_revenue": 150000000,
  "total_transactions": 1250,
  "transactions": [
    {
      "id": 1,
      "user_id": 1,
      "song_id": 1,
      "song_title": "Em Của Ngày Hôm Qua",
      "amount": 50000,
      "transaction_type": "purchase",
      "status": "completed",
      "created_at": "2024-01-15T10:30:00"
    }
  ],
  "monthly_revenue": [
    {
      "month": "2024-01",
      "revenue": 4000000
    }
  ]
}
```

### Wallets Endpoints

#### GET /api/admin/wallets
Lấy danh sách tất cả ví (Admin only)

**Headers:**
```
Authorization: Bearer <token>
```

#### POST /api/admin/wallets/:id/topup
Nạp tiền vào ví (Admin only)

**Headers:**
```
Authorization: Bearer <token>
```

**Request Body:**
```json
{
  "amount": 100000
}
```

#### POST /api/admin/wallets/:id/deduct
Trừ tiền từ ví (Admin only)

**Headers:**
```
Authorization: Bearer <token>
```

**Request Body:**
```json
{
  "amount": 50000
}
```

### Upload Endpoints

#### POST /api/upload/r2
Upload file lên Cloudflare R2

**Headers:**
```
Authorization: Bearer <token>
Content-Type: multipart/form-data
```

**Form Data:**
- `file`: File cần upload
- `objectKey`: Tên file (tùy chọn)

**Response:**
```json
{
  "message": "File uploaded successfully",
  "url": "https://khanhmelody.r2.dev/songs/song1.mp3",
  "objectKey": "songs/song1.mp3"
}
```

#### POST /api/upload/presigned-url
Tạo presigned URL cho direct upload

**Headers:**
```
Authorization: Bearer <token>
```

**Request Body:**
```json
{
  "objectKey": "songs/song1.mp3",
  "fileType": "audio/mpeg"
}
```

**Response:**
```json
{
  "presignedUrl": "https://...",
  "publicUrl": "https://khanhmelody.r2.dev/songs/song1.mp3",
  "objectKey": "songs/song1.mp3"
}
```

## 🧪 Kiểm Thử API

### Sử dụng cURL

**1. Login để lấy token:**
```bash
curl -X POST http://127.0.0.1:8882/api/login \
  -H "Content-Type: application/json" \
  -d "{\"username\":\"admin\",\"password\":\"<admin-password>\"}"
```

Để đăng nhập từ xa, dùng HTTPS của website/API. Không cần dùng login API từ trình duyệt trên máy chủ; mở `http://127.0.0.1:8882/admin-ui/` để lấy phiên nội bộ.

**2. Lưu token vào biến:**
```bash
# Windows PowerShell
$TOKEN = "your_token_here"

# Linux/Mac
TOKEN="your_token_here"
```

**3. Test lấy danh sách songs:**
```bash
curl http://192.168.0.125:8882/api/admin/songs \
  -H "Authorization: Bearer $TOKEN"
```

**4. Test thêm song mới:**
```bash
curl -X POST http://192.168.0.125:8882/api/admin/songs \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d "{\"title\":\"Test Song\",\"artist\":\"Test Artist\",\"price\":50000}"
```

### Sử dụng Postman

1. Import collection hoặc tạo request mới
2. Set base URL: `http://192.168.0.125:8882`
3. Login trước để lấy token
4. Add header `Authorization: Bearer <token>` cho các request cần authentication

### Sử dụng Python requests

```python
import requests

BASE_URL = "http://127.0.0.1:8882"

# Login bằng tài khoản Admin hoặc thành viên.
response = requests.post(f"{BASE_URL}/api/login", json={
    "username": "admin",
    "password": "<admin-password>"
})
token = response.json()['access_token']

# Gọi API; giữ token bí mật và không ghi nó vào log.
headers = {"Authorization": f"Bearer {token}"}
response = requests.get(f"{BASE_URL}/api/admin/songs", headers=headers)
print(response.json())
```

## 🚀 Deployment

### Deployment với Gunicorn

```bash
# Install gunicorn
pip install gunicorn

# Run with 4 workers
gunicorn -w 4 -b 0.0.0.0:8882 run:app
```

### Deployment với Systemd (Linux)

Tạo file `/etc/systemd/system/khanhmelody.service`:

```ini
[Unit]
Description=KhanhMelody Backend API
After=network.target

[Service]
User=www-data
Group=www-data
WorkingDirectory=/path/to/khanhmelody/backend
Environment="PATH=/path/to/venv/bin"
ExecStart=/path/to/venv/bin/gunicorn -w 4 -b 0.0.0.0:8882 run:app
Restart=always

[Install]
WantedBy=multi-user.target
```

Start service:
```bash
sudo systemctl start khanhmelody
sudo systemctl enable khanhmelody
```

### Deployment với Docker (Tùy chọn)

Tạo `Dockerfile`:

```dockerfile
FROM python:3.9-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8882

CMD ["gunicorn", "-w", "4", "-b", "0.0.0.0:8882", "run:app"]
```

Build và run:
```bash
docker build -t khanhmelody-backend .
docker run -p 8882:8882 --env-file .env khanhmelody-backend
```

## 🔒 Security Notes

- **Production Environment:**
  - Thay đổi `JWT_SECRET_KEY` thành key mạnh
  - Sử dụng HTTPS cho production
  - Cấu hình firewall để giới hạn access
  - Regular database backups
  - Monitor logs for suspicious activity

- **Database:**
  - Sử dụng strong password cho PostgreSQL
  - Limit database user permissions
  - Enable SSL connections

## 🐛 Troubleshooting

### Database connection error
- Kiểm tra PostgreSQL đang chạy
- Xác nhận DATABASE_URL trong .env đúng
- Test connection: `psql -U postgres -d khanhmelody`

### Port already in use
- Kiểm tra process đang dùng port 8882: `netstat -ano | findstr :8882`
- Kill process hoặc đổi port trong `run.py`

### R2 upload error
- Xác nhận R2 credentials trong .env
- Kiểm tra bucket name tồn tại
- Verify R2 account permissions

## 📝 License

Dự án KhanhMelody - Bản quyền © 2024

## 📞 Support

Nếu có vấn đề, liên hệ:
- Email: admin@khanhmelody.com
- Website: https://khanhmelodymussic.com
