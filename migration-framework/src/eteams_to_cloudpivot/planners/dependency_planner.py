"""Dependency DAG utilities for migration planning."""
from __future__ import annotations
from collections import defaultdict, deque

def topological_sort(nodes: list[str]|dict, edges: list[dict]|list[tuple]) -> list[str]:
    names=list(nodes) if not isinstance(nodes,dict) else list(nodes.keys())
    graph=defaultdict(set); indeg={n:0 for n in names}
    for e in edges:
        a,b=(e.get("from"),e.get("to")) if isinstance(e,dict) else e
        if isinstance(e,dict): a=e.get("source",a); b=e.get("target",b)
        if a not in indeg or b not in indeg: raise ValueError(f"edge references unknown node: {a}->{b}")
        if b not in graph[a]: graph[a].add(b); indeg[b]+=1
    q=deque(sorted(n for n,d in indeg.items() if d==0)); out=[]
    while q:
        x=q.popleft(); out.append(x)
        for y in sorted(graph[x]):
            indeg[y]-=1
            if indeg[y]==0: q.append(y)
    if len(out)!=len(indeg):
        rem=sorted(n for n,d in indeg.items() if d>0); raise ValueError("dependency cycle: "+", ".join(rem))
    return out

def dependency_closure(dep_map: dict[str,list[str]], start: str) -> list[str]:
    seen=set(); todo=[start]
    while todo:
        x=todo.pop()
        if x in seen: continue
        seen.add(x); todo.extend(dep_map.get(x,[]))
    return topological_sort(list(seen), [(d,x) for x,deps in dep_map.items() for d in deps if d in seen and x in seen])
