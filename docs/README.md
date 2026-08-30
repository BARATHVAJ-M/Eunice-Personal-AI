# Eunice Documentation & Engine Blueprints

This `docs` directory serves as the master blueprint for the entire Eunice architecture. It contains the theoretical foundations, design patterns, and exact specifications for the **150 specialized autonomous agents** that power the Eunice operating system.

## 📂 Folder Structure

- **`/engines`**: Contains the highly detailed markdown specifications for every single agent, tool, and system engine. This includes:
  - System Engines (e.g., Knowledge Graph, Permission Engine, Battery Optimization).
  - Agent Definitions (e.g., Debug Agent, Code Writer, Notification Triage).
  - Tool Definitions (e.g., Browser Tool, Map Tool, Math Tool).
- **`Root Docs`**: The files located directly in this `docs/` folder outline the high-level architectures, such as:
  - System Models & Inference rules.
  - Dual Device Console Architecture (PC to Android).
  - Web Scraping & Event Background Systems.

## 🧠 The 150-Agent Philosophy

Unlike traditional AI that uses a single massive neural network to guess the right output, Eunice routes user intents to highly specialized **Agents**. 

Each Agent is an expert in one specific domain (like Calendar Management, Math, or System Control) and has access to specific restricted **Tools**. This modular architecture allows Eunice to be highly capable while running on lower-end local hardware like an Android phone.
