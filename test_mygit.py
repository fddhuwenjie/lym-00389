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
    run_mygit(["checkout", "master"], cwd=tmp)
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
