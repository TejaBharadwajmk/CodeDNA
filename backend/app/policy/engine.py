from typing import Any

from app.policy.models import PolicyEvaluationResult, PolicyRecord
from app.policy.rules import list_policies, matches_conditions

_PRECEDENCE_ORDER = ("DENY", "REQUIRE_APPROVAL", "ALLOW")


def evaluate_policy(
    task_id: str,
    tool_name: str,
    arguments: dict[str, Any],
    workspace_id: str | None = None,
) -> PolicyEvaluationResult:
    """
    Evaluate all enabled policies matching (workspace_id, task_id, tool_name, arguments).

    Strict precedence:
        DENY > REQUIRE_APPROVAL > ALLOW > DEFAULT DENY
    """
    enabled_policies = list_policies(
        enabled_only=True,
        workspace_id=workspace_id,
        filter_workspace=True,
    )
    matching: list[PolicyRecord] = []

    for policy in enabled_policies:
        if policy.task_id not in ("*", task_id):
            continue
        if policy.tool_name not in ("*", tool_name):
            continue
        if not matches_conditions(policy.conditions, arguments):
            continue
        matching.append(policy)

    for decision in _PRECEDENCE_ORDER:
        tier_matches = [p for p in matching if p.decision == decision]
        if tier_matches:
            # list_policies already orders by priority ASC, created_at ASC, id ASC
            winner = tier_matches[0]
            return PolicyEvaluationResult(
                decision=winner.decision,
                policy_id=winner.id,
                policy_name=winner.name,
                reason=winner.reason,
            )

    return PolicyEvaluationResult(
        decision="DENY",
        policy_id=None,
        policy_name=None,
        reason="Default deny: no matching allow policy",
    )
