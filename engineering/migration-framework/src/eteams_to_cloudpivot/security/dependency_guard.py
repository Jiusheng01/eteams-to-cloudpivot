"""Dependency closure, topological ordering, conflict and precondition guard.

Nodes are plain mappings with at least id and dependsOn (camel or snake).
The guard is deterministic and fail-closed: missing dependencies, unknown
dependency state, duplicates, cycles, conflicts and failed/unverified
preconditions are denials.  A successful plan decision exposes a stable
topological order in decision.metadata["topological_order"].
"""

from __future__ import annotations

import heapq
from collections import defaultdict
from typing import Any, Iterable, Mapping

from . import codes
from .models import DecisionBuilder, GateDecision
from .policy import SecurityPolicy


def _node_id(node: Mapping[str, Any]) -> str | None:
    value = node.get("id", node.get("nodeId", node.get("node_id")))
    if isinstance(value, str) and value.strip():
        return value
    return None


def _deps(node: Mapping[str, Any]) -> list[str]:
    for key in ("dependsOn", "depends_on", "dependencies", "deps"):
        if key in node:
            value = node[key]
            if value is None:
                return []
            if isinstance(value, str):
                return [value]
            return [str(x) for x in value]
    return []


def _conflicts(node: Mapping[str, Any]) -> list[str]:
    for key in ("conflictsWith", "conflicts_with", "conflicts"):
        if key in node:
            value = node[key]
            if value is None:
                return []
            if isinstance(value, str):
                return [value]
            return [str(x) for x in value]
    return []


def _index_nodes(nodes: Iterable[Mapping[str, Any]]) -> tuple[dict[str, Mapping[str, Any]], list[str], list[str]]:
    """Return id->node, duplicate ids, invalid ids (missing)."""
    index: dict[str, Mapping[str, Any]] = {}
    duplicates: list[str] = []
    invalid = 0
    for node in nodes:
        if not isinstance(node, Mapping):
            invalid += 1
            continue
        nid = _node_id(node)
        if nid is None:
            invalid += 1
            continue
        if nid in index:
            duplicates.append(nid)
        else:
            index[nid] = node
    return index, duplicates, ["invalid"] * invalid


class DependencyGuard:
    """Validate dependency graphs and per-operation preconditions."""

    def __init__(self, policy: SecurityPolicy | None = None) -> None:
        self.policy = policy or SecurityPolicy.default()

    def detect_cycles(self, nodes: Iterable[Mapping[str, Any]]) -> list[list[str]]:
        """Return cycles as node-id lists (empty when the graph is acyclic)."""
        index, _dups, _invalid = _index_nodes(nodes)
        state: dict[str, int] = {}
        stack: list[str] = []
        cycles: list[list[str]] = []
        seen_cycles: set[tuple[str, ...]] = set()

        def visit(nid: str) -> None:
            state[nid] = 1
            stack.append(nid)
            for dep in _deps(index[nid]):
                if dep not in index:
                    continue
                if state.get(dep, 0) == 0:
                    visit(dep)
                elif state.get(dep) == 1:
                    try:
                        start = stack.index(dep)
                        cyc = stack[start:] + [dep]
                    except ValueError:
                        cyc = [dep, nid, dep]
                    key = tuple(cyc)
                    if key not in seen_cycles:
                        seen_cycles.add(key)
                        cycles.append(cyc)
            stack.pop()
            state[nid] = 2

        for nid in index:
            if state.get(nid, 0) == 0:
                visit(nid)
        return cycles

    def topological_order(self, nodes: Iterable[Mapping[str, Any]]) -> list[str]:
        """Return a stable topological order (dependency before dependent).

        Raises ValueError when the graph contains a cycle or invalid nodes.
        """
        index, duplicates, invalid = _index_nodes(nodes)
        if duplicates or invalid:
            raise ValueError("dependency graph has duplicate or invalid nodes")
        indeg: dict[str, int] = {nid: 0 for nid in index}
        edges: dict[str, list[str]] = defaultdict(list)
        for nid, node in index.items():
            for dep in _deps(node):
                if dep not in index:
                    raise ValueError("missing dependency: " + dep)
                edges[dep].append(nid)
                indeg[nid] += 1
        order_ids = list(index)
        heap: list[tuple[int, str]] = [(order_ids.index(nid), nid) for nid in index if indeg[nid] == 0]
        heapq.heapify(heap)
        order: list[str] = []
        while heap:
            _pos, nid = heapq.heappop(heap)
            order.append(nid)
            for child in edges.get(nid, []):
                indeg[child] -= 1
                if indeg[child] == 0:
                    heapq.heappush(heap, (order_ids.index(child), child))
        if len(order) != len(index):
            raise ValueError("dependency graph contains a cycle")
        return order

    def dependency_closure(self, nodes: Iterable[Mapping[str, Any]], node_ids: Iterable[str],
                           *, include_self: bool = True) -> set[str]:
        """Return the transitive set of dependencies for the given node ids."""
        index, _dups, _invalid = _index_nodes(nodes)
        result: set[str] = set()
        todo = list(node_ids)
        while todo:
            nid = todo.pop()
            if nid in result:
                continue
            if include_self:
                result.add(nid)
            node = index.get(nid)
            if node is None:
                continue
            for dep in _deps(node):
                if dep not in result:
                    todo.append(dep)
        return result

    def _condition_check(self, condition: Mapping[str, Any], observed_states: Mapping[str, Any] | None) -> tuple[bool, str]:
        """Return (passed, detail) for one precondition descriptor."""
        if not isinstance(condition, Mapping):
            return False, "precondition is not a mapping"
        subject = condition.get("subject", condition.get("resource", condition.get("key")))
        op = str(condition.get("op", condition.get("operator", ""))).lower()

        def actual_value() -> tuple[bool, Any]:
            if isinstance(observed_states, Mapping) and subject in observed_states:
                return True, observed_states[subject]
            if "actual" in condition:
                return True, condition.get("actual")
            return False, None

        found, actual = actual_value()
        expected = condition.get("expected", condition.get("value"))
        if not subject:
            return False, "precondition has no subject/resource"
        if op in ("exists", "present", "exists_true"):
            if not found:
                return False, "precondition state is unverified (missing observed state)"
            return bool(actual), "resource must exist"
        if op in ("absent", "missing", "not_exists"):
            if not found:
                return False, "precondition state is unverified (missing observed state)"
            return (actual is None or actual is False or actual == "" or actual == [] or actual == {}), "resource must be absent"
        if op in ("equals", "eq", "=="):
            if not found:
                return False, "precondition state is unverified (missing observed state)"
            return actual == expected, "observed state must equal expected value"
        if op in ("in", "one_of"):
            if not found:
                return False, "precondition state is unverified (missing observed state)"
            try:
                return actual in expected, "observed state must be one of the expected values"
            except TypeError:
                return False, "precondition expected value is invalid"
        if op in ("not_in", "none_of"):
            if not found:
                return False, "precondition state is unverified (missing observed state)"
            try:
                return actual not in expected, "observed state must not be an expected value"
            except TypeError:
                return False, "precondition expected value is invalid"
        if op in ("success", "completed", "done", "verified"):
            if not found:
                return False, "dependency state is unverified (missing observed state)"
            return str(actual).lower() in ("success", "completed", "succeeded", "done", "verified"), "dependency must be in a success state"
        return False, "unknown precondition operator"

    def check_preconditions(self, conditions: Iterable[Mapping[str, Any]],
                            observed_states: Mapping[str, Any] | None = None) -> GateDecision:
        """Evaluate a list of precondition descriptors against observed state."""
        b = DecisionBuilder(operation="dependency.preconditions")
        for i, condition in enumerate(conditions):
            passed, detail = self._condition_check(condition, observed_states)
            subject = condition.get("subject", condition.get("resource", "?")) if isinstance(condition, Mapping) else "?"
            b.check("precondition[%d]:%s" % (i, subject), passed,
                    code=(codes.PRECONDITION_UNVERIFIED if "unverified" in detail else codes.PRECONDITION_FAILED),
                    detail=detail)
        if not b.checks:
            b.ok("preconditions", "no preconditions supplied")
        return b.build(success_reason="all preconditions passed")

    def check_plan(self, nodes: Iterable[Mapping[str, Any]], *,
                   authorized_ids: Iterable[str] | None = None,
                   completed_ids: Iterable[str] = (),
                   observed_states: Mapping[str, Any] | None = None) -> GateDecision:
        """Validate the whole dependency graph.

        Args:
            nodes: operation nodes with id/dependsOn and optional conflictsWith,
                authorized=false, preconditions.
            authorized_ids: if supplied, any node not in this set is denied.
            completed_ids: ids considered already successful; they satisfy deps.
            observed_states: mapping subject -> actual state for preconditions.
        """
        node_list = [n for n in nodes]
        index, duplicates, invalid = _index_nodes(node_list)
        b = DecisionBuilder(operation="dependency.plan")
        for nid in duplicates:
            b.fail("duplicate:" + nid, codes.DEPENDENCY_DUPLICATE_ID,
                   "duplicate node id in dependency graph: " + nid)
        if invalid:
            b.fail("invalid_nodes", codes.DEPENDENCY_INVALID,
                   "dependency graph contains %d invalid node(s)" % len(invalid))
        if not node_list:
            b.fail("empty_graph", codes.DEPENDENCY_INVALID, "dependency graph is empty")
            return b.build()
        completed = set(str(x) for x in completed_ids)
        authorized = None if authorized_ids is None else set(str(x) for x in authorized_ids)

        for nid, node in index.items():
            if node.get("authorized") is False:
                b.fail("node_authorized:" + nid, codes.NODE_UNAUTHORIZED,
                       "node is explicitly marked unauthorized: " + nid)
            if authorized is not None and nid not in authorized:
                b.fail("node_authorized_set:" + nid, codes.NODE_UNAUTHORIZED,
                       "node id is not in the authorized id set: " + nid)
            for dep in _deps(node):
                if dep not in index and dep not in completed:
                    b.fail("missing:" + nid + "->" + dep, codes.DEPENDENCY_MISSING,
                           "missing dependency %s for node %s" % (dep, nid))
                elif authorized is not None and dep not in authorized and dep not in completed:
                    b.fail("unauthorized:" + nid + "->" + dep, codes.DEPENDENCY_UNAUTHORIZED,
                           "dependency %s of node %s is not authorized" % (dep, nid))
                elif dep in index and index[dep].get("authorized") is False:
                    b.fail("unauthorized_decl:" + nid + "->" + dep, codes.DEPENDENCY_UNAUTHORIZED,
                           "dependency %s of node %s is explicitly unauthorized" % (dep, nid))

        cycles = self.detect_cycles(node_list)
        for cycle in cycles:
            b.fail("cycle:" + "->".join(cycle), codes.DEPENDENCY_CYCLE,
                   "dependency cycle detected: " + " -> ".join(cycle))

        # explicit conflicts within the selected graph
        active = set(index)
        for nid, node in index.items():
            for other in _conflicts(node):
                if other in active:
                    b.fail("conflict:" + "|".join(sorted((nid, other))), codes.DEPENDENCY_CONFLICT,
                           "conflicting operations selected together: %s and %s" % (nid, other))

        # node-level preconditions
        for nid, node in index.items():
            preconditions = node.get("preconditions")
            if preconditions:
                if not isinstance(preconditions, (list, tuple)):
                    b.fail("preconditions_shape:" + nid, codes.PRECONDITION_FAILED,
                           "preconditions must be a list for node " + nid)
                    continue
                for i, condition in enumerate(preconditions):
                    passed, detail = self._condition_check(condition, observed_states)
                    b.check("precondition:%s:%d" % (nid, i), passed,
                            code=(codes.PRECONDITION_UNVERIFIED if "unverified" in detail else codes.PRECONDITION_FAILED),
                            detail=detail)

        # A successful acyclic graph must have a deterministic order.
        order: list[str] = []
        if not cycles and not duplicates and not invalid:
            try:
                order = self.topological_order(node_list)
                b.meta("topological_order", order)
            except ValueError as exc:
                b.fail("topology", codes.DEPENDENCY_INVALID, str(exc))
        if not b.checks:
            b.ok("dependency_plan", "dependency graph is acyclic, complete and authorized")
        else:
            # Attach order even alongside non-graph denials when computable.
            if order:
                b.meta("topological_order", order)
        return b.build(success_reason="dependency graph is acyclic, complete, conflict-free and precondition-ready")

    def check_ready(self, node: Mapping[str, Any], *,
                    nodes: Iterable[Mapping[str, Any]] = (),
                    completed_ids: Iterable[str] = (),
                    observed_states: Mapping[str, Any] | None = None) -> GateDecision:
        """Check one node's direct dependencies and preconditions are ready."""
        all_nodes = [node] + [n for n in nodes if isinstance(n, Mapping)]
        index, _dups, _invalid = _index_nodes(all_nodes)
        b = DecisionBuilder(operation="dependency.ready")
        nid = _node_id(node)
        if nid is None:
            b.fail("node_id", codes.DEPENDENCY_INVALID, "node id is missing")
            return b.build()
        completed = set(str(x) for x in completed_ids)
        for dep in _deps(node):
            if dep not in completed and dep != nid:
                b.fail("dep_not_completed:" + dep, codes.DEPENDENCY_MISSING,
                       "dependency is not in completed_ids: " + dep)
            if dep not in index and dep not in completed:
                b.fail("dep_unknown:" + dep, codes.DEPENDENCY_MISSING,
                       "dependency node is unknown: " + dep)
        if node.get("authorized") is False:
            b.fail("node_authorized", codes.NODE_UNAUTHORIZED, "node is marked unauthorized")
        if node.get("preconditions"):
            for i, condition in enumerate(node.get("preconditions") or []):
                passed, detail = self._condition_check(condition, observed_states)
                b.check("precondition[%d]" % i, passed,
                        code=(codes.PRECONDITION_UNVERIFIED if "unverified" in detail else codes.PRECONDITION_FAILED),
                        detail=detail)
        if not b.checks:
            b.ok("ready", "node dependencies are ready")
        return b.build(success_reason="node dependencies are ready")
