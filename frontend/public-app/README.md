# KhanhMelody public site and Admin

This Vite app serves the public music catalog. When opened on the application server at `localhost` or `127.0.0.1`, the Admin button is visible and switches to the Admin screen in the same page; it uses a passwordless local session. On all other hosts the button is hidden, direct Admin routes return to the public site, and the backend rejects remote Admin API requests. The existing backend must be running on the server at port 8882.

The local Admin console stays on the server's internal address. Its brand and **Trang công khai** links open the production site with a return-navigation marker; that page shows **Quay lại Admin** to return to the server's loopback-only `/admin` shortcut. The backend redirects that shortcut to Admin UI only for loopback requests and returns 404 to remote clients.

On the local server, the public catalog is reloaded from the backend database whenever the public view opens, so it reflects songs currently shown in Admin even if R2's catalog has not refreshed yet. Remote visitors load the published catalog and HLS audio directly from Cloudflare R2. Admin uploads also publish catalog changes to R2 for remote visitors.

The Admin console includes visitor totals for today, the current week, month, year, all time, and each of the last 30 days. A browser is counted once per day using an anonymous random ID; the server stores only its hash, not the visitor's IP address.

The public app has a **Thoát** button that asks the browser to close the app window. Browsers may block pages from closing tabs they did not open; when blocked, the app explains that the user must close the tab manually.

Paid-download submissions still use the Flask API at `https://api.khanhmelodymussic.com/api`; this is separate from listening and Admin access. Set `VITE_API_BASE_URL` to override it. The VIB VietQR image is rendered for 50,000 VND downloads. A customer submission is not bank-verified.

The public page includes Vietnamese titles and descriptive copy, social preview metadata, WebSite structured data, and `robots.txt`. Cloudflare Pages Functions at `/song/:id` generate a server-rendered, shareable detail page with per-song Open Graph/Twitter metadata from the current R2 catalog. Sharing the homepage or general app link uses the canonical production homepage without autoplay parameters. Sharing a specific song creates a `/song/:id?autoplay=1` link; human visitors are forwarded to the player page and playback starts when the browser permits it, otherwise the player displays a prompt to press play. Crawlers retain the server-rendered metadata page. The `/sitemap.xml` function reads that same catalog and includes the homepage and every current `/song/:id` URL. The functions default to the configured public stream bucket URL; set the Pages runtime variable `STREAM_CATALOG_URL` if the catalog URL changes. Deploy the project with its root `functions/` directory enabled; keep the canonical domain in those functions aligned with the Pages custom domain.

The full horizontal brand image at `public/social-preview.png` (1200x630) is used for Open Graph and Twitter share previews. The canonical production domain is `https://khanhmelodymussic.com`.

## Local development

```powershell
npm ci
npm run dev
```

## Cloudflare Pages

The `khanhmelody-admin` Pages project currently serves the custom domain. Its root build runs `npm run build:admin`, which builds this app into `frontend/admin/dist` while leaving the old Admin source intact as a rollback copy. Keep the Pages output directory set to `frontend/admin/dist`.

The default `VITE_STREAM_PUBLIC_URL` is the public R2 development URL `https://pub-914b2d328ae64b248b1057dc9e8aad33.r2.dev`; override it in the Pages build environment only if the bucket URL changes. Public access must be enabled for the `khanhmelody-v2` bucket, and its CORS must allow GET/HEAD from both website origins: `https://khanhmelodymussic.com` and `https://www.khanhmelodymussic.com`.
