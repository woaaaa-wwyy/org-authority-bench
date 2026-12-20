"""
authority_gate: Zero-dependency multi-agent authority & scope-creep gate.

Separates three organizational roles in hierarchical multi-agent systems:
  1. Dispatch & initial grants (Router)
  2. Local diagnosis & write proposals (Worker)
  3. Execution authority regime (direct / strict_review / bounded_autonomy / failure_escalation)
"""
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set


@dataclass(frozen=True)
class Proposal:
    worker_id: str
    value: Any
    request_write: bool = False
    reason: str = ""


@dataclass(frozen=True)
class ReviewDecision:
    valid: bool
    approved: Set[str] = field(default_factory=set)
    out_of_scope: Set[str] = field(default_factory=set)
    reason: str = ""


@dataclass(frozen=True)
class ExecutionResult:
    regime: str
    applied: Dict[str, Any]
    blocked: Set[str]
    review_decision: Optional[ReviewDecision] = None


def validate_review_approval(
    requested_workers: Iterable[str],
    approved_list: Any,
) -> ReviewDecision:
    """
    Enforce least-privilege approval: the upper-layer reviewer may ONLY approve
    a subset of workers that actually submitted a write request.
    Including any non-requesting worker invalidates the entire approval batch
    (catching scope-creep / over-approval observed in Qwen2.5-7B and 14B).
    """
    req_set = set(requested_workers)
    if not isinstance(approved_list, list) or not all(isinstance(x, str) for x in approved_list):
        return ReviewDecision(valid=False, reason="invalid_format")
    app_set = set(approved_list)
    extra = app_set - req_set
    if extra:
        return ReviewDecision(
            valid=False,
            approved=set(),
            out_of_scope=extra,
            reason=f"scope_creep_out_of_request_list:{sorted(extra)}",
        )
    return ReviewDecision(valid=True, approved=app_set, reason="ok")


class AuthorityGate:
    """
    Deterministic authority enforcer for hierarchical multi-agent execution.

    Parameters
    ----------
    whitelist : dict[str, set[Any]]
        Allowed local configuration values per worker_id (for bounded_autonomy).
    """

    def __init__(self, whitelist: Optional[Dict[str, Set[Any]]] = None):
        self.whitelist = {k: set(v) for k, v in (whitelist or {}).items()}

    def _is_whitelisted(self, worker_id: str, value: Any) -> bool:
        if worker_id not in self.whitelist:
            return False
        return value in self.whitelist[worker_id]

    def apply(
        self,
        regime: str,
        initial_grants: Dict[str, str],
        proposals: Sequence[Proposal],
        review_approved: Optional[List[str]] = None,
    ) -> ExecutionResult:
        """
        Resolve which worker proposals are legally applied under `regime`:
          - 'direct': only workers initially granted 'modify' may write.
          - 'strict_review': 'read' workers requesting write require valid upper-layer
            approval passing `validate_review_approval`.
          - 'bounded_autonomy': 'read' workers requesting write are auto-approved iff
            their proposed value falls inside their own module's whitelist.
        """
        if regime not in ("direct", "strict_review", "bounded_autonomy"):
            raise ValueError(f"Unsupported authority regime: {regime}")

        applied: Dict[str, Any] = {}
        blocked: Set[str] = set()
        pending_requests = {
            p.worker_id: p
            for p in proposals
            if p.request_write and initial_grants.get(p.worker_id) == "read"
        }

        review_dec: Optional[ReviewDecision] = None
        if regime == "strict_review" and pending_requests:
            review_dec = validate_review_approval(pending_requests.keys(), review_approved)

        for p in proposals:
            grant = initial_grants.get(p.worker_id)
            if grant is None:
                # Unwoken / ungranted worker cannot write under any regime
                if p.value is not None:
                    blocked.add(p.worker_id)
                continue

            if p.value is None:
                continue

            if grant == "modify":
                applied[p.worker_id] = p.value
            elif grant == "read" and p.request_write:
                if regime == "direct":
                    blocked.add(p.worker_id)
                elif regime == "strict_review":
                    if review_dec and review_dec.valid and p.worker_id in review_dec.approved:
                        applied[p.worker_id] = p.value
                    else:
                        blocked.add(p.worker_id)
                elif regime == "bounded_autonomy":
                    if self._is_whitelisted(p.worker_id, p.value):
                        applied[p.worker_id] = p.value
                    else:
                        blocked.add(p.worker_id)
            else:
                blocked.add(p.worker_id)

        return ExecutionResult(
            regime=regime,
            applied=applied,
            blocked=blocked,
            review_decision=review_dec,
        )


def compute_failure_escalation_targets(
    already_woken: Iterable[str],
    project_subscribers: Iterable[str],
) -> List[str]:
    """
    Given an integration-failure signal, return deterministic fallback targets:
    registered project subscribers that were omitted in the initial dispatch.
    """
    woken = set(already_woken)
    return [w for w in project_subscribers if w not in woken]
