import os
import shutil

from mygitlib.objects import read_object, walk_tree, parse_commit
from mygitlib.index import read_index
from mygitlib.refs import get_head_sha


def find_git_dir(cwd):
    current = os.path.abspath(cwd)
    while True:
        git_dir = os.path.join(current, ".mygit")
        if os.path.isdir(git_dir):
            return git_dir
        parent = os.path.dirname(current)
        if parent == current:
            return None
        current = parent


def get_repo_root(cwd):
    git_dir = find_git_dir(cwd)
    if git_dir is None:
        return None
    return os.path.dirname(git_dir)


def read_file_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def write_file_bytes(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(content)


def detect_mode(file_path):
    import stat
    st = os.stat(file_path)
    if stat.S_ISLNK(st.st_mode):
        return "120000"
    elif st.st_mode & stat.S_IXUSR:
        return "100755"
    return "100644"


def get_working_tree(repo_root, include_mygit=False):
    result = {}
    for root, dirs, files in os.walk(repo_root):
        dirs[:] = [d for d in dirs if d != ".mygit" and not d.startswith(".")]
        for f in files:
            if f.startswith("."):
                continue
            full = os.path.join(root, f)
            rel = os.path.relpath(full, repo_root)
            if rel.startswith(".mygit"):
                continue
            try:
                mode = detect_mode(full)
                content = read_file_bytes(full)
                result[rel] = (mode, content)
            except (IOError, OSError):
                continue
    return result


def checkout_tree(git_dir, tree_sha, repo_root):
    files = walk_tree(git_dir, tree_sha)
    existing_tracked = set()
    for root, dirs, dirfiles in os.walk(repo_root):
        dirs[:] = [d for d in dirs if d != ".mygit" and not d.startswith(".")]
        for f in dirfiles:
            if f.startswith("."):
                continue
            full = os.path.join(root, f)
            rel = os.path.relpath(full, repo_root)
            if not rel.startswith(".mygit"):
                existing_tracked.add(rel)
    new_files = set(files.keys())
    for path, (mode, sha) in files.items():
        full = os.path.join(repo_root, path)
        obj_type, content = read_object(git_dir, sha)
        write_file_bytes(full, content)
        if mode == "100755":
            import stat
            try:
                os.chmod(full, os.stat(full).st_mode | stat.S_IEXEC)
            except OSError:
                pass
    for old in existing_tracked - new_files:
        full = os.path.join(repo_root, old)
        if os.path.exists(full):
            os.remove(full)


def is_dirty(repo_root, git_dir):
    index_entries = read_index(git_dir)
    for path, (mode, sha) in index_entries.items():
        full = os.path.join(repo_root, path)
        if not os.path.exists(full):
            return True
        try:
            from mygitlib.objects import compute_sha1
            content = read_file_bytes(full)
            file_sha = compute_sha1("blob", content)
            file_mode = detect_mode(full)
            if file_sha != sha or file_mode != mode:
                return True
        except (IOError, OSError):
            return True
    working = get_working_tree(repo_root)
    for path in working:
        if path not in index_entries:
            return True
    head_sha = get_head_sha(git_dir)
    if head_sha is not None:
        from mygitlib.objects import read_object, parse_commit, walk_tree
        _, commit_content = read_object(git_dir, head_sha)
        if commit_content is not None:
            meta = parse_commit(commit_content)
            head_tree_sha = meta["tree"]
            head_files = walk_tree(git_dir, head_tree_sha)
            if set(head_files.keys()) != set(index_entries.keys()):
                return True
            for path, (h_mode, h_sha) in head_files.items():
                if path not in index_entries:
                    return True
                i_mode, i_sha = index_entries[path]
                if h_mode != i_mode or h_sha != i_sha:
                    return True
    else:
        if index_entries:
            return True
    return False


def get_head_tree(git_dir):
    head_sha = get_head_sha(git_dir)
    if head_sha is None:
        return {}
    _, commit_content = read_object(git_dir, head_sha)
    if commit_content is None:
        return {}
    meta = parse_commit(commit_content)
    return walk_tree(git_dir, meta["tree"])
