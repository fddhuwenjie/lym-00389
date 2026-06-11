import os
import zlib
import hashlib
import struct


def compute_sha1(obj_type, content):
    header = f"{obj_type} {len(content)}\0".encode()
    store = header + content
    return hashlib.sha1(store).hexdigest()


def write_object(git_dir, obj_type, content):
    sha = compute_sha1(obj_type, content)
    prefix = sha[:2]
    suffix = sha[2:]
    obj_dir = os.path.join(git_dir, "objects", prefix)
    os.makedirs(obj_dir, exist_ok=True)
    obj_path = os.path.join(obj_dir, suffix)
    if not os.path.exists(obj_path):
        header = f"{obj_type} {len(content)}\0".encode()
        store = header + content
        with open(obj_path, "wb") as f:
            f.write(zlib.compress(store))
    return sha


def read_object(git_dir, sha):
    prefix = sha[:2]
    suffix = sha[2:]
    obj_path = os.path.join(git_dir, "objects", prefix, suffix)
    if not os.path.exists(obj_path):
        return None, None
    with open(obj_path, "rb") as f:
        data = zlib.decompress(f.read())
    null_idx = data.index(b"\0")
    header = data[:null_idx].decode()
    content = data[null_idx + 1:]
    parts = header.split()
    obj_type = parts[0]
    return obj_type, content


def create_blob(git_dir, file_content):
    return write_object(git_dir, "blob", file_content)


def create_tree(git_dir, entries):
    tree_lines = []
    for mode, name, sha in sorted(entries, key=lambda e: e[1]):
        tree_lines.append(f"{mode} {name}\0".encode() + bytes.fromhex(sha))
    content = b"".join(tree_lines)
    return write_object(git_dir, "tree", content)


def parse_tree(content):
    entries = []
    i = 0
    while i < len(content):
        space_idx = content.index(b" ", i)
        mode = content[i:space_idx].decode()
        null_idx = content.index(b"\0", space_idx)
        name = content[space_idx + 1:null_idx].decode()
        sha = content[null_idx + 1:null_idx + 21].hex()
        entries.append((mode, name, sha))
        i = null_idx + 21
    return entries


def create_commit(git_dir, tree_sha, parent_shas, author, message, timestamp=None,
                  committer=None, committer_timestamp=None, author_email=None, committer_email=None):
    if timestamp is None:
        import time
        timestamp = int(time.time())
    if committer is None:
        committer = author
    if committer_timestamp is None:
        committer_timestamp = timestamp
    if author_email is None:
        author_email = f"{author}@mygit"
    if committer_email is None:
        committer_email = f"{committer}@mygit"
    lines = []
    lines.append(f"tree {tree_sha}")
    for p in parent_shas:
        lines.append(f"parent {p}")
    lines.append(f"author {author} <{author_email}> {timestamp} +0800")
    lines.append(f"committer {committer} <{committer_email}> {committer_timestamp} +0800")
    lines.append("")
    lines.append(message)
    content = "\n".join(lines).encode()
    return write_object(git_dir, "commit", content)


def parse_commit(content):
    text = content.decode()
    lines = text.split("\n")
    metadata = {}
    metadata["parents"] = []
    message_start = 0
    for i, line in enumerate(lines):
        if line == "":
            message_start = i + 1
            break
        parts = line.split(" ", 1)
        key = parts[0]
        value = parts[1] if len(parts) > 1 else ""
        if key == "parent":
            metadata["parents"].append(value)
        else:
            metadata[key] = value
    message = "\n".join(lines[message_start:]).rstrip("\n")
    metadata["message"] = message
    return metadata


def walk_tree(git_dir, tree_sha, prefix=""):
    result = {}
    obj_type, content = read_object(git_dir, tree_sha)
    if obj_type != "tree":
        return result
    entries = parse_tree(content)
    for mode, name, sha in entries:
        full_path = os.path.join(prefix, name) if prefix else name
        if mode == "040000":
            result.update(walk_tree(git_dir, sha, full_path))
        else:
            result[full_path] = (mode, sha)
    return result


def build_tree_from_index(git_dir, index_entries):
    dir_map = {}
    for path, (mode, sha) in sorted(index_entries.items()):
        parts = path.split(os.sep)
        current = dir_map
        for part in parts[:-1]:
            if part not in current:
                current[part] = {}
            current = current[part]
        current[parts[-1]] = (mode, sha)

    def build_subtree(d):
        entries = []
        for name, value in sorted(d.items()):
            if isinstance(value, dict):
                sub_sha = build_subtree(value)
                entries.append(("040000", name, sub_sha))
            else:
                mode, sha = value
                entries.append((mode, name, sha))
        return create_tree(git_dir, entries)

    return build_subtree(dir_map)
