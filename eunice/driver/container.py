"""Dependency Injection (DI) Container bridging Core and Execution."""
from eunice.execution.core.registry import ConnectorRegistry, connector_registry
from eunice.execution.driver import ExecutionDriver
from .contract_menu import ContractMenuBuilder


class DriverContainer:
    """DI container providing generic ExecutionDriver and ContractMenuBuilder."""

    def __init__(self, registry: ConnectorRegistry):
        self.registry = registry
        self.execution_driver = ExecutionDriver(registry)
        self.contract_menu = ContractMenuBuilder(registry)


# Global DI driver container wired to connector_registry
driver_container = DriverContainer(connector_registry)
