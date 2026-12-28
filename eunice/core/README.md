# 🧠 Core Module (Layer 3: Cognitive Orchestration)
**Role:** The brain of Eunice. Responsible for goal decomposition, step planning, task state tracking, and human-in-the-loop safety confirmation.

### Encapsulation Rules:
- Receives user prompts from the API layer.
- Calls the Model module for planning.
- Passes validated steps to the Execution module.
- NEVER calls the OS or terminal directly (delegates to Execution).
- Changes to planning algorithms or task state logic stay isolated inside this folder.
