import difflib


def diff_lines(a_lines, b_lines, a_name="a", b_name="b"):
    diff = list(difflib.unified_diff(
        a_lines, b_lines,
        fromfile=a_name, tofile=b_name,
        lineterm=""
    ))
    return diff


def compute_diff(text_a, text_b, a_name="a", b_name="b"):
    a_lines = text_a.splitlines(keepends=True) if text_a else []
    b_lines = text_b.splitlines(keepends=True) if text_b else []
    a_stripped = [l.rstrip("\n") for l in a_lines]
    b_stripped = [l.rstrip("\n") for l in b_lines]
    return diff_lines(a_stripped, b_stripped, a_name, b_name)


def lcs_table(a, b):
    n, m = len(a), len(b)
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            if a[i - 1] == b[j - 1]:
                dp[i][j] = dp[i - 1][j - 1] + 1
            else:
                dp[i][j] = max(dp[i - 1][j], dp[i][j - 1])
    return dp


def lcs_backtrack(dp, a, b, i, j):
    if i == 0 or j == 0:
        return []
    if a[i - 1] == b[j - 1]:
        return lcs_backtrack(dp, a, b, i - 1, j - 1) + [("equal", a[i - 1])]
    if dp[i - 1][j] > dp[i][j - 1]:
        return lcs_backtrack(dp, a, b, i - 1, j) + [("delete", a[i - 1])]
    return lcs_backtrack(dp, a, b, i, j - 1) + [("insert", b[j - 1])]


def diff_ops(a_lines, b_lines):
    dp = lcs_table(a_lines, b_lines)
    ops = lcs_backtrack(dp, a_lines, b_lines, len(a_lines), len(b_lines))
    merged = []
    i = 0
    while i < len(ops):
        op, val = ops[i]
        if op == "equal":
            merged.append(("equal", [val]))
            i += 1
        elif op in ("insert", "delete"):
            inserts = []
            deletes = []
            while i < len(ops) and ops[i][0] in ("insert", "delete"):
                cur_op, cur_val = ops[i]
                if cur_op == "insert":
                    inserts.append(cur_val)
                else:
                    deletes.append(cur_val)
                i += 1
            merged.append(("change", deletes, inserts))
        else:
            i += 1
    return merged


def three_way_merge(base_text, our_text, their_text,
                    our_name="HEAD", their_name="MERGE"):
    base_lines = base_text.splitlines() if base_text else []
    our_lines = our_text.splitlines() if our_text else []
    their_lines = their_text.splitlines() if their_text else []

    base_set = {}
    for i, line in enumerate(base_lines):
        base_set.setdefault(line, []).append(i)

    ops_ours = diff_ops(base_lines, our_lines)
    ops_theirs = diff_ops(base_lines, their_lines)

    from collections import deque
    base_to_ours = {}
    oi = 0
    bi = 0
    for op_tup in ops_ours:
        if op_tup[0] == "equal":
            for _ in op_tup[1]:
                base_to_ours[bi] = oi
                bi += 1
                oi += 1
        elif op_tup[0] == "change":
            del_lines, ins_lines = op_tup[1], op_tup[2]
            bi += len(del_lines)
            oi += len(ins_lines)

    base_to_theirs = {}
    ti = 0
    bi = 0
    for op_tup in ops_theirs:
        if op_tup[0] == "equal":
            for _ in op_tup[1]:
                base_to_theirs[bi] = ti
                bi += 1
                ti += 1
        elif op_tup[0] == "change":
            del_lines, ins_lines = op_tup[1], op_tup[2]
            bi += len(del_lines)
            ti += len(ins_lines)

    merged = []
    has_conflict = False

    oi2 = 0
    ti2 = 0
    bi2 = 0

    def flush_equal(count):
        nonlocal oi2, ti2, bi2, merged
        for _ in range(count):
            merged.append(("line", our_lines[oi2]))
            oi2 += 1
            ti2 += 1
            bi2 += 1

    iop = 0
    jop = 0
    while iop < len(ops_ours) and jop < len(ops_theirs):
        op1 = ops_ours[iop]
        op2 = ops_theirs[jop]

        if op1[0] == "equal" and op2[0] == "equal":
            common = min(len(op1[1]), len(op2[1]))
            flush_equal(common)
            if len(op1[1]) == common:
                iop += 1
            else:
                ops_ours[iop] = ("equal", op1[1][common:])
            if len(op2[1]) == common:
                jop += 1
            else:
                ops_theirs[jop] = ("equal", op2[1][common:])
            continue

        if op1[0] == "equal":
            if op2[0] == "change":
                del_lines, ins_lines = op2[1], op2[2]
                dlen = len(del_lines)
                if len(op1[1]) >= dlen and op1[1][:dlen] == del_lines:
                    flush_equal(dlen)
                    for l in ins_lines:
                        merged.append(("line", l))
                    ti2 += len(ins_lines)
                    if len(op1[1]) == dlen:
                        iop += 1
                    else:
                        ops_ours[iop] = ("equal", op1[1][dlen:])
                    jop += 1
                    continue
            merged.append(("line", our_lines[oi2]))
            oi2 += 1
            ti2 += 0
            bi2 += 1
            ops_ours[iop] = ("equal", op1[1][1:])
            if not ops_ours[iop][1]:
                iop += 1
            continue

        if op2[0] == "equal":
            if op1[0] == "change":
                del_lines, ins_lines = op1[1], op1[2]
                dlen = len(del_lines)
                if len(op2[1]) >= dlen and op2[1][:dlen] == del_lines:
                    flush_equal(dlen)
                    for l in ins_lines:
                        merged.append(("line", l))
                    oi2 += len(ins_lines)
                    if len(op2[1]) == dlen:
                        jop += 1
                    else:
                        ops_theirs[jop] = ("equal", op2[1][dlen:])
                    iop += 1
                    continue
            merged.append(("line", their_lines[ti2]))
            oi2 += 0
            ti2 += 1
            bi2 += 1
            ops_theirs[jop] = ("equal", op2[1][1:])
            if not ops_theirs[jop][1]:
                jop += 1
            continue

        if op1[0] == "change" and op2[0] == "change":
            del1, ins1 = op1[1], op1[2]
            del2, ins2 = op2[1], op2[2]
            if del1 == del2 and ins1 == ins2:
                bi2 += len(del1)
                for l in ins1:
                    merged.append(("line", l))
                oi2 += len(ins1)
                ti2 += len(ins1)
                iop += 1
                jop += 1
                continue
            if del1 == del2:
                bi2 += len(del1)
                has_conflict = True
                merged.append(("conflict", ins1, ins2, our_name, their_name))
                oi2 += len(ins1)
                ti2 += len(ins2)
                iop += 1
                jop += 1
                continue
            if len(del1) == 0 and len(del2) == 0:
                if ins1 == ins2:
                    for l in ins1:
                        merged.append(("line", l))
                    oi2 += len(ins1)
                    ti2 += len(ins1)
                    iop += 1
                    jop += 1
                    continue
                has_conflict = True
                merged.append(("conflict", ins1, ins2, our_name, their_name))
                oi2 += len(ins1)
                ti2 += len(ins2)
                iop += 1
                jop += 1
                continue
            bi2 += max(len(del1), len(del2))
            has_conflict = True
            merged.append(("conflict", ins1, ins2, our_name, their_name))
            oi2 += len(ins1)
            ti2 += len(ins2)
            iop += 1
            jop += 1
            continue

        break

    while iop < len(ops_ours):
        op = ops_ours[iop]
        if op[0] == "equal":
            for _ in op[1]:
                merged.append(("line", our_lines[oi2]))
                oi2 += 1
                bi2 += 1
        else:
            _, ins = op[1], op[2]
            for l in ins:
                merged.append(("line", l))
            oi2 += len(ins)
        iop += 1

    while jop < len(ops_theirs):
        op = ops_theirs[jop]
        if op[0] == "equal":
            for _ in op[1]:
                merged.append(("line", their_lines[ti2]))
                ti2 += 1
                bi2 += 1
        else:
            _, ins = op[1], op[2]
            for l in ins:
                merged.append(("line", l))
            ti2 += len(ins)
        jop += 1

    result_lines = []
    for item in merged:
        if item[0] == "line":
            result_lines.append(item[1])
        elif item[0] == "conflict":
            _, our_part, their_part, oname, tname = item
            result_lines.append("<<<<<<< " + oname)
            result_lines.extend(our_part)
            result_lines.append("=======")
            result_lines.extend(their_part)
            result_lines.append(">>>>>>> " + tname)

    original_newline = base_text.endswith("\n") if base_text else (
        our_text.endswith("\n") if our_text else their_text.endswith("\n")
    )
    if not result_lines:
        result = ""
    else:
        result = "\n".join(result_lines)
        if original_newline:
            result += "\n"
    return result, has_conflict
