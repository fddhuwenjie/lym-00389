from mygitlib.objects import read_object, parse_commit


def get_parents(git_dir, commit_sha):
    obj_type, content = read_object(git_dir, commit_sha)
    if obj_type != "commit" or content is None:
        return []
    meta = parse_commit(content)
    return meta.get("parents", [])


def ancestors(git_dir, commit_sha):
    visited = set()
    stack = [commit_sha]
    while stack:
        sha = stack.pop()
        if sha in visited:
            continue
        visited.add(sha)
        for p in get_parents(git_dir, sha):
            if p not in visited:
                stack.append(p)
    return visited


def depth_map(git_dir, start_sha):
    depths = {start_sha: 0}
    queue = [start_sha]
    while queue:
        current = queue.pop(0)
        current_depth = depths[current]
        for p in get_parents(git_dir, current):
            if p not in depths:
                depths[p] = current_depth + 1
                queue.append(p)
    return depths


def find_lca(git_dir, a_sha, b_sha):
    if a_sha == b_sha:
        return a_sha

    a_ancestors = ancestors(git_dir, a_sha)
    b_ancestors = ancestors(git_dir, b_sha)
    common = a_ancestors & b_ancestors
    if not common:
        return None

    a_depths = depth_map(git_dir, a_sha)
    b_depths = depth_map(git_dir, b_sha)

    best = None
    best_score = float("inf")
    for sha in common:
        score = a_depths.get(sha, float("inf")) + b_depths.get(sha, float("inf"))
        if score < best_score:
            best_score = score
            best = sha
    return best


def is_ancestor(git_dir, ancestor_sha, descendant_sha):
    if ancestor_sha == descendant_sha:
        return True
    visited = set()
    stack = [descendant_sha]
    while stack:
        sha = stack.pop()
        if sha in visited:
            continue
        visited.add(sha)
        for p in get_parents(git_dir, sha):
            if p == ancestor_sha:
                return True
            if p not in visited:
                stack.append(p)
    return False


def get_commit_metadata(git_dir, sha):
    obj_type, content = read_object(git_dir, sha)
    if obj_type != "commit" or content is None:
        return None
    return parse_commit(content)
