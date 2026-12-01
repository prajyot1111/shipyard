"""The never-rules the house guard holds with or without a card (c-813; docs/atlas/20-houses.md,
"The never-rules, with or without a card").

`bin/keel-house-guard` asks this module about every Bash command, for every house with a shell
and, with no card on its line, for the builder and for Harbor:

- **A kill by pattern** (`kill_refusal`): `pkill` or `killall` as a word outside quotes, or as
  a command read out of a body; `kill` with a pid it cannot name on a line that looks a
  process up by name (`pgrep`, `pidof`, `ps`); and a `0` or negative pid on any line.
- **A visibility change** (`visibility_refusal`): `gh repo edit --visibility`, a `gh api` call
  that names `private` or `visibility`, a `gh api` write to a `repos/` path or one built by a
  `$` or backtick, a `gh api graphql` write or `mutation`, and a `gh alias set` whose body
  names `visibility` or `repo edit`.
- **What a push reaches** (`push_targets`): `flowfence.targets`, read in the cwd and in every
  directory a `cd` or `pushd` on the line names, all of them; a move it cannot place makes
  any push count as every branch.

WHERE A FORM COULD HIDE, IT REFUSES MORE RATHER THAN PARSE FURTHER (r2). Every line is read
as commands, a here-document's body too. A killer named outside quotes is refused whatever
runs it.
Inside quotes, only what the line runs is read: `flowfence.segments` splits the line outside
quotes, `shlex` splits each simple command, its command word is found behind keywords, env
assignments and wrappers with their options, and the bodies of `sh -c` (any flag group with
`c`), `eval`, `$( )`, `<( )`, `>( )` and a backtick are read the same way, except as literal
text (`live`: single quotes, the plain part of double quotes, a backslash escape). A `$` or
backtick command name, or a line `shlex` cannot read, is refused when the line names a
killer at all. The kill and visibility checks take the worst of three readings (`readings`).
So a one-line quoted mention (`grep -E 'pkill|killall'`, a one-line single-quoted commit
message) passes; a multi-line message that names a killer is refused, so it goes in
`-F <file>`.
"""

from __future__ import annotations

import os
import re
import shlex
from pathlib import Path

from keel import flowfence

KEYWORDS = frozenset(("do", "then", "else", "elif", "if", "while", "until", "{", "}", "(", ")", "!",
                      "time"))
# A wrapper runs the command after it; each with the options that take the next word.
WRAPPERS = {"sudo": {"-u", "-g", "-C", "-h", "-p", "-U", "-r", "-t", "-D"}, "doas": {"-u", "-C"},
            "nice": {"-n"}, "timeout": {"-s", "-k", "--signal", "--kill-after"},
            "xargs": {"-n", "-I", "-L", "-P", "-s", "-d", "-E", "-a"}, "env": {"-u", "-C", "-S"},
            "exec": {"-a"}, "nohup": set(), "command": set(), "builtin": set(), "stdbuf": set(),
            "caffeinate": {"-t", "-w"}, "time": set()}
DURATION = {"timeout"}                     # a wrapper whose first plain word is a duration
SHELLS = frozenset(("sh", "bash", "zsh", "dash", "ksh"))
ASSIGNMENT = re.compile(r"^[A-Za-z_]\w*=")
NESTED = re.compile(r"[$<>]\(([^()]*)\)|`([^`]*)`")      # `$( )`, `<( )`, `>( )`, a backtick
DEPTH = 3
SHELL_C = re.compile(r"^-[A-Za-z]*c[A-Za-z]*$")             # `-c`, `-lc`, `-ec`
REDIRECT = re.compile(r"^(?:\d*|&)[<>]")
REDIRECT_ALONE = re.compile(r"^(?:\d*|&)[<>]{1,2}&?$")
GROUP_PID = re.compile(r"^(?:0|-\d+)$")                    # every process of a group, or of the user
JOB = re.compile(r"^%\d+$")

KILLERS = frozenset(("pkill", "killall"))
LOOKUPS = frozenset(("pgrep", "pidof", "ps"))
NAMED_KILLER = re.compile(r"(?<![\w-])(?:pkill|killall)(?![\w-])")
KILL_REFUSAL = ("a kill by pattern (`pkill`, `killall`, or `kill` fed by `pgrep`) kills every process "
                "whose name or command line matches, live sessions included (a pattern kill took "
                "them down on 2026-09-07). Look with `pgrep -f <pattern>`, then `kill <pid>` for "
                "the one pid you mean.")

GH = r"(?<![\w-])gh(?![\w-])[^;&|\n]*?\s"
VISIBILITY_EDIT = re.compile(GH + r"repo\s+edit(?![\w-])")
GH_API = re.compile(GH + r"api(?![\w-])")
NAMES_VISIBILITY = re.compile(r"private|visibility", re.IGNORECASE)
REPO_EDIT = re.compile(r"repo\s+edit", re.IGNORECASE)
WRITES = ("--input", "-f", "-F", "--field", "--raw-field")
VISIBILITY_REFUSAL = ("a repository's visibility is changed only by the user, by hand: `gh repo edit "
                      "--visibility`, a `gh api` call that names `private` or `visibility` or writes "
                      "to a `repos/` path, and a `gh` alias that edits a repo are refused for every "
                      "repo. To look, run `gh repo view <owner>/<repo> --json visibility`.")


# ----- reading a command line -----

def live(text: str, plain: bool = False) -> str:
    """`text` with its literal parts turned to spaces, every other character where it was, so
    a match's place reads the original (r2 fix check): what is inside single quotes, what is
    inside double quotes except a `$( )` or backtick body (which the shell still runs), and a
    character a backslash escapes inside double quotes. Outside quotes a backslash is blanked
    and the character after it kept, unless it is a quote, a backtick or `$`, which it makes
    literal: `\\pkill` still runs `pkill`, and `\\'` opens no quote."""
    out, stack, at = [], [], 0
    while at < len(text):
        char, top = text[at], (stack[-1] if stack else "")
        step, said = 1, char
        if top == "'":
            said = char if char == "'" else " "
            stack.pop() if char == "'" else None
        elif char == "\\":
            # inside double quotes the pair is literal; outside, an escaped quote, backtick,
            # `$` or backslash is a literal character too, and a letter is kept (`\\pkill`)
            literal = not plain and (top == '"' or text[at + 1:at + 2] in ("'", '"', "`", "$", "\\"))
            step, said = (2, "  ") if literal else (1, " ")
        elif top == '"' and char == '"':
            stack.pop()
        elif text.startswith(("$(", "<(", ">("), at):
            step, said = 2, text[at:at + 2]
            stack.append(")")
        elif char == "`":
            stack.pop() if top == "`" else stack.append("`")
        elif top == '"':
            said = " "
        elif char in "'\"":
            stack.append(char)
        elif char == "(" and top == ")":
            stack.append(")")
        elif char == ")" and top == ")":
            stack.pop()
        out.append(said[:len(text) - at])
        at += step
    return "".join(out)


def command_of(words: list[str]) -> tuple[str, list[str]] | None:
    """`(name, args)` of a simple command's words: its command word's base name, behind
    keywords, env assignments and wrappers with their options; None when it has none."""
    at, words = 0, [word.lstrip("({") or word for word in words]
    while at < len(words):
        word = words[at]
        name = os.path.basename(word)
        if word in KEYWORDS or ASSIGNMENT.match(word):
            at += 1
        elif name in WRAPPERS:
            at += 1
            while at < len(words) and words[at].startswith("-"):
                at += 2 if words[at] in WRAPPERS[name] else 1
            at += 1 if name in DURATION and at < len(words) else 0
        else:
            return name, [arg.rstrip(")}") for arg in words[at + 1:]]
    return None


def commands(command: str, depth: int = 0, plain: bool = False) -> tuple[list[tuple[str, list[str]]], bool]:
    """Every simple command on the line, nested bodies included; and whether a part could not
    be read, which a rule takes as the worst it could be. A `$( )`, `<( )`, `>( )` or backtick
    inside single quotes is text, and is not read."""
    found, unread = [], False
    for segment in flowfence.segments(command):
        for match in NESTED.finditer(live(segment, plain)):
            start, end = match.span(1) if match.group(1) is not None else match.span(2)
            inner, lost = nested(segment[start:end], depth, plain)
            found, unread = found + inner, unread or lost
        try:
            words = shlex.split(segment)
        except ValueError:
            unread = True
            continue
        said = command_of(words)
        if said is None:
            continue
        found.append(said)
        body = body_of(*said)
        if body is not None:
            inner, lost = nested(body, depth, plain)
            found, unread = found + inner, unread or lost
    return found, unread


def body_of(name: str, args: list[str]) -> str | None:
    """What `eval` or a shell's `-c` (in any short flag group: `-lc`, `-ec`) runs."""
    if name == "eval":
        return " ".join(args)
    if name in SHELLS:
        for at, arg in enumerate(args[:-1]):
            if SHELL_C.match(arg):
                return args[at + 1]
    return None


def nested(body: str, depth: int, plain: bool = False) -> tuple[list[tuple[str, list[str]]], bool]:
    """A body run by the line (`$( )`, a backtick, `sh -c`, `eval`); past `DEPTH`, unread."""
    return commands(body, depth + 1, plain) if depth < DEPTH else ([], True)


def readings(command: str) -> list[tuple[str, bool]]:
    """The readings a rule takes the worst of (r2 last check): the line as `live` reads it;
    each physical line alone, so no quote spans a newline (a heredoc's `don't`); and the line
    with each backslash blanked on its own (`plain`), so `\\\\"` cannot hide a live quote.
    `(text, plain)` each; a rule refuses when any reading finds what it refuses."""
    lines = command.split("\n")
    return [(command, False), *((line, False) for line in lines if len(lines) > 1), (command, True)]


# ----- the rules -----

def kill_refusal(command: str) -> str | None:
    """`pkill` or `killall` as a word outside quotes, whatever runs it, or as a command read
    out of a body; a command run by a `$` or backtick name on a line that names one; and a
    `kill` of a pid it cannot name (r2: a probe is `-0` first, and `0` or a negative pid,
    which is a whole group, is refused wherever it stands)."""
    for text, plain in readings(command):
        said = kill_in(text, plain)
        if said:
            return said
    return None


def kill_in(command: str, plain: bool) -> str | None:
    """`kill_refusal` on one reading."""
    if NAMED_KILLER.search(live(command, plain)):
        return KILL_REFUSAL
    found, unread = commands(command, plain=plain)
    names = [name for name, _ in found]
    if any(name in KILLERS for name in names):
        return KILL_REFUSAL
    if NAMED_KILLER.search(command) and (unread or any(name.startswith(("$", "`")) for name in names)):
        return KILL_REFUSAL
    looks_up = any(name in LOOKUPS for name in names)
    for name, args in found:
        pids = kill_pids(args) if name == "kill" else None
        if pids is None:
            continue
        if any(GROUP_PID.match(pid) for pid in pids) or (looks_up and not named(pids)):
            return KILL_REFUSAL
    return None


def kill_pids(args: list[str]) -> list[str] | None:
    """The pids a `kill` names, its signal and redirections dropped; None for a probe
    (`-0`, `-s 0`, `-n 0` first) or a listing (`-l`), which kill nothing."""
    words = without_redirects(args)
    if words[:1] in (["-0"], ["-l"], ["-L"]) or words[:2] in (["-s", "0"], ["-n", "0"]):
        return None
    if words[:1] in (["-s"], ["-n"]):
        words = words[2:]
    elif words and words[0].startswith("-") and words[0] != "--":
        words = words[1:]
    return words[1:] if words[:1] == ["--"] else words


def without_redirects(args: list[str]) -> list[str]:
    """`args` with each redirection (`2>/dev/null`, `> out`, `&>log`) left out."""
    kept, skip = [], False
    for arg in args:
        if skip:
            skip = False
        elif REDIRECT_ALONE.match(arg):
            skip = True
        elif not REDIRECT.match(arg):
            kept.append(arg)
    return kept


def named(pids: list[str]) -> bool:
    """`kill 123 456`, `kill %1`: every pid written as a number, or a job of this shell."""
    return bool(pids) and all(pid.isdigit() or JOB.match(pid) for pid in pids)


def visibility_refusal(command: str) -> str | None:
    if VISIBILITY_EDIT.search(command) and "--visibility" in command:
        return VISIBILITY_REFUSAL
    if GH_API.search(command) and NAMES_VISIBILITY.search(command):
        return VISIBILITY_REFUSAL
    found = [said for text, plain in readings(command) for said in commands(text, plain=plain)[0]]
    for name, args in found:
        if name == "gh" and (gh_api_writes_a_repo(args) or gh_alias_edits_a_repo(args)):
            return VISIBILITY_REFUSAL
    return None


def gh_api_writes_a_repo(args: list[str]) -> bool:
    """A `gh api` write to a repo: a `repos/` path, or one built by a `$` or backtick, with a
    write flag or a method other than GET; or a `graphql` call with a write flag or a
    `mutation` (r2.F7)."""
    if args[:1] != ["api"]:
        return False
    flags = any(arg in WRITES or arg.startswith(tuple(f"{flag}=" for flag in WRITES if flag.startswith("--")))
                for arg in args)
    if "graphql" in args:
        return flags or any("mutation" in arg.lower() for arg in args)
    methods = [found for at in range(len(args)) if (found := method_of(args, at)) is not None]
    writes = flags or any(method.upper() != "GET" for method in methods)
    endpoint = any(arg.lstrip("/").startswith("repos/") or arg.startswith(("$", "`")) for arg in args[1:])
    return writes and endpoint


def method_of(args: list[str], at: int) -> str | None:
    """The method `args[at]` sets (`-X PATCH`, `-XPATCH`, `--method=PATCH`), or None."""
    arg = args[at]
    if arg in ("-X", "--method"):
        return args[at + 1] if at + 1 < len(args) else ""
    if arg.startswith("--method="):
        return arg.partition("=")[2]
    return arg[2:] if arg.startswith("-X") else None


def gh_alias_edits_a_repo(args: list[str]) -> bool:
    body = " ".join(args[2:])
    return args[:2] == ["alias", "set"] and bool(NAMES_VISIBILITY.search(body) or REPO_EDIT.search(body))


def push_targets(command: str, cwd, timeout=flowfence.GIT_READ_SECONDS) -> set[str]:
    """`flowfence.targets` read in the cwd and in every directory a `cd` or `pushd` anywhere on
    the line names (in a body, after `||`, in a subshell), all of them: a guard never guesses
    which ran (r2.F2). A move it cannot place, or a line it cannot read, makes any push count
    as every branch."""
    found, lost = commands(command)
    places = [cwd]
    for name, args in found:
        if name in ("cd", "pushd", "popd"):
            reached = placed(name, args, places)
            lost = lost or not reached
            places += [place for place in reached if place not in places]
    pushed = set()
    for where in places:
        pushed |= flowfence.targets(command, where, timeout=timeout)
    return (pushed | {flowfence.EVERY}) if pushed and lost else pushed


def placed(verb: str, args: list[str], bases: list) -> list[str]:
    """Every directory a `cd` or `pushd` may reach, read against the cwd and each place an
    earlier one reached; none when it cannot be placed (`popd`, `cd -`, a variable, a glob,
    one that is missing)."""
    target = [arg for arg in args if not arg.startswith("-") or arg == "-"]
    unreadable = bool(target) and (target[0] == "-" or bool(re.search(r"[$`*?]", target[0])))
    if verb == "popd" or len(target) > 1 or unreadable:
        return []
    path = Path(os.path.expanduser(target[0] if target else "~"))
    candidates = [path] if path.is_absolute() else [Path(base) / path for base in bases if base is not None]
    return [str(candidate) for candidate in candidates if candidate.is_dir()]
