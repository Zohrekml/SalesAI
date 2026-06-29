# Admin Panel

Next.js dashboard for shop owners using the AI Sales Assistant bot. Register or log in, then manage products, FAQs, business info/personality, and view conversation reports. It talks to the FastAPI backend in the parent repo (see `lib/api.ts`).

## Getting started

```bash
npm install
copy .env.local.example .env.local   # set BACKEND_URL to the FastAPI backend (default http://localhost:8000)
npm run dev
```

Open [http://localhost:3000](http://localhost:3000).

See the root [README](../README.md) for how to run the backend, bot, and database this panel depends on.
