# Eunice Client (PC Console)

This directory contains the Command Line Interface (CLI) used to interact with the Eunice Backend running on your Android device.

By separating the client from the backend, you can control your phone's AI comfortably from your desktop keyboard, while Eunice executes actions and reasoning locally on the phone hardware.

## 🚀 Setup & Execution

### Prerequisites
- The **Eunice Backend** must be actively running on your Android device via Termux (Port 8000).
- Your phone must be connected to your PC via a USB cable.
- **ADB (Android Debug Bridge)** must be installed on your PC.

### 1. Establish the ADB Tunnel
To allow your PC to communicate with the Termux server running on your phone, you need to forward the ports over USB. Open a terminal on your PC and run:
```powershell
adb reverse tcp:8000 tcp:8000
```
*(This maps your PC's `localhost:8000` directly to your phone's `localhost:8000`)*.

### 2. Install Dependencies
If you haven't already, install the `httpx` library for Python on your PC:
```powershell
pip install httpx
```

### 3. Start the Client
Run the Python script to boot up the interactive Eunice terminal:
```powershell
python cmd_interface.py
```

You can now select an existing conversation or start a new one to chat directly with Eunice!
