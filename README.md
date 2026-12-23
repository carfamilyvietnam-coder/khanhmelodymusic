# KhanhMelody

Repo chính duy nhất để quản lý website `khanhmelodymussic.com` và backend API.

## Cấu trúc

- `frontend/public-app/`: website công khai và màn hình Admin khóa đơn giản (`/#/admin`); nghe nhạc trực tiếp từ R2, không cần backend/API.
- `frontend/admin/`: mã Admin cũ để tham khảo/khôi phục; lệnh build hiện tại không dùng thư mục nguồn này.
- `frontend/member/`: frontend thành viên riêng.
- `backend/`: Flask API, xác thực Admin, cơ sở dữ liệu và tích hợp Cloudflare R2.
- `D:\KhanhMelody-v2`: bản frontend độc lập cũ ở ngoài repo; các chức năng hiện có của nó đã nằm trong `frontend/public-app/`. Không cần chép đè hoặc build từ thư mục này.

Các bản `backup`, `archive`, gói triển khai và bản build cũ trên ổ D: được giữ nguyên, không phải nguồn để chỉnh sửa hay build website.

## Phát triển frontend chính

```powershell
cd frontend/public-app
npm ci
npm run dev
```

## Build website/Admin

Từ thư mục gốc repo:

```powershell
npm run build:admin
```

Lệnh này build `frontend/public-app/` vào `frontend/admin/dist/` theo cấu hình triển khai Cloudflare Pages.

Trang công khai dành cho khách nghe nhạc và tải nhạc trả phí. Khi mở giao diện Admin trên chính máy chủ qua localhost, phiên quản trị được cấp không cần mật khẩu; thiết bị khác phải đăng nhập bằng tài khoản Admin. Backend hiện có lưu nội dung dùng chung để khách thấy bài mới. Admin có báo cáo lượt khách hôm nay, lũy kế tuần/tháng/năm và lịch sử 30 ngày.

## Backend

Xem `backend/README.md` để cài đặt, cấu hình môi trường và chạy Flask API. Không đưa thông tin bí mật trong `.env` lên Git.
