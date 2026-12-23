# KhanhMelody Pages deployment

The Cloudflare Pages project `khanhmelody-admin` serves the public customer site. Its Admin link opens `http://127.0.0.1:8882/admin-ui/`; this reaches the Admin page only when clicked in a browser running on the server. Customer machines cannot reach the server's localhost Admin page. No Admin password or separate service is required.

- **Pages project:** `khanhmelody-admin`
- **Production URL:** `https://khanhmelodymussic.com`
- **Admin URL:** `https://khanhmelodymussic.com/#/admin`
- **Pages preview domain:** `https://khanhmelody-admin.pages.dev`
- **Build command:** `npm run build:admin`
- **Build output directory:** `frontend/admin/dist`

The root `build:admin` command builds the clean app in `frontend/public-app` into the existing output directory. The old Admin source remains in `frontend/admin/src` as a rollback copy.

Build and deploy as usual. The existing backend serves the Admin page on localhost and issues an Admin session only to local requests. Listening reads the catalog and audio directly from R2.

Admin management and paid-download submissions use the backend API through Cloudflare Tunnel at `https://api.khanhmelodymussic.com/api`; do not open port 8882 to the Internet or configure router port forwarding. Keep database, JWT, and R2 credentials only in the backend environment. Never put those credentials in frontend `VITE_*` variables, because Vite embeds them in public JavaScript.
