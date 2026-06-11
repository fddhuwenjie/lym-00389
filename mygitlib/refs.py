import os


def get_refs_dir(git_dir):
    return os.path.join(git_dir, "refs")


def get_heads_dir(git_dir):
    return os.path.join(get_refs_dir(git_dir), "heads")


def read_ref(git_dir, ref_name):
    ref_path = os.path.join(git_dir, ref_name)
    if not os.path.exists(ref_path):
        return None
    with open(ref_path, "r") as f:
        content = f.read().strip()
    if content.startswith("ref: "):
        return read_ref(git_dir, content[5:])
    return content


def write_ref(git_dir, ref_name, sha):
    ref_path = os.path.join(git_dir, ref_name)
    os.makedirs(os.path.dirname(ref_path), exist_ok=True)
    with open(ref_path, "w") as f:
        f.write(sha + "\n")


def read_head(git_dir):
    head_path = os.path.join(git_dir, "HEAD")
    if not os.path.exists(head_path):
        return None, None
    with open(head_path, "r") as f:
        content = f.read().strip()
    if content.startswith("ref: "):
        return "ref", content[5:]
    return "sha", content


def write_head(git_dir, target):
    head_path = os.path.join(git_dir, "HEAD")
    os.makedirs(os.path.dirname(head_path), exist_ok=True)
    if "/" in target:
        with open(head_path, "w") as f:
            f.write(f"ref: {target}\n")
    else:
        with open(head_path, "w") as f:
            f.write(target + "\n")


def get_current_branch(git_dir):
    kind, target = read_head(git_dir)
    if kind == "ref" and target.startswith("refs/heads/"):
        return target[len("refs/heads/"):]
    return None


def get_head_sha(git_dir):
    kind, target = read_head(git_dir)
    if kind == "ref":
        return read_ref(git_dir, target)
    return target


def set_head_sha(git_dir, sha):
    kind, target = read_head(git_dir)
    if kind == "ref":
        write_ref(git_dir, target, sha)
    else:
        write_head(git_dir, sha)


def list_branches(git_dir):
    heads_dir = get_heads_dir(git_dir)
    if not os.path.exists(heads_dir):
        return []
    branches = []
    for root, dirs, files in os.walk(heads_dir):
        for f in files:
            full = os.path.join(root, f)
            rel = os.path.relpath(full, heads_dir)
            branches.append(rel)
    return sorted(branches)


def create_branch(git_dir, name, sha=None):
    if sha is None:
        sha = get_head_sha(git_dir)
        if sha is None:
            raise Exception("No commits yet, cannot create branch")
    ref_name = f"refs/heads/{name}"
    write_ref(git_dir, ref_name, sha)


def delete_branch(git_dir, name):
    ref_path = os.path.join(git_dir, "refs", "heads", name)
    if os.path.exists(ref_path):
        os.remove(ref_path)
