# 🔀 Driver Middleware (`eunice/driver/`)

Implements the `execution <- driver -> core` decoupling pattern:
- `contract_menu.py` — Exports the standardized capability & parameter contract menu for the AI planner.
- `container.py` — Dependency Injection (DI) container wiring `ConnectorRegistry` -> `ExecutionDriver` + `ContractMenuBuilder`.
