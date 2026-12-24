"""Add user background category to profiles."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_profile_background"
down_revision: Union[str, None] = "0001_users_profiles"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "user_profiles",
        sa.Column(
            "background_type",
            sa.String(length=12),
            server_default="learner",
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "user_background",
        "user_profiles",
        "background_type IN ('professional', 'student', 'learner', 'skill_seeker')",
    )


def downgrade() -> None:
    op.drop_constraint("user_background", "user_profiles", type_="check")
    op.drop_column("user_profiles", "background_type")
