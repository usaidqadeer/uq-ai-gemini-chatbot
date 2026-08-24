# UQ AI Gemini Chatbot

Full-stack AI chatbot built with React, FastAPI, Firebase Authentication and Gemini 3.5.

## Local backend

1. Copy `.env.example` to `.env` and set `GEMINI_API_KEY`.
2. Keep `firebase-service-account.json` beside `main.py`, or set `FIREBASE_SERVICE_ACCOUNT_JSON`.
3. Install and run:

```bash
pip install -r requirements.txt
uvicorn main:app --reload
```

## Local frontend

```bash
cd react-ai-chatbot
npm install
npm run dev
```

For an online backend, copy `react-ai-chatbot/.env.example` to `.env` and set `VITE_API_URL` to the deployed backend URL.

Never upload `.env` or `firebase-service-account.json` to GitHub.
