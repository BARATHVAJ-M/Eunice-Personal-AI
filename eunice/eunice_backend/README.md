# Eunice Backend (Android/Termux)

This directory contains the core API and reasoning engine for Eunice. It is designed to be completely decoupled from the UI, running as a headless server on an Android device via Termux.

By running the backend on your phone, Eunice is always with you, always private, and has direct physical access to your device's sensors and APIs.

## ⚙️ Tech Stack
- **API Framework:** Starlette (Ultra-lightweight, avoids heavy dependencies that fail to compile on Termux).
- **Database:** SQLite3 (Local file-based memory).
- **LLM Integration:** `httpx` communicating with local `Ollama`.

## 🚀 Setup & Execution

### Prerequisites on Android
1. Install [Termux](https://f-droid.org/en/packages/com.termux/).
2. Install [Ollama for Termux](https://ollama.com/) and download the Qwen model.
3. Install Python 3.

### 1. Start Ollama
Open a Termux session and ensure the model is running:
```bash
ollama run qwen2.5:1.5b
```

### 2. Install Dependencies
Open a second Termux session, navigate to this backend folder, and install the required Python packages:
```bash
pip install starlette uvicorn httpx
```

### 3. Run the Server
Start the Uvicorn server to host the Starlette API:
```bash
uvicorn main:app --host 0.0.0.0 --port 8000
```

The backend is now live! It is waiting for requests from the `eunice_client`.
