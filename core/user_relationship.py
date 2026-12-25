"""Use the same ID-first lookup for prompts and tutorial readiness."""
def user_relationship(graph, uid, name):
    if uid and graph.get(str(uid)):
        return str(uid), graph[str(uid)]
    if name in graph:
        return name, graph[name]
    return str(uid), None

