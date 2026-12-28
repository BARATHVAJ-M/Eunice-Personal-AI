"""Database Seeder: Injects default conversation, persona, and task templates."""
import time
from eunice.storage.contracts.conversation_repo import IConversationRepository
from eunice.storage.contracts.task_repo import ITaskRepository
from eunice.core.schemas.contracts import Message, Task, TaskStep, StepAction, RiskLevel, TaskStatus
from eunice.foundation.config import settings
from eunice.foundation.utils.logger import logger


class DatabaseSeeder:
    """Initializes first-run default data in the configured database."""

    @staticmethod
    async def seed_if_empty(conv_repo: IConversationRepository, task_repo: ITaskRepository):
        existing_convs = await conv_repo.list_conversations(limit=1)
        if existing_convs:
            return  # Already seeded

        logger.info("First run detected: Seeding initial conversation and templates...")
        default_model = settings.models.default_model

        # 1. Seed Welcome Conversation (pinned so 30-day TTL never deletes it)
        welcome_id = "welcome-session"
        await conv_repo.create_conversation(welcome_id, "Welcome to EUNICE", default_model, is_pinned=True)
        welcome_msg = Message(
            conversation_id=welcome_id,
            role="assistant",
            content=(
                "Hello! I am EUNICE, your sovereign local AI operating system.\n\n"
                "I run 100% privately on your laptop via Ollama with zero cloud surveillance. "
                "I can organize your files, manage your Gmail, run terminal tasks, search the web, "
                "and execute workflows safely with your approval.\n\n"
                "What would you like to do today?"
            ),
            model_name=default_model
        )
        await conv_repo.save_message(welcome_msg)

        # 2. Seed Sample Task Templates
        template_task = Task(
            task_id="template-system-check",
            conversation_id=welcome_id,
            user_goal="System Health & Battery Check",
            model_name=default_model,
            status=TaskStatus.READY,
            steps=[
                TaskStep(
                    task_id="template-system-check",
                    order=1,
                    description="Inspect active RAM, CPU, and laptop battery status",
                    action=StepAction(tool_name="os", action="get_telemetry"),
                    risk_level=RiskLevel.SAFE
                )
            ]
        )
        await task_repo.save_task(template_task)
        logger.info("Database seeding complete.")
