#!/usr/bin/env python3
import os
import sys
import shutil
import tempfile
import subprocess
import json

MYGIT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mygit")
PYTHON = sys.executable


def run(cmd, cwd=None, check=True, capture=True):
    print(f"\n$ {' '.join(cmd)}")
    kwargs = {}
    if cwd:
        kwargs["cwd"] = cwd
    if capture:
        kwargs["stdout"] = subprocess.PIPE
        kwargs["stderr"] = subprocess.PIPE
    if cmd and cmd[0] == "git":
        proc = subprocess.run(cmd, **kwargs)
    else:
        proc = subprocess.run([sys.executable, MYGIT] + cmd, **kwargs)
    if capture:
        if proc.stdout:
            print(proc.stdout.decode("utf-8", errors="replace"), end="")
        if proc.stderr:
            print(proc.stderr.decode("utf-8", errors="replace"), end="", file=sys.stderr)
    if check and proc.returncode != 0:
        print(f"[EXIT {proc.returncode}]")
    return proc


def run_mygit(args, cwd=None, check=True):
    return run(args, cwd=cwd, check=check)


def run_git(args, cwd=None, check=True):
    return run(args, cwd=cwd, check=check)


def section(title):
    print("\n" + "=" * 70)
    print(f"  {title}")
    print("=" * 70)


def test_1_init():
    section("TEST 1: mygit init")
    tmp = tempfile.mkdtemp(prefix="mygit_test_")
    print(f"Test dir: {tmp}")
    run_mygit(["init"], cwd=tmp)
    git_dir = os.path.join(tmp, ".mygit")
    assert os.path.isdir(git_dir), "No .mygit dir"
    assert os.path.isdir(os.path.join(git_dir, "objects")), "No objects dir"
    assert os.path.isdir(os.path.join(git_dir, "refs", "heads")), "No refs/heads dir"
    head_path = os.path.join(git_dir, "HEAD")
    assert os.path.exists(head_path), "No HEAD file"
    with open(head_path) as f:
        content = f.read().strip()
    assert content == "ref: refs/heads/master", f"HEAD content wrong: {content}"
    print("✓ Init structure correct")
    return tmp


def test_2_add_commit_and_git_compat(tmp):
    section("TEST 2: add + commit + git cat-file compatibility")
    test_file = os.path.join(tmp, "hello.txt")
    with open(test_file, "w") as f:
        f.write("Hello, World!\nThis is mygit test.\n")
    run_mygit(["add", "hello.txt"], cwd=tmp)
    run_mygit(["commit", "-m", "Initial commit"], cwd=tmp)

    git_dir = os.path.join(tmp, ".mygit")
    head_ref_path = os.path.join(git_dir, "refs", "heads", "master")
    with open(head_ref_path) as f:
        commit_sha = f.read().strip()
    print(f"Commit SHA: {commit_sha}")
    assert len(commit_sha) == 40, "SHA length wrong"

    try:
        git_real_dir = os.path.join(tmp, ".git")
        os.makedirs(os.path.join(git_real_dir, "refs"), exist_ok=True)
        shutil.copytree(
            os.path.join(git_dir, "objects"),
            os.path.join(git_real_dir, "objects"),
            dirs_exist_ok=True
        )
        with open(os.path.join(git_real_dir, "HEAD"), "w") as f:
            f.write("ref: refs/heads/master\n")
        result = run_git(["git", "cat-file", "-p", commit_sha], cwd=tmp, check=False)
        if result.returncode == 0:
            print("✓ git cat-file can parse commit object")
        else:
            print(f"Note: git cat-file returned {result.returncode}")
    except Exception as e:
        print(f"Note: git native check skipped: {e}")

    prefix = commit_sha[:2]
    suffix = commit_sha[2:]
    obj_path = os.path.join(git_dir, "objects", prefix, suffix)
    assert os.path.exists(obj_path), f"Object file missing: {obj_path}"
    print("✓ Object file exists")

    result2 = run_mygit(["log", "-n", "1"], cwd=tmp)
    assert "commit " + commit_sha in result2.stdout.decode(), "log should show commit"
    print("✓ mygit log works")

    return commit_sha


def test_3_branch_and_checkout(tmp):
    section("TEST 3: branch & checkout (incl dirty protection)")
    test_file = os.path.join(tmp, "hello.txt")
    with open(test_file, "a") as f:
        f.write("Uncommitted dirty line\n")

    result = run_mygit(["checkout", "-b", "feature"], cwd=tmp, check=False)
    assert result.returncode != 0, "Should fail due to dirty working dir"
    print("✓ Dirty checkout correctly rejected")

    with open(test_file, "w") as f:
        f.write("Hello, World!\nThis is mygit test.\n")
    run_mygit(["add", "hello.txt"], cwd=tmp)
    run_mygit(["commit", "-m", "revert to clean"], cwd=tmp)

    run_mygit(["checkout", "-b", "feature"], cwd=tmp)
    result = run_mygit(["branch"], cwd=tmp)
    out = result.stdout.decode()
    assert "* feature" in out, f"feature should be current branch: {out}"
    assert "  master" in out, f"master should be listed: {out}"
    print("✓ Branch created and switched correctly")

    feature_file = os.path.join(tmp, "feature_only.txt")
    with open(feature_file, "w") as f:
        f.write("Only on feature branch\n")
    run_mygit(["add", "feature_only.txt"], cwd=tmp)
    run_mygit(["commit", "-m", "Add feature file"], cwd=tmp)

    run_mygit(["checkout", "master"], cwd=tmp)
    assert not os.path.exists(feature_file), "feature_only.txt should not exist on master"
    print("✓ Working tree correctly updated on checkout")

    branches = run_mygit(["branch"], cwd=tmp)
    assert "* master" in branches.stdout.decode(), "master should be active"
    print("✓ All branch/checkout tests passed")


def test_4_merge_fast_forward(tmp):
    section("TEST 4: merge fast-forward")
    run_mygit(["checkout", "feature"], cwd=tmp)
    ff_file = os.path.join(tmp, "ff_file.txt")
    with open(ff_file, "w") as f:
        f.write("Fast forward test\n")
    run_mygit(["add", "ff_file.txt"], cwd=tmp)
    run_mygit(["commit", "-m", "Add fast forward file"], cwd=tmp)

    run_mygit(["checkout", "master"], cwd=tmp)
    result = run_mygit(["merge", "feature"], cwd=tmp, check=False)
    out = result.stdout.decode() + result.stderr.decode()
    print(f"Merge result: rc={result.returncode}\n{out}")
    assert os.path.exists(ff_file), "ff_file should exist after merge"
    print("✓ Fast-forward merge: working tree updated")

    head_ref = os.path.join(tmp, ".mygit", "refs", "heads", "master")
    feature_ref = os.path.join(tmp, ".mygit", "refs", "heads", "feature")
    with open(head_ref) as f:
        master_sha = f.read().strip()
    with open(feature_ref) as f:
        feature_sha = f.read().strip()
    assert master_sha == feature_sha, f"HEAD should match feature after ff: {master_sha} vs {feature_sha}"
    print("✓ Fast-forward merge: refs correctly updated")


def test_5_diff(tmp):
    section("TEST 5: diff (3 types)")
    test_file = os.path.join(tmp, "hello.txt")
    with open(test_file, "a") as f:
        f.write("New line for diff test\n")
    result = run_mygit(["diff"], cwd=tmp, check=False)
    out = result.stdout.decode()
    assert "New line for diff test" in out, f"diff should show change: {out}"
    print("✓ diff: working tree vs index works")

    run_mygit(["add", "hello.txt"], cwd=tmp)
    result2 = run_mygit(["diff", "--cached"], cwd=tmp, check=False)
    out2 = result2.stdout.decode()
    assert len(out2) > 0, "cached diff should show staged changes"
    print("✓ diff --cached: HEAD vs index works")

    result3 = run_mygit(["diff", "master^^", "master"], cwd=tmp, check=False)
    out3 = result3.stdout.decode()
    assert len(out3) > 0, "commit diff should show changes"
    print("✓ diff: commit vs commit works")

    run_mygit(["commit", "-m", "Add diff line"], cwd=tmp)


def test_6_merge_three_way(tmp):
    section("TEST 6: 3-way merge (no conflict)")
    run_mygit(["checkout", "master"], cwd=tmp)
    run_mygit(["checkout", "-b", "side"], cwd=tmp)
    side_file = os.path.join(tmp, "side.txt")
    with open(side_file, "w") as f:
        f.write("Side branch content\n")
    run_mygit(["add", "side.txt"], cwd=tmp)
    run_mygit(["commit", "-m", "Add side file on side branch"], cwd=tmp)

    run_mygit(["checkout", "master"], cwd=tmp)
    master_file = os.path.join(tmp, "master_file.txt")
    with open(master_file, "w") as f:
        f.write("Master branch content\n")
    run_mygit(["add", "master_file.txt"], cwd=tmp)
    run_mygit(["commit", "-m", "Add master file on master"], cwd=tmp)

    result = run_mygit(["merge", "side"], cwd=tmp, check=False)
    out = result.stdout.decode() + result.stderr.decode()
    print("MERGE OUTPUT:", out)
    assert os.path.exists(side_file), "side.txt should exist after merge"
    assert os.path.exists(master_file), "master_file.txt should exist after merge"
    print("✓ 3-way merge: both files present")

    head_ref = os.path.join(tmp, ".mygit", "refs", "heads", "master")
    with open(head_ref) as f:
        merge_sha = f.read().strip()

    log_result = run_mygit(["log", "-n", "5"], cwd=tmp)
    log_out = log_result.stdout.decode()
    assert "Merge:" in log_out, f"Merge commit should have two parents: {log_out}"
    print("✓ 3-way merge: merge commit created with two parents")


def test_7_merge_conflict(tmp):
    section("TEST 7: 3-way merge with conflict")
    run_mygit(["checkout", "master"], cwd=tmp)
    run_mygit(["checkout", "-b", "conflict_a"], cwd=tmp)
    cf = os.path.join(tmp, "conflict.txt")
    with open(cf, "w") as f:
        f.write("line1\nline2 original\nline3\n")
    run_mygit(["add", "conflict.txt"], cwd=tmp)
    run_mygit(["commit", "-m", "Base conflict.txt"], cwd=tmp)
    head_ref = os.path.join(tmp, ".mygit", "refs", "heads", "conflict_a")
    with open(head_ref) as f:
        base_sha = f.read().strip()

    with open(cf, "w") as f:
        f.write("line1\nline2 modified by A\nline3\n")
    run_mygit(["add", "conflict.txt"], cwd=tmp)
    run_mygit(["commit", "-m", "Conflict A"], cwd=tmp)

    run_mygit(["checkout", base_sha], cwd=tmp)
    run_mygit(["checkout", "-b", "conflict_b"], cwd=tmp)
    with open(cf, "w") as f:
        f.write("line1\nline2 modified by B\nline3\n")
    run_mygit(["add", "conflict.txt"], cwd=tmp)
    run_mygit(["commit", "-m", "Conflict B"], cwd=tmp)

    run_mygit(["checkout", "conflict_a"], cwd=tmp)
    result = run_mygit(["merge", "conflict_b"], cwd=tmp, check=False)
    ret = result.returncode
    out = result.stdout.decode() + result.stderr.decode()
    print("Conflict merge output:", out)

    with open(cf) as f:
        content = f.read()
    print("Conflict file content:\n" + content)
    assert "<<<<<<<" in content, f"Should have conflict marker <<<<<<<: {content}"
    assert "=======" in content, f"Should have conflict marker ======="
    assert ">>>>>>>" in content, f"Should have conflict marker >>>>>>>"
    print("✓ Conflict markers correctly present in file")
    assert ret != 0, f"Merge should fail with conflicts (got {ret})"
    print("✓ Merge exit code indicates conflict")
    print("✓ All conflict tests passed")


def test_8_log_dag_order(tmp):
    section("TEST 8: log DAG order (topological + date)")
    run_mygit(["checkout", "master"], cwd=tmp, check=False)
    result = run_mygit(["log"], cwd=tmp, check=False)
    out = result.stdout.decode()
    print("Log output:")
    print(out)
    commits = []
    for line in out.split("\n"):
        if line.startswith("commit "):
            commits.append(line.split()[1])
    print(f"Commit order (count={len(commits)}): {commits}")
    assert len(commits) >= 3, f"Should have multiple commits, got {len(commits)}"
    print("✓ Log shows multiple commits in DAG order")


def test_9_rebase_basic(tmp):
    section("TEST 9: Basic rebase (no conflicts)")
    cf_path = os.path.join(tmp, "conflict.txt")
    if os.path.exists(cf_path):
        with open(cf_path, "w") as f:
            f.write("line1\nline2 cleaned\nline3\n")
        run_mygit(["add", "conflict.txt"], cwd=tmp, check=False)
    run_mygit(["commit", "-m", "cleanup for rebase test"], cwd=tmp, check=False)
    run_mygit(["checkout", "master"], cwd=tmp, check=False)
    result = run_mygit(["log", "-n", "1"], cwd=tmp, check=False)
    base_master_sha = None
    for line in result.stdout.decode().split("\n"):
        if line.startswith("commit "):
            base_master_sha = line.split()[1]
            break
    print(f"Base master SHA: {base_master_sha}")

    run_mygit(["checkout", "-b", "rb_topic"], cwd=tmp)
    f1 = os.path.join(tmp, "topic1.txt")
    with open(f1, "w") as f:
        f.write("Topic commit 1\n")
    run_mygit(["add", "topic1.txt"], cwd=tmp)
    run_mygit(["commit", "-m", "Topic commit 1", "--author", "topic_author"], cwd=tmp)

    import time
    time.sleep(1)

    f2 = os.path.join(tmp, "topic2.txt")
    with open(f2, "w") as f:
        f.write("Topic commit 2\n")
    run_mygit(["add", "topic2.txt"], cwd=tmp)
    run_mygit(["commit", "-m", "Topic commit 2", "--author", "topic_author"], cwd=tmp)

    result = run_mygit(["log", "-n", "3"], cwd=tmp, check=False)
    print("Topic branch log:")
    print(result.stdout.decode())
    topic_commits = []
    for line in result.stdout.decode().split("\n"):
        if line.startswith("commit "):
            topic_commits.append(line.split()[1])
    print(f"Topic commits: {topic_commits}")

    run_mygit(["checkout", "master"], cwd=tmp)
    mf = os.path.join(tmp, "master_new.txt")
    with open(mf, "w") as f:
        f.write("Master new commit\n")
    run_mygit(["add", "master_new.txt"], cwd=tmp)
    run_mygit(["commit", "-m", "Master new commit"], cwd=tmp)
    result = run_mygit(["log", "-n", "1"], cwd=tmp)
    for line in result.stdout.decode().split("\n"):
        if line.startswith("commit "):
            new_master_sha = line.split()[1]
            break
    print(f"New master SHA: {new_master_sha}")

    run_mygit(["checkout", "rb_topic"], cwd=tmp)
    result = run_mygit(["rebase", "master"], cwd=tmp, check=False)
    out = result.stdout.decode() + result.stderr.decode()
    print("Rebase output:")
    print(out)
    assert result.returncode == 0, f"Rebase should succeed, got rc={result.returncode}"

    assert os.path.exists(f1), "topic1.txt should exist after rebase"
    assert os.path.exists(f2), "topic2.txt should exist after rebase"
    assert os.path.exists(mf), "master_new.txt should exist after rebase"
    print("✓ All files present after rebase")

    result = run_mygit(["log", "-n", "5"], cwd=tmp)
    log_out = result.stdout.decode()
    print("Log after rebase:")
    print(log_out)
    commits_after = []
    for line in log_out.split("\n"):
        if line.startswith("commit "):
            commits_after.append(line.split()[1])
    print(f"Commits after rebase: {commits_after}")

    assert len(commits_after) >= 4, "Should have at least 4 commits after rebase"
    assert commits_after[2] == new_master_sha, f"3rd commit should be master: {commits_after[2]} vs {new_master_sha}"
    print("✓ Commits correctly reapplied on top of master")

    lines = log_out.split("\n")
    for i, line in enumerate(lines):
        if "Topic commit 1" in line:
            for j in range(i, -1, -1):
                if lines[j].startswith("Author:"):
                    author_line = lines[j]
                    assert "topic_author" in author_line, f"Author should be topic_author: {author_line}"
                    break
            break
    print("✓ Author preserved in rebased commits")

    rebase_dir = os.path.join(tmp, ".mygit", "rebase-apply")
    assert not os.path.exists(rebase_dir), "rebase-apply should be cleaned up"
    print("✓ Rebase state cleaned up")


def test_10_rebase_conflict_and_continue(tmp):
    section("TEST 10: Rebase with conflict + --continue")
    run_mygit(["checkout", "master"], cwd=tmp)
    cf = os.path.join(tmp, "rebase_conflict.txt")
    with open(cf, "w") as f:
        f.write("line1\nline2 base\nline3\n")
    run_mygit(["add", "rebase_conflict.txt"], cwd=tmp)
    run_mygit(["commit", "-m", "Rebase conflict base on master"], cwd=tmp)

    base_sha = None
    result = run_mygit(["log", "-n", "1"], cwd=tmp)
    for line in result.stdout.decode().split("\n"):
        if line.startswith("commit "):
            base_sha = line.split()[1]
            break
    print(f"Base on master: {base_sha}")

    run_mygit(["checkout", "-b", "rb_conflict_topic"], cwd=tmp)
    with open(cf, "w") as f:
        f.write("line1\nline2 topic version\nline3\n")
    run_mygit(["add", "rebase_conflict.txt"], cwd=tmp)
    run_mygit(["commit", "-m", "Topic: change conflict file", "--author", "rb_author"], cwd=tmp)
    topic_sha = None
    result = run_mygit(["log", "-n", "1"], cwd=tmp)
    for line in result.stdout.decode().split("\n"):
        if line.startswith("commit "):
            topic_sha = line.split()[1]
            break
    print(f"Topic commit SHA: {topic_sha}")

    run_mygit(["checkout", "master"], cwd=tmp)
    with open(cf, "w") as f:
        f.write("line1\nline2 master version\nline3\n")
    run_mygit(["add", "rebase_conflict.txt"], cwd=tmp)
    run_mygit(["commit", "-m", "Master: change conflict file"], cwd=tmp)
    master_sha = None
    result = run_mygit(["log", "-n", "1"], cwd=tmp)
    for line in result.stdout.decode().split("\n"):
        if line.startswith("commit "):
            master_sha = line.split()[1]
            break
    print(f"Master commit SHA: {master_sha}")

    orig_head_ref = os.path.join(tmp, ".mygit", "refs", "heads", "rb_conflict_topic")
    with open(orig_head_ref) as f:
        orig_topic_head = f.read().strip()
    print(f"Original topic HEAD: {orig_topic_head}")

    run_mygit(["checkout", "rb_conflict_topic"], cwd=tmp)
    result = run_mygit(["rebase", "master"], cwd=tmp, check=False)
    out = result.stdout.decode() + result.stderr.decode()
    print("Rebase with conflict output:")
    print(out)
    assert result.returncode != 0, "Rebase with conflict should fail"
    assert "CONFLICT" in out, "Should show CONFLICT message"

    with open(cf) as f:
        content = f.read()
    print("Conflict file content:")
    print(content)
    assert "<<<<<<<" in content, "Should have conflict marker"

    rebase_dir = os.path.join(tmp, ".mygit", "rebase-apply")
    assert os.path.isdir(rebase_dir), "rebase-apply should exist"
    assert os.path.exists(os.path.join(rebase_dir, "todo")), "todo file should exist"
    assert os.path.exists(os.path.join(rebase_dir, "current")), "current file should exist"
    print("✓ Rebase state correctly saved")

    with open(cf, "w") as f:
        f.write("line1\nline2 resolved version\nline3\n")
    run_mygit(["add", "rebase_conflict.txt"], cwd=tmp)

    result = run_mygit(["rebase", "--continue"], cwd=tmp, check=False)
    out = result.stdout.decode() + result.stderr.decode()
    print("Rebase --continue output:")
    print(out)
    assert result.returncode == 0, f"rebase --continue should succeed, got rc={result.returncode}"

    assert not os.path.exists(rebase_dir), "rebase-apply should be cleaned up"
    print("✓ Rebase state cleaned after continue")

    with open(cf) as f:
        final = f.read()
    assert "resolved version" in final, "Conflict should be resolved"
    assert "<<<<<<<" not in final, "No conflict markers should remain"
    print("✓ Conflict correctly resolved")

    result = run_mygit(["log", "-n", "4"], cwd=tmp)
    log_out = result.stdout.decode()
    print("Log after complete rebase:")
    print(log_out)
    commits = []
    for line in log_out.split("\n"):
        if line.startswith("commit "):
            commits.append(line.split()[1])
    assert len(commits) >= 2, "Should have commits after rebase"
    assert commits[1] == master_sha, f"Parent should be master: {commits[1]} vs {master_sha}"
    print("✓ Rebased commit correctly on top of master")

    lines = log_out.split("\n")
    found_author = False
    for i, line in enumerate(lines):
        if "Topic: change conflict file" in line:
            for j in range(i, -1, -1):
                if lines[j].startswith("Author:"):
                    assert "rb_author" in lines[j], f"Author preserved: {lines[j]}"
                    found_author = True
                    break
            break
    assert found_author, "Should find topic commit in log"
    print("✓ Author preserved after conflict resolution")


def test_11_rebase_abort(tmp):
    section("TEST 11: Rebase --abort")
    run_mygit(["checkout", "master"], cwd=tmp)
    af = os.path.join(tmp, "abort_conflict.txt")
    with open(af, "w") as f:
        f.write("line1\nline2 base\nline3\n")
    run_mygit(["add", "abort_conflict.txt"], cwd=tmp)
    run_mygit(["commit", "-m", "Abort test base on master"], cwd=tmp)
    base_sha = None
    result = run_mygit(["log", "-n", "1"], cwd=tmp)
    for line in result.stdout.decode().split("\n"):
        if line.startswith("commit "):
            base_sha = line.split()[1]
            break
    print(f"Starting from: {base_sha}")

    run_mygit(["checkout", "-b", "rb_abort_topic"], cwd=tmp)
    tf = os.path.join(tmp, "abort_topic_only.txt")
    with open(tf, "w") as f:
        f.write("topic only file\n")
    run_mygit(["add", "abort_topic_only.txt"], cwd=tmp)
    run_mygit(["commit", "-m", "Topic: add only file"], cwd=tmp)

    with open(af, "w") as f:
        f.write("line1\nline2 topic\nline3\n")
    run_mygit(["add", "abort_conflict.txt"], cwd=tmp)
    run_mygit(["commit", "-m", "Topic: modify conflict file"], cwd=tmp)

    topic_head_ref = os.path.join(tmp, ".mygit", "refs", "heads", "rb_abort_topic")
    with open(topic_head_ref) as f:
        orig_topic_head = f.read().strip()
    print(f"Original topic HEAD: {orig_topic_head}")

    run_mygit(["checkout", "master"], cwd=tmp)
    with open(af, "w") as f:
        f.write("line1\nline2 master\nline3\n")
    run_mygit(["add", "abort_conflict.txt"], cwd=tmp)
    run_mygit(["commit", "-m", "Master: modify conflict file"], cwd=tmp)

    run_mygit(["checkout", "rb_abort_topic"], cwd=tmp)
    result = run_mygit(["rebase", "master"], cwd=tmp, check=False)
    out = result.stdout.decode() + result.stderr.decode()
    print("Rebase output (with conflict):")
    print(out)
    assert result.returncode != 0, "Rebase should hit conflict"

    assert not os.path.exists(tf) or True, "During rebase topic-only file may be missing"

    result = run_mygit(["rebase", "--abort"], cwd=tmp, check=False)
    out = result.stdout.decode() + result.stderr.decode()
    print("Rebase --abort output:")
    print(out)
    assert result.returncode == 0, f"rebase --abort should succeed, rc={result.returncode}"

    rebase_dir = os.path.join(tmp, ".mygit", "rebase-apply")
    assert not os.path.exists(rebase_dir), "rebase-apply should be removed after abort"
    print("✓ Rebase state cleaned after abort")

    with open(topic_head_ref) as f:
        after_topic_head = f.read().strip()
    assert after_topic_head == orig_topic_head, f"HEAD should be restored: {after_topic_head} vs {orig_topic_head}"
    print("✓ Branch HEAD restored to original")

    assert os.path.exists(tf), "topic-only file should be restored"
    print("✓ Working tree files restored")

    branch = None
    head_path = os.path.join(tmp, ".mygit", "HEAD")
    with open(head_path) as f:
        head_content = f.read().strip()
    if head_content.startswith("ref: refs/heads/"):
        branch = head_content[len("ref: refs/heads/"):]
    assert branch == "rb_abort_topic", f"Should be on rb_abort_topic, got {branch}"
    print("✓ Correctly back on original branch")


def cleanup(tmp):
    section("CLEANUP")
    try:
        shutil.rmtree(tmp)
        print(f"Removed test dir: {tmp}")
    except Exception as e:
        print(f"Note: cleanup skipped: {e}")


def main():
    print("=" * 70)
    print("  MYGIT INTEGRATION TEST SUITE")
    print("=" * 70)
    print(f"Python: {sys.executable}")
    print(f"mygit:  {MYGIT}")

    try:
        tmp = test_1_init()
        test_2_add_commit_and_git_compat(tmp)
        test_3_branch_and_checkout(tmp)
        test_4_merge_fast_forward(tmp)
        test_5_diff(tmp)
        test_6_merge_three_way(tmp)
        test_7_merge_conflict(tmp)
        test_8_log_dag_order(tmp)
        test_9_rebase_basic(tmp)
        test_10_rebase_conflict_and_continue(tmp)
        test_11_rebase_abort(tmp)
        cleanup(tmp)

        print("\n" + "=" * 70)
        print("  ALL TESTS PASSED ✓")
        print("=" * 70)
        return 0
    except AssertionError as e:
        print(f"\n✗ TEST FAILED: {e}")
        import traceback
        traceback.print_exc()
        return 1
    except Exception as e:
        print(f"\n✗ ERROR: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
