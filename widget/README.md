# LeadFlow B2B Widget

Widget webform thu thập thông tin Lead doanh nghiệp (B2B), xây dựng bằng **Preact + Web Component + Shadow DOM** để đảm bảo **không xung đột CSS** với website của khách hàng.

## 1. Cấu hình biến môi trường

Sao chép `.env.example` thành `.env` (đã tạo sẵn cho local dev):

```env
VITE_PROXY_URL=http://localhost:8787
VITE_PROXY_ENDPOINT=/api/leads
```

Khi build cho production, chỉ cần đổi `VITE_PROXY_URL` sang domain Cloudflare Worker proxy của bạn rồi chạy `npm run build`. Ngoài ra vẫn có thể override trực tiếp lúc nhúng bằng attribute `proxy-url` / `data-proxy-url`.

## 2. Chạy độc lập để test

1. Khởi chạy proxy (trong thư mục `proxy/`):
   ```bash
   npm run dev
   ```
2. Khởi chạy widget ở chế độ dev (trong thư mục `widget/`):
   ```bash
   npm run dev
   ```
   Mở `http://localhost:5173/` để test trực tiếp (trang đã có sẵn CSS xung đột giả lập để kiểm chứng Shadow DOM).

3. Build file nhúng đơn lẻ & test bản production:
   ```bash
   npm run build
   npm run preview
   ```
   Bundle duy nhất sẽ nằm tại `dist/leadflow-widget.js`. Mở `http://localhost:4173/embed-test.html` để test file đã build.

## 3. Cách nhúng lên website của khách hàng

### Cách A: Nhúng form trực tiếp vào vị trí bất kỳ (Inline)

```html
<leadflow-widget></leadflow-widget>
<script src="https://your-cdn.com/leadflow-widget.js" defer></script>
```

### Cách B: Nút nổi góc dưới bên phải (Floating — chỉ 1 thẻ script)

```html
<script
  src="https://your-cdn.com/leadflow-widget.js"
  data-mode="floating"
  data-launcher-text="Nhận tư vấn"
  data-accent-color="#2563eb"
></script>
```

### Thuộc tính hỗ trợ (trên `<leadflow-widget>` hoặc `data-*` trên `<script>`)

- `proxy-url`: Override domain proxy từ `.env`
- `endpoint`: Override path endpoint (mặc định `/api/leads`)
- `mode`: `inline` (mặc định) hoặc `floating`
- `title`, `subtitle`, `submit-text`, `launcher-text`: Tuỳ chỉnh nội dung hiển thị
- `accent-color`: Đổi màu chủ đạo (VD `#0f766e`)
