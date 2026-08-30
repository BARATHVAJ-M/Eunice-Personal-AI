# Eunice Core Architecture

Welcome to the active codebase for **Eunice**, the local autonomous personal AI.

Eunice is built on a split-architecture model to maximize performance while allowing you to control your AI from any device. Because running a local LLM requires significant hardware resources, the heavy lifting is completely decoupled from the user interface.

## 📂 Project Structure

This directory is split into two primary components:

### 1. [`eunice_backend`](./eunice_backend)
The brain of the operation. This is a Starlette REST API designed to run natively on an Android device via Termux (or any local Linux environment). It handles:
- Communicating directly with the Ollama LLM (`qwen2.5:1.5b`).
- Managing the SQLite database for long-term memory and context.
- Routing requests to the appropriate agent.

### 2. [`eunice_client`](./eunice_client)
The interface. Currently, this is a lightweight Python Command Line Interface (CLI) that runs on your PC. It connects to the phone's backend via an ADB (Android Debug Bridge) port forward.
- Provides a chat-like interface.
- Sends user prompts to the backend.
- Displays Eunice's responses.

> 📖 **To run the project, please see the specific READMEs inside the `eunice_backend` and `eunice_client` folders.**
