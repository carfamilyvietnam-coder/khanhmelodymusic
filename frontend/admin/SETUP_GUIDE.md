# KhanhMelody Admin access

The public music catalog is hosted on the public website. Clicking Admin on the server opens its local Admin interface through the existing backend on port 8882. Customers cannot reach that localhost page. No Admin password or additional local service is needed.

The Cloudflare Pages build uses the root command `npm run build:admin` and output directory `frontend/admin/dist`. The existing backend serves the Admin UI and its APIs on localhost; Admin writes update data shared with customers.

Keep all database, JWT, and R2 secrets in the backend environment, never in frontend `VITE_*` variables.
