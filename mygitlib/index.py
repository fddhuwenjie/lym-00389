import os
import struct


INDEX_VERSION = 1
INDEX_MAGIC = b"MYGI"


def read_index(git_dir):
    index_path = os.path.join(git_dir, "index")
    if not os.path.exists(index_path):
        return {}
    entries = {}
    with open(index_path, "rb") as f:
        magic = f.read(4)
        if magic != INDEX_MAGIC:
            return {}
        version = struct.unpack(">I", f.read(4))[0]
        count = struct.unpack(">I", f.read(4))[0]
        for _ in range(count):
            mode_len = struct.unpack(">I", f.read(4))[0]
            mode = f.read(mode_len).decode()
            path_len = struct.unpack(">I", f.read(4))[0]
            path = f.read(path_len).decode()
            sha = f.read(20).hex()
            entries[path] = (mode, sha)
    return entries


def write_index(git_dir, entries):
    index_path = os.path.join(git_dir, "index")
    with open(index_path, "wb") as f:
        f.write(INDEX_MAGIC)
        f.write(struct.pack(">I", INDEX_VERSION))
        f.write(struct.pack(">I", len(entries)))
        for path in sorted(entries.keys()):
            mode, sha = entries[path]
            mode_b = mode.encode()
            f.write(struct.pack(">I", len(mode_b)))
            f.write(mode_b)
            path_b = path.encode()
            f.write(struct.pack(">I", len(path_b)))
            f.write(path_b)
            f.write(bytes.fromhex(sha))


def add_to_index(git_dir, path, mode, sha):
    entries = read_index(git_dir)
    entries[path] = (mode, sha)
    write_index(git_dir, entries)


def remove_from_index(git_dir, path):
    entries = read_index(git_dir)
    if path in entries:
        del entries[path]
        write_index(git_dir, entries)
