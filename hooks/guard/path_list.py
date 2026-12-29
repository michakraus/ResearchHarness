"""Refuse a call that reaches a path of a frontend's path list, and refuse or ask for a command that
a Bash rule of the list names.

The path list is a JSON object of five lists of strings, which `harness install` renders for the
frontend: `deny` for every call, `edit` and `ask` for a call that writes or edits a file,
`bash_deny` and `bash_ask` for a shell call. The check reads it once per process, through
`paths.contents`, and refuses the call when the file is missing, is no JSON object, or holds no list
of strings under a key that the call needs.

THE PATHS. Each path of the call (`Call.paths`), each path that it reads below (`Call.wide`) and
each word of a shell command meets the `deny` list; each path of a call that writes or edits a file
meets the `edit` list, whose match refuses, and then the `ask` list, whose match asks. A path that
`edit` and `ask` both match is refused. Its globs are OpenCode's: `**` any depth, `*` and `?` within
one segment; `X/**` covers X too; the match ignores case. A path is checked as an absolute path: a
leading `~`, `~user`, `$HOME` or `${HOME}` expanded, a relative path joined to the working directory
of the call and normalised as text. Concrete paths, including shell and program matches, also
meet the rules after resolving symbolic links; the guard only checks the paths before the call
runs. A relative path of a call that names no
working directory is refused, since the check cannot place it. A path with a glob character, GLOB,
is checked as it is, against each rule as a glob (overlaps), and again cut to its directory before
the glob character. The glob is refused when it can match a path of the rule in which a literal
character of its glob part stands at a literal character of the rule, so `.e*` reaches `**/.env`
and `*`, `*.py` and `build/*` reach no basename rule. A word of a command with a glob is also
expanded as the shell expands it against the file system (on_disk), in each working directory
where the command can run it (directories), and each path that it gives is checked, so `*` is
refused beside a `server.key`: the expansion adds refusals to the textual test and removes none.
A glob word's variable whose value the check knows is resolved first (resolved): a literal
assignment earlier in the command that runs whenever the word does, and the only one of its name,
else the guard's environment for a name that the command does not assign (known_values); none
after a part that can set a variable in a way that the check does not read (opaque), and none at
all where a loop or a function can run a word again after such a part. In a command that can set
`HOME` (home_set), a leading `~` of a glob word is read as that `HOME` (rehomed).
Where the listing cannot place or list the directory of the glob, a `$` that is left before the
glob name or in it, but text in single quotes in it (literal_dollars), or a listing past LISTED entries
(UNLISTED), every glob gets the full textual test,
which refuses it when it and a rule can match one path at all, each variable that is left read as
any text (free_texts). Where it does not settle the expansion for another reason, as a directory
that does not exist, or the word is loose (Word), only a glob of wildcards alone (wildcards_only)
gets the full test, and any other glob keeps the anchored one, since the full test would refuse
`*.py` beside `**/id_rsa*`. A pattern that a program matches itself, the `-name`, `-path` or
`-regex` of `find`, the `-g` of `rg`, the `--include` of `grep`, the `-P` of `tree` and the
pattern of `fd` (program_globs), is
also matched as that program matches it, each item of its braces too (program_items), against the
paths that it walks below its start
directories (program_refused), within WALKED entries for one pattern and WALKS times as many for
all the patterns of the call; where that walk does not settle it, the
pattern gets the full test there. A wildcard of both tests matches a leading dot when the command
names an option of DOTS or gives zsh's `-4` (lettered_dots), or the frontend's shell gets one
before the command (startup_dots), also in a file that a startup file sources. Both tests read a
run of `*` as one (collapsed); a glob name whose shortest match is longer than NAME_MAX matches
no name and needs neither test, and one that can match a name and is longer than LONGEST_NAME
refuses its word (fitted), and so does a glob part longer than GLOB_PART, or one past GLOB_TOTAL
characters of the glob parts of the call (spent_on). The check lists directories and reads no
file but the startup files of a shell. The cut path is wide, and so is every path of
`Call.wide`, every word of a command that reads below (recursive), and the word after `cd` or
`pushd`: a wide path is refused when it holds the literal prefix of an absolute rule
(literal_prefix).

THE WORDS of a command are those of each reading of `shell.readings` with `nested`, so also the
words of a script of `sh -c`, `bash -c` or `eval`; each item of a word's brace expansion, nested
braces and sequences included, and of its zsh groups `(a|b)`, with a `*` for a bash `extglob`
group `*(…)`, `+(…)` or `!(…)` (expansions); and each part of those that `=`, `:`, `,` or `#`
separates, and the glob with each `a#` or `a##` as a `*` (zsh's `extendedglob` reads `a#` as a
pattern that matches no `a` or more), each also cut at a `~` that is not its first character
(zsh's `a~b`); each also with each name that holds a `^` outside quotes cut there and ended
with a `*`, zsh's negation (negated, carets); the same of the word with each parameter expansion
`${x:-word}` replaced by its
word (defaulted). A word whose expansion is too large is also checked whole as a wide path, and as
the globs that together match each of its items (starred). A command that no reading reads, as
one with a quote that does not close, gives the text between blanks, quotes and control characters
(FALLBACK). The pieces that zsh reads as a pattern with groups, which `lex` splits at `(` and `|`,
give their words too (grouped), and so does the text of each command substitution, `$(…)` or a
backquote, outside a single quote or a quoted heredoc, and of each script, of `sh -c`, `eval` or
`trap`, read the same way to NESTING levels (inner_texts); an arithmetic expression opens no
heredoc there (scanned). The script of a `trap` runs after the parts that follow it, so it is
loose when any part of the command can write, and a `trap` whose script can write loosens the
parts after it (writes). A word
that any of them gives is checked, so a reading cannot hide
one. In a reading, a word `--exclude=<pattern>` or `--exclude-dir=<pattern>` before a `--`, in a
part whose program is one of EXCLUDING (excluded), gives itself and each item of its expansions,
each also cut at its first `#`, and not its parts at `=` or `:`: the pattern names what the program
leaves out, and each item is the file that an option before it, such as `grep -f`, would open.

THE BASH RULES apply to each segment of the command (segments), in each of its two lines: as
written, and with each backslash-newline read as a line break. A rule matches the words of a
segment from any of its words (bash_matcher): those of each reading of the segment, with `nested`
as for THE WORDS, those of the
reading that takes no `#` as a comment, or, when no reading reads it, the text between blanks,
and those of each segment of the script of a `trap` (segment_words). A
`bash_deny` rule refuses, a `bash_ask` rule asks. A rule meets only the word lists that hold each of
its needed texts (needed), which one search of the joined word lists per needed text finds.

A TABLE WITHOUT BASH RULES (check_paths) takes its lists as `Lists`: `deny`, `edit` and `ask`, any
rules that the table adds, and an `allow` list, which refuses each path outside it that ALLOW_PATH
reads. Its `Reading` adds to the words of a command: each home path and each absolute path below a
directory of user data that TEXT_PATH finds in the text, wherever it stands, wide after a `cd`;
every word of a part that runs `cd` or `pushd`, as a wide path, and the home, wide, for a `cd` with
no directory or with `-`, also where a part ends at a backquote (cd_words); and it lets a glob path
reach only the names that its glob segment matches (segment_glob).

It is a text check: a path that a command builds at run time passes it.
"""

import bisect
import functools
import itertools
import math
import os
import posixpath
import pwd
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import cast

from . import HarnessError, no_shell_file_write, paths
from .contract import PASS, Call, Verdict, needs_cwd
from .jsonio import loads
from .paths import contents
from .shell import (
    ANSI_C_BODY,
    REDIRECTION,
    SIGNAL,
    TRAP_OPTIONS,
    Quoted,
    Tokens,
    command_word,
    commands,
    joined,
    lex,
    program,
    readings,
    script_of,
)

type Rule = tuple[str, re.Pattern[str], str]
type Matcher = Callable[[list[str], str], bool]
type BashRule = tuple[str, Matcher, tuple[str, ...]]
# A word of a command as the path list checks it (command_words): its text, whether the call reads
# below it (wide), and whether the check cannot settle the expansion of its glob by a listing
# (loose): a part before it can write or move where the check cannot follow (loosened), or a program
# that the check does not list (program_globs) matches the glob itself.
type Word = tuple[str, bool, bool]

# The home directory, as the shell expands a `~`.
HOME = str(Path.home())
# A leading `$HOME` or `${HOME}`, which the shell expands as `~`.
HOME_VARIABLE = re.compile(r"(?:\$HOME|\$\{HOME\})(?=/|$)")
# A command that names `HOME` but as `$HOME` or `${HOME}`, as `HOME=d`, `export HOME` or
# `read HOME` (home_set).
HOME_NAMED = re.compile(r"(?<![\w${])HOME(?!\w)")
# A leading `~`, `$HOME` or `${HOME}` of a word (rehomed).
HOME_LEAD = re.compile(r"(?:~|\$HOME|\$\{HOME\})(?=/|$)")
# A leading `~+` or `~-` of a word, the shell's `$PWD` and `$OLDPWD`, or `~N`, `~+N` or `~-N`, an
# entry of its directory stack (glob_word).
TILDE_DIRECTORY = re.compile(r"~(?:[+-][0-9]*|[0-9]+)(?=/|$)")
# A command that reads below its paths (recursive): a program that always does, one of
# RECURSIVE_PROGRAM with a RECURSIVE_OPTION after it in the same part of the command (PART_BREAK),
# or `git diff --no-index` (NO_INDEX).
RECURSIVE = re.compile(r"\b(?:find|rg|tree|du|tar|zip|rsync|walkdir|readdir)\b")
RECURSIVE_PROGRAM = re.compile(r"\b(?:grep|egrep|ls|cp|chmod|chown|diff)\b")
RECURSIVE_OPTION = re.compile(r"\s(?:--recursive\b|-[A-Za-z]*[rR])")
NO_INDEX = re.compile(r"\bgit\b.*\bdiff\b.*\s--no-index\b")
PART_BREAK = re.compile(r"[|;&\n]")
# Two characters of a private use area, which no command names, that stand in a glob for a brace
# group or a zsh group that is not expanded (starred): DOT_STAR any text of a name, a leading dot
# included; DEEP any text, a `/` included.
DOT_STAR = chr(0xE001)
DEEP = chr(0xE002)
# The characters of a shell glob or a brace expansion.
GLOB = re.compile(rf"[*?\[{{{DOT_STAR}{DEEP}]")
# The characters of a glob that the shell expands against the file system.
WILDCARD = re.compile(rf"[*?\[{DOT_STAR}{DEEP}]")
# The words of a command that no reading reads: the text between blanks, quotes and control characters.
FALLBACK = re.compile(r"[\s;&|()<>`'\"]+")
# The words that make the next word of a command wide.
INTO = frozenset({"cd", "pushd"})
# The text between two words of a segment when a Bash rule matches them: a NUL, which no argument
# of a command can hold, so that a blank inside a quoted word is no boundary.
WORD_BREAK = "\0"
CLOSED = "The guard fails closed. Tell the user, and do not run the call in another form."


def path_text(roots: str) -> re.Pattern[str]:
    """A home path, or an absolute path below one of the directories `roots` (alternatives of a
    regular expression), wherever it stands in a command."""
    name = r"""[^\s'"`;|&<>(){}\[\],]"""
    return re.compile(
        rf"""(?:^|[\s'"`=(:,\[{{<>])((?:~|\$HOME|\$\{{HOME\}})(?=[/\s'"`;|&)]|$){name}*"""
        rf"""|/(?:{roots})(?:/{name}*)?)"""
    )


# A home path, or an absolute path below a directory that holds user data: the union of the path
# forms of OpenCode's and oh-my-pi's guard plugins.
TEXT_PATH = path_text("Users|Volumes|private|var|tmp|etc|home")
# The text before the directory of a `cd`: its blanks and an opening quote.
CD_TARGET = re.compile(r"\bcd\s+['\"]?")
# The paths that an `allow` list reads: those of TEXT_PATH but below `/home`.
ALLOW_PATH = path_text("Users|Volumes|private|var|tmp|etc")
# The words before a command name that leave it the command name, as `cd` in `then cd x`.
LEAD = frozenset({"{", "!", "then", "do", "else", "builtin", "command", "time"})
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
# The programs whose options of EXCLUDE take a pattern of the names that the program leaves out,
# not a path that it reads: such an option's word is checked whole, not by its parts (command_words).
# Each item of its expansion, cut at its first `#`, is still the file that an option before it opens.
EXCLUDING = frozenset({"rsync", "tar", "gtar", "bsdtar", "grep", "egrep", "fgrep", "du"})
EXCLUDE = frozenset({"--exclude", "--exclude-dir"})
# The most items of the expansion of one word (expansions), the longest word that is expanded, and
# the most braces and groups of one: a word beyond any is checked whole, as a wide path, and as the
# globs that together match each item of its expansion (starred), with its groups unexpanded.
ITEMS = 256
LONGEST = 1024
NESTED = 32
# A brace sequence of two integers or two characters, with an optional step: `{1..9}`, `{a..e..2}`.
NUMBERS = re.compile(r"(-?\d+)\.\.(-?\d+)(?:\.\.(-?\d+))?")
LETTERS = re.compile(r"(.)\.\.(.)(?:\.\.(-?\d+))?", re.DOTALL)
# A zsh group without a group inside it, `(a|b)`, with the mark of a bash `extglob` before it.
GROUP = re.compile(r"([?*+@!]?)\(([^()]*)\)")
# The start of a parameter expansion whose word the shell gives in some case, `${name<op>word}` with
# the op `:-`, `-`, `:=`, `=`, `:+`, `+`, `:?` or `?`, up to its word (defaulted): zsh's flags
# `(…)`, a `!`, `#`, `^`, `=` or `~` before the name, a nested `${…}` as the name, and a subscript.
PARAMETER = re.compile(
    r"\$\{(?:\([^()]*\))?[!#^=~]*(?:[A-Za-z_][A-Za-z0-9_]*|[0-9]+|[@*#?$!-]|\$\{[^{}]*\})(?:\[[^\]]*\])?:?[-=+?]"
)
# The characters that end a run of a command in which a zsh group can stand (grouped).
RUN_BREAK = re.compile(r"[\s;&<>`\\]+")
# The depth of command substitutions and scripts inside one another that the path list reads; the
# words of a deeper text are its FALLBACK words, each checked as a wide path.
NESTING = 8
# The characters at which the reading of substitutions (scanned) stops to look.
SCAN_STOP = re.compile(r"[\\'\"`$()#<\n]")
# A heredoc operator and its delimiter word, as `scanned` reads it.
HEREDOC_WORD = re.compile(r"<<(-?)[ \t]*([^\s;&|<>()]+)")
# The reserved words after which a command starts (at_command).
COMMAND_LEAD = frozenset({"!", "do", "then", "else", "elif", "if", "while", "until", "for", "time"})
# The reserved words that open and close a `case`, whose patterns end at a `)`.
CASE_WORD = re.compile(r"(?<![\w.-])(case|esac)(?![\w.-])")
# The escapes that the shell removes from the body of a backquote before it runs it.
BACKQUOTE_ESCAPE = re.compile(r"\\([\\`$\"])")
# The kinds of a move of a glob's automaton (Automaton): a literal character other than `/`, a
# wildcard (`*`, `?` or `[…]`), which matches no leading dot of a name, a `/`, and a wildcard that
# matches a leading dot too (DOT_STAR and DEEP).
LITERAL, WILD, SLASH, DOTTED = 0, 1, 2, 3
# A character of a private use area, which no path glob names: the one that `candidates` adds for
# the characters that neither test names.
OUTSIDE = chr(0xE000)
# Upper bound of ASCII code points; bracket ranges reaching above this query `non_ascii_folds()`.
ASCII_MAX = 0x7F
# The only two Unicode code points whose `str.lower()` is not a fixed single character:
# U+0130 (Latin capital I with dot above -> i + U+0307) and U+03A3 (Greek capital sigma ->
# U+03C3 or final U+03C2).
TURKISH_I = "\u0130"
GREEK_SIGMA = "\u03a3"
SIGMA_LOWER = frozenset({"\u03c3", "\u03c2"})
SPECIAL_FOLDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (TURKISH_I, ("i", "\u0307")),
    (GREEK_SIGMA, ("\u03c2", "\u03c3")),
)
# Maximum aggregate characters retained across all segments of one `segments()` call; past this
# `segments()` raises `TooLargeError` and `ruled()` fails closed.
SEGMENT_TEXT_LIMIT = 4 * 1024 * 1024
# The most entries that the expansion of one glob word lists (on_disk), and the most directories
# below one another that a `**` descends: past either, the expansion gives no path (overlaps still
# reads the word).
LISTED = 5000
DEPTH = 32
# How far a listing settles the expansion of a glob word (on_disk): it does; it does not, for a
# reason that a program or a part of the command can also give, so that only a glob of wildcards
# alone gets the full textual test; it does not, since the check cannot place or list the
# directory that the glob is below, so that every glob gets the full test.
SETTLED, LOOSE, UNLISTED = 0, 1, 2
# The most entries that the walk of a program's own glob lists below all its start directories
# (program_paths): past it, the walk does not settle what the program matches. The walks of all the
# program globs of one call list at most WALKS times as many (program_refused), so that a command
# with many globs stays inside the hooks' time limits.
WALKED = 50000
WALKS = 4
# The most items of the braces of a program's own glob that the walk matches one by one
# (program_items): a glob with more matches every path there.
PROGRAM_ITEMS = 16
# The longest glob part of one glob word that the textual test reads, and the most characters of
# the glob parts of all the glob words of one call: past either, the word is refused (fail closed).
GLOB_PART = 16 * 1024
GLOB_TOTAL = 64 * 1024
# A name of a glob that stands for any directories below, hidden ones and links included: what a
# program that reads below adds before its word (on_disk).
ALL_DEPTHS = chr(0xE003)
# The words that move the shell to another directory, and a prefilter for them in the shell's
# joined readings, as in `"c"d` or `c\d`.
CHANGERS = frozenset({"cd", "pushd", "popd", "chdir"})
CHANGER = re.compile(r"(?<![\w.-])(?:cd|pushd|popd|chdir)(?![\w.-])")
QUOTING = re.compile(r"\\\n|[\\'\"]")
# A text that can run one `cd` more than once: a loop or a function.
REPEATING = re.compile(r"(?<![\w.-])(?:for|while|until|select|repeat|function)(?![\w.-])|\(\s*\)")
# A word of a move that the check cannot place: a variable, a substitution, a glob, a brace, a
# `~user` that is no user, or a place on the directory stack, as `-2` or `+1`.
UNPLACED = re.compile(r"[$`*?\[{]|^~|^[-+]\d+$")
# The most working directories in which the check expands a relative glob (directories).
DIRECTORIES = 16
# A text that lets a wildcard match a leading dot: bash's `dotglob` or `GLOBIGNORE`, zsh's
# `GLOB_DOTS` in any case and with any underscores, or a zsh glob qualifier that holds `D`; the
# check reads it in the shell's joined readings.
DOT_OPTIONS = r"(?i:dot_?glob|g_*l_*o_*b_*d_*o_*t_*s|globignore)"
DOTS = re.compile(DOT_OPTIONS + r"|\((?:#q)?[^()|\s]*D[^()|\s]*\)")
# The options of DOTS alone, as a startup file names them (startup_dots).
STARTUP_DOTS = re.compile(DOT_OPTIONS)
# The commands whose single-letter option `4` is zsh's `GLOB_DOTS`, as in `set -4` (lettered_dots).
LETTERED = frozenset({"set", "setopt", "zsh"})
LETTER_DOTS = re.compile(r"-[A-Za-z0-9]*4[A-Za-z0-9]*")
# The startup files that a non-interactive zsh reads before the command, beside `~/.zshenv` and
# `$ZDOTDIR/.zshenv` (startup_dots).
ZSHENV = ("/etc/zshenv", "/etc/zsh/zshenv")
# A `source` or `.` where a command starts in a startup file, also at the start of a quote, as in
# `eval ". x"`; the argument starts after the match and is read by sourced.
SOURCE_LINE = re.compile(
    r"(?:^|[;&|({\"'`]|\b(?:then|do|else)\b)[ \t]*"
    r"(?:(?:builtin|command)[ \t]+)?(?:source|\.)[ \t]+",
    re.MULTILINE,
)
SOURCED_DEPTH = 4
# A leading `$ZDOTDIR` or `${ZDOTDIR}` of a sourced file (sourced).
ZDOTDIR_VARIABLE = re.compile(r"(?:\$ZDOTDIR|\$\{ZDOTDIR\})(?=/|$)")
# The longest name of a path, in bytes: NAME_MAX on macOS and Linux. A glob name whose shortest
# match is longer matches no name (fitted).
NAME_MAX = 255
# The longest glob name that the textual test reads once each run of wildcards that match any text
# is one (collapsed): a longer one that can still match a name refuses its word (fitted).
LONGEST_NAME = 4096
# What `fitted` says of a glob word: each name can match a name and is short enough to read; a
# name matches no name; a name that can match one is longer than LONGEST_NAME.
FITS, NO_NAME, TOO_LONG = 0, 1, 2
# The characters of a TOO_LONG word that its refusal shows.
SHOWN = 120
# The tokens of a glob that match any text of a name, or any text (collapsed); the name of `*`
# only that a longer one becomes, which zsh reads as any directories below, through a link too.
SPANS = frozenset({"*", DOT_STAR, DEEP})
STARS = "***"
# The programs after which a glob of the same command is listed as it stands (writes): they write
# no file and move the shell only where `directories` follows it. Any other program, a command word
# with a `$` or a backquote, and a source of a file (SOURCING) can write into a directory first or
# move the shell, so a glob after them is loose (loosened). `git` is read-only with a subcommand of
# READ_ONLY_GIT. A redirection to a file other than one of QUIET writes too.
READ_ONLY = frozenset(
    {
        "cd",
        "pushd",
        "popd",
        "chdir",
        "echo",
        "printf",
        "test",
        "[",
        "[[",
        "true",
        "false",
        ":",
        "ls",
        "cat",
        "pwd",
        "set",
        "setopt",
        "unsetopt",
        "shopt",
        "export",
        "for",
        "case",
        "esac",
        "select",
    }
)
READ_ONLY_GIT = frozenset({"status", "log", "diff", "show"})
SOURCING = frozenset({"source", "."})
QUIET = frozenset({"/dev/null", "/dev/stdout", "/dev/stderr"})
# A command substitution in a word, which runs a command also inside a double quote (writes).
SUBSTITUTION = re.compile(r"\$\(|`")
# An assignment of a variable through which `git diff`, `log` or `show` runs a program: the
# external diff, or a configuration such as `diff.external` or a `textconv` (writes).
GIT_PROGRAM = re.compile(r"GIT_(?:EXTERNAL_DIFF|CONFIG\w*)=")
# The words that open a part that a loop runs again after the parts that follow it (loosened): the
# condition of a `while` or an `until` loop and the body after `do`; and the words after which a
# `{` opens the body of a loop, as in zsh's `for x in a b; { … }` and `repeat 2 { … }`.
REPEATS = frozenset({"while", "until", "do"})
LOOPS = frozenset({"for", "foreach", "select", "repeat", "while", "until"})
# The words that make a part one that can run again after the parts that follow it, anywhere in
# it, as after the `then` of `if x; then for …`: a loop and the body of a function, which a `()`
# after its name opens too (known_values).
AGAIN = LOOPS | {"function"}
# An unquoted `^`, outside a single or a double quote and not escaped (carets).
CARET = re.compile(r"\\.|'[^']*'|\"(?:\\.|[^\"\\])*\"|\^", re.DOTALL)
# A variable of a glob word, `$NAME` or `${NAME}` (resolved), and a name that a command names in
# another way, which can give it a value that the check does not know (unknowable): a word such as
# the `d` of `for d in`, `read d` or `unset d`, a `${NAME` with an operator after the name, or a
# `$NAME` inside single quotes, which is no variable there.
VARIABLE = re.compile(r"\$(?:\{([A-Za-z_][A-Za-z0-9_]*)\}|([A-Za-z_][A-Za-z0-9_]*))")
NAMED = re.compile(r"(?<![$\w{])([A-Za-z_][A-Za-z0-9_]*)(?![\w=])|\$\{([A-Za-z_][A-Za-z0-9_]*)[^}\w]")
SINGLE_QUOTED = re.compile(r"'[^']*'")
# Outside the single quotes of a command, each with a NUL in its place, a quoting other than
# theirs: a backslash, a double quote, a backquote, a quote left open, a comment, a heredoc, or
# the `$` of an ANSI-C or a locale quote (quoted_only).
OTHER_QUOTING = re.compile(r"[\\\"`'#]|<<|\$\x00")
# The variables that the shell sets itself, whose value in the guard's environment is not the
# shell's; and the words that make a part's assignments set the shell's variables, but `local`,
# which sets none outside a function in bash.
SHELL_SET = frozenset({"PWD", "OLDPWD", "_", "SHLVL", "RANDOM", "SECONDS", "LINENO", "PPID", "IFS"})
DECLARING = frozenset({"export", "declare", "typeset", "readonly"})
# The builtins that set a variable that one of their words names, which a `$` or a backquote in a
# word hides from the check (opaque); `printf` and `print` set one only with `-v`.
NAMING = frozenset(
    {
        *DECLARING,
        "local",
        "read",
        "mapfile",
        "readarray",
        "getopts",
        "unset",
        "let",
        "vared",
        "printf",
        "print",
    }
)
# The most names that the assignments of one reading of a command give whose values the check
# follows (known_values): past it, each of them is unknown.
ASSIGNED = 64
# The words that open a compound command or the body of a function, after which an assignment may
# not run (resolved).
COMPOUND = frozenset(
    {
        "function",
        "if",
        "then",
        "elif",
        "else",
        "while",
        "until",
        "do",
        "for",
        "case",
        "select",
        "repeat",
        "foreach",
        "!",
        "{",
    }
)
# The programs that match a glob or a pattern of their own against the names below their start
# directories (program_globs), and their options.
FINDS = frozenset({"find", "gfind"})
FIND_LEADING = frozenset({"-H", "-L", "-P", "-E", "-X", "-s", "-x", "-d"})
FIND_TESTS = {
    "-name": "name",
    "-iname": "name",
    "-path": "shown",
    "-ipath": "shown",
    "-wholename": "shown",
    "-iwholename": "shown",
}
FIND_PRINT = frozenset({"-print", "-print0"})
RIPGREPS = frozenset({"rg"})
RG_SHORT = frozenset("ABCEMTdefgjmrt")
RG_LONG = frozenset(
    {
        "--after-context",
        "--before-context",
        "--context",
        "--color",
        "--colors",
        "--context-separator",
        "--dfa-size-limit",
        "--encoding",
        "--engine",
        "--field-context-separator",
        "--field-match-separator",
        "--file",
        "--glob",
        "--iglob",
        "--ignore-file",
        "--max-columns",
        "--max-count",
        "--max-depth",
        "--max-filesize",
        "--path-separator",
        "--pre",
        "--pre-glob",
        "--regex-size-limit",
        "--regexp",
        "--replace",
        "--sort",
        "--sortr",
        "--threads",
        "--type",
        "--type-add",
        "--type-clear",
        "--type-not",
        "--hyperlink-format",
        "--hostname-bin",
    }
)
GREPS = frozenset({"grep", "egrep", "fgrep"})
GREP_SHORT = frozenset("efmABCdD")
GREP_LONG = frozenset(
    {
        "--regexp",
        "--file",
        "--max-count",
        "--after-context",
        "--before-context",
        "--context",
        "--directories",
        "--devices",
        "--include",
        "--exclude",
        "--exclude-dir",
        "--exclude-from",
        "--label",
        "--binary-files",
        "--group-separator",
    }
)
FDS = frozenset({"fd", "fdfind"})
FD_SHORT = frozenset("etEdxXSojc")
FD_LONG = frozenset(
    {
        "--extension",
        "--type",
        "--exclude",
        "--max-depth",
        "--min-depth",
        "--exact-depth",
        "--exec",
        "--exec-batch",
        "--size",
        "--changed-within",
        "--changed-before",
        "--owner",
        "--color",
        "--threads",
        "--base-directory",
        "--search-path",
        "--ignore-file",
        "--format",
        "--max-results",
        "--path-separator",
        "--batch-size",
        "--max-buffer-time",
        "--and",
        "--hyperlink",
    }
)
FD_EXEC = frozenset({"-x", "-X", "--exec", "--exec-batch"})
TREES = frozenset({"tree"})
TREE_SHORT = frozenset("LPIoHT")
TREE_LONG = frozenset(
    {"--filelimit", "--charset", "--timefmt", "--sort", "--gitfile", "--infofile", "--hintro", "--houtro"}
)


@functools.lru_cache(maxsize=8)
def recursive(command: str) -> bool:
    """Whether `command` reads below its paths: it names a program of RECURSIVE, or a part of it
    names a program of RECURSIVE_PROGRAM with a RECURSIVE_OPTION after it, or runs
    `git diff --no-index` (NO_INDEX). The first program of a part decides for the part, since an
    option after a later program is also after the first, so the cost is linear in the length of
    `command`."""
    if RECURSIVE.search(command) is not None:
        return True
    for part in PART_BREAK.split(command):
        program = RECURSIVE_PROGRAM.search(part)
        if program is not None and RECURSIVE_OPTION.search(part, program.end()) is not None:
            return True
        if "--no-index" in part and NO_INDEX.search(part) is not None:
            return True
    return False


class NeedsCwdError(Exception):
    """A relative path of a call that names no working directory."""


@dataclass(frozen=True, slots=True)
class Reading:
    """What a table's path list reads in a command beyond the words of each reading: `text_paths`,
    each path that TEXT_PATH finds; `cd_parts`, every word of a part that runs `cd` or `pushd` as a
    wide path, and the home for a `cd` with no directory or with `-`; `segment_glob`, a glob path
    that reaches only the names that its glob segment matches."""

    text_paths: bool = False
    cd_parts: bool = False
    segment_glob: bool = False


@dataclass(frozen=True, slots=True)
class Lists:
    """The rules of a table that runs no Bash rules: `deny` for every path of a call, `edit` and
    then `ask` for each path of a call that writes or edits, `allow`, when not None, for each path
    that ALLOW_PATH reads, and the `Reading` of a command."""

    deny: tuple[Rule, ...]
    edit: tuple[Rule, ...]
    ask: tuple[Rule, ...]
    allow: tuple[Rule, ...] | None
    reading: Reading


@functools.cache
def loaded(location: str) -> dict[str, object] | str:
    """The path list at `location`, read once per process, or the reason that it cannot be used."""
    try:
        return dict(loads(contents(location), where=location))
    except (OSError, ValueError, HarnessError) as error:
        return f"{type(error).__name__}: {error}"


def listed(location: str, key: str) -> list[str] | str:
    """The list `key` of the path list at `location`, or the reason to refuse the call."""
    found = loaded(location)
    if isinstance(found, str):
        return f"The path list {location} cannot be used ({found}), so the call is blocked. {CLOSED}"
    if key not in found:
        return (
            f"The path list {location} cannot be used (it has no {key!r}), so the call is blocked. {CLOSED}"
        )
    return strings(location, found, key)


def strings(location: str, found: dict[str, object], key: str) -> list[str] | str:
    """The list `key` of the path list `found`, read from `location`, or the reason to refuse the
    call when it is no list of strings."""
    items = found[key]
    if not isinstance(items, list) or not all(isinstance(item, str) for item in cast("list[object]", items)):
        return (
            f'The path list {location} holds no list of strings under "{key}", so the call is blocked. '
            + CLOSED
        )
    return cast("list[str]", items)


def rule(glob: str, *, ignore_case: bool = True) -> re.Pattern[str]:
    """The path glob `glob` as a regular expression, for `fullmatch`, that ignores case unless
    `ignore_case` is false."""
    out, index = "", 0
    while index < len(glob):
        if glob.startswith("**/", index):
            out, index = out + "(?:.*/)?", index + 3
        elif glob.startswith("**", index):
            out, index = out + ".*", index + 2
        else:
            char = glob[index]
            out += "[^/]*" if char == "*" else "[^/]" if char == "?" else re.escape(char)
            index += 1
    if out.endswith("/.*"):
        out = out[:-3] + "(?:/.*)?"
    return re.compile(out, re.IGNORECASE if ignore_case else re.NOFLAG)


def literal_prefix(glob: str) -> str:
    """The part of `glob` that names one directory or file: up to the last `/` before its first
    `*` or `?`, or the whole glob."""
    found = re.search(r"[*?]", glob)
    return glob if found is None else glob[: max(glob.rfind("/", 0, found.start()), 0)]


@functools.cache
def path_rules(location: str, key: str) -> tuple[Rule, ...] | str:
    """(glob, pattern, literal prefix in lower case) of each glob of the list `key`, or the reason to
    refuse the call."""
    globs = listed(location, key)
    if isinstance(globs, str):
        return globs
    return tuple((glob, rule(glob), literal_prefix(glob).lower()) for glob in globs)


@functools.cache
def user_home(user: str) -> str | None:
    """The home directory of `user`, or None when there is no such user."""
    try:
        return pwd.getpwnam(user).pw_dir
    except KeyError:
        return None


def expanded(raw: str) -> str:
    """`raw` with a leading `~`, `~user`, `$HOME` or `${HOME}` expanded as the shell expands it."""
    found = HOME_VARIABLE.match(raw)
    if found is not None:
        return HOME + raw[found.end() :]
    if not raw.startswith("~"):
        return raw
    user = raw[1:].partition("/")[0]
    home = HOME if not user else user_home(user)
    if home is None:
        return raw
    return home.rstrip("/") + raw[1 + len(user) :] or "/"


def normal(path: str) -> str:
    """The absolute path `path` with each empty name, `.` and `..` resolved as text."""
    names: list[str] = []
    for name in path.split("/"):
        if name == "..":
            if names:
                names.pop()
        elif name not in ("", "."):
            names.append(name)
    return "/" + "/".join(names)


def kept(path: str) -> str:
    """The absolute path `path` normalised as text: a leading `//` kept, which POSIX leaves to the
    system."""
    return posixpath.normpath(path)


def anchored(raw: str, cwd: str | None) -> str:
    """Expand a home form and join a relative path to `cwd`, keeping components for resolution."""
    path = expanded(raw)
    if not path.startswith("/"):
        if cwd is None:
            raise NeedsCwdError(raw)
        path = cwd + "/" + path
    return path


def absolute(raw: str, cwd: str | None) -> str:
    """`raw` as an absolute, lexically normalised path."""
    return normal(anchored(raw, cwd))


def policy_names(path: str) -> tuple[str, ...]:
    """The lexical and resolved names of an absolute path, keeping either name's restrictions."""
    lexical = normal(path)
    resolved = paths.place(path, "real").text()
    return (lexical,) if resolved == lexical else (lexical, resolved)


def glob_tokens(name: str) -> list[str]:
    """The tokens of the glob name `name`, a text with no `/`, as `glob_automaton` reads them: a
    bracket expression `[…]` that a `]` two characters or more after its `[` closes, an escape `\\x`,
    or one character. The next `]` after each index is found once, so the cost is linear."""
    closes = [len(name)] * (len(name) + 3)
    for index in range(len(name) - 1, -1, -1):
        closes[index] = index if name[index] == "]" else closes[index + 1]
    tokens: list[str] = []
    index = 0
    while index < len(name):
        char = name[index]
        close = closes[index + 2] if char == "[" else len(name)
        end = (
            close + 1
            if close < len(name)
            else index + 2
            if char == "\\" and index + 1 < len(name)
            else index + 1
        )
        tokens.append(name[index:end])
        index = end
    return tokens


def collapsed(word: str) -> str:
    """`word` with each run of `*`, DOT_STAR and DEEP in a name as one of them: DEEP when the run
    holds one, else DOT_STAR when it holds one, else `*`; and a name of more than three `*` only as
    `***`, which zsh reads as any directories below, through a link too. Each matches every text
    that the run matches, so the tests read the word in fewer characters."""
    if not any(span in word for span in ("**", DOT_STAR, DEEP)):
        return word
    names: list[str] = []
    for name in word.split("/"):
        if len(name) > len(STARS) and not name.strip("*"):
            names.append(STARS)
            continue
        if not any(span in name for span in ("**", DOT_STAR, DEEP)) or name in ("**", STARS):
            names.append(name)
            continue
        out: list[str] = []
        run: set[str] = set()
        for token in [*glob_tokens(name), ""]:
            if token in SPANS:
                run.add(token)
                continue
            if run:
                out.append(DEEP if DEEP in run else DOT_STAR if DOT_STAR in run else "*")
                run = set()
            out.append(token)
        names.append("".join(out))
    return "/".join(names)


def shortest(name: str) -> int:
    """A bound from below of the fewest characters of a name that the glob name `name` matches, in
    which a `*` or a DOT_STAR matches none and any other token one: exact for a name with a `[` and a
    `]` after it, else its length less its `*`, DOT_STAR and `\\`, a count that costs no tokens."""
    if "[" not in name or "]" not in name[name.find("[") :]:
        return len(name) - name.count("*") - name.count(DOT_STAR) - name.count("\\")
    return sum(token not in SPANS for token in glob_tokens(name))


def fitted(word: str) -> int:
    """What the textual test can read of the glob word `word`, collapsed: NO_NAME when one of its
    names matches no name of NAME_MAX bytes or fewer, since the shortest text that it matches is
    longer; else TOO_LONG when a name from its first glob name on is longer than LONGEST_NAME
    characters; else FITS. A DEEP, which matches a `/` too, ends a name, and a name that holds a `$`
    or a backquote can expand to a shorter text or to a `/`, so it can match a name."""
    long = glob = False
    for name in word.replace(DEEP, "/").split("/"):
        glob = glob or WILDCARD.search(name) is not None
        if len(name) > NAME_MAX and "$" not in name and "`" not in name and shortest(name) > NAME_MAX:
            return NO_NAME
        long = long or (glob and len(name) > LONGEST_NAME)
    return TOO_LONG if long else FITS


type NameMatcher = Callable[[str], bool]


def no_name(_name: str) -> bool:
    """The prefix matcher for a glob that cannot match any filename (NO_NAME)."""
    return False


def match_runs(runs: tuple[re.Pattern[str], ...], name: str, *, dotall: bool) -> bool:
    """Match fixed-width runs separated by stars. Keep only the reachable positions after each
    run, merging all ways of reaching a position. Each run tries each position at most once."""
    first = runs[0].match(name)
    if first is None:
        return False
    ends = {first.end()}
    for run in runs[1:]:
        following: set[int] = set()
        star = False
        for at in range(min(ends), len(name) + 1):
            star = at in ends or (star and (dotall or name[at - 1] != "\n"))
            if star and (found := run.match(name, at)) is not None:
                following.add(found.end())
        if not following:
            return False
        ends = following
    return len(name) in ends


def compile_name(pieces: list[str | None], *, leading: bool, flags: re.RegexFlag) -> NameMatcher | None:
    """Compile fixed-width pieces separated by stars (None), with a direct regex for a name
    with at most one star, where there is no competing repetition to backtrack into."""
    runs: list[list[str]] = [[]]
    try:
        for piece in pieces:
            if piece is None:
                if runs[-1] or len(runs) == 1:
                    runs.append([])
            else:
                if piece.startswith("["):
                    # A malformed class must not consume syntax from a later piece.
                    re.compile(piece, flags)
                runs[-1].append(piece)
        runs[0].insert(0, "" if leading else r"(?!\.)")
        patterns = ["".join(run) for run in runs]
        stars = len(patterns) - 1
        if stars <= 1:
            simple = re.compile(".*".join(patterns), flags)
            return lambda name: simple.fullmatch(name) is not None
        compiled = tuple(re.compile(pattern, flags) for pattern in patterns)
        return functools.partial(match_runs, compiled, dotall=bool(flags & re.DOTALL))
    except re.error:
        return None


def segment_glob(segment: str) -> NameMatcher | None:
    """The shell glob `segment`, one name of a path, as a pattern that ignores case: `*` any text, a
    leading dot too, `?` one character, `[…]` a bracket expression, `\\x` the character x, DOT_STAR
    any text. None for a segment that it cannot read, a brace expansion, a DEEP and a bracket
    expression that holds a `[`, as `[[:lower:]]`, included, which then reaches every name."""
    out: list[str | None] = []
    index = 0
    while index < len(segment):
        char = segment[index]
        end = segment.find("]", index + 2) if char == "[" else -1
        if char == "\\" and index + 1 < len(segment):
            out.append(re.escape(segment[index + 1]))
            index += 1
        elif char in ("{", DEEP) or (end >= 0 and "[" in segment[index + 1 : end]):
            return None
        elif char in ("*", "?", DOT_STAR):
            out.append("." if char == "?" else None)
        elif end >= 0:
            body = segment[index + 1 : end]
            out.append("[" + ("^" + body[1:] if body.startswith("!") else body).replace("\\", "\\\\") + "]")
            index = end
        else:
            out.append(re.escape(char))
        index += 1
    return compile_name(out, leading=True, flags=re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class Test:
    """The characters that one move of an automaton reads: those of `chars` and `ranges`, or, when
    `negated`, every other one; a `/` only when `slash`."""

    chars: frozenset[str] = frozenset()
    ranges: tuple[tuple[str, str], ...] = ()
    negated: bool = False
    slash: bool = False

    def admits(self, char: str) -> bool:
        """Whether the move reads `char`."""
        if char == "/":
            return self.slash
        inside = char in self.chars or any(low <= char <= high for low, high in self.ranges)
        return inside != self.negated


# Any character of a name, any character, and no character.
NAME = Test(negated=True)
ANY = Test(negated=True, slash=True)
NEVER_TEST = Test()
type Move = tuple[Test, int, int]


@dataclass(frozen=True, slots=True)
class Automaton:
    """A nondeterministic automaton over the characters of a path: the moves of each state on one
    character, (test, next state, kind of LITERAL, WILD and SLASH), and the states that it reaches
    on none; it accepts in `accept`. `heads` are the states at the start of a name."""

    moves: tuple[tuple[Move, ...], ...]
    skips: tuple[tuple[int, ...], ...]
    accept: int
    heads: frozenset[int] = frozenset()


def literal(char: str) -> Move:
    """The test of the literal `char`, with no next state yet (0), and its kind."""
    return Test(frozenset({char}), slash=char == "/"), 0, SLASH if char == "/" else LITERAL


def literal_moves(char: str) -> tuple[Move, ...]:
    """The folded literal move(s) for one glob character."""
    if char == GREEK_SIGMA:
        return ((Test(SIGMA_LOWER), 0, LITERAL),)
    return tuple(literal(piece) for piece in char.lower())


@functools.cache
def non_ascii_folds() -> tuple[tuple[int, ...], tuple[int, ...]]:
    """Sorted non-ASCII code points whose lower-case form is a different single character,
    paired with the folded code points."""
    codes: list[int] = []
    folded: list[int] = []
    for code in range(ASCII_MAX + 1, sys.maxunicode + 1):
        char = chr(code)
        low = char.lower()
        if low != char and len(low) == 1:
            codes.append(code)
            folded.append(ord(low))
    return tuple(codes), tuple(folded)


def folded_range(low: str, high: str) -> list[tuple[str, str]]:
    """The inclusive character range `[low, high]`, expanded in original code-point order and
    folded to lower case for fixed single-character folds; non-1-to-1 folds (`U+0130`, `U+03A3`)
    are added by `bracket()` via `SPECIAL_FOLDS`."""
    if low > high:
        return []
    lo, hi = ord(low), ord(high)
    delta = ord("a") - ord("A")
    out: list[tuple[str, str]] = []
    if lo < ord("A"):
        out.append((low, chr(min(hi, ord("A") - 1))))
    if lo <= ord("Z") and hi >= ord("A"):
        out.append((chr(max(lo, ord("A")) + delta), chr(min(hi, ord("Z")) + delta)))
    if hi > ord("Z"):
        tail_lo = max(lo, ord("Z") + 1)
        out.append((chr(tail_lo), high))
        if hi > ASCII_MAX:
            codes, folded = non_ascii_folds()
            start = bisect.bisect_left(codes, tail_lo)
            stop = bisect.bisect_right(codes, hi)
            if start < stop:
                values = sorted(set(folded[start:stop]))
                run_start = run_end = values[0]
                for value in values[1:]:
                    if value == run_end + 1:
                        run_end = value
                    else:
                        out.append((chr(run_start), chr(run_end)))
                        run_start = run_end = value
                out.append((chr(run_start), chr(run_end)))
    return out


def bracket(body: str) -> Test:
    """The test of the bracket expression `[body]` of a shell glob: a leading `!` or `^` negates
    it, `a-z` is a range expanded in original code-point order before case-folding; one that holds
    a `[`, as `[[:lower:]]`, or a negated bracket covering a non-1-to-1 Unicode fold (`U+0130` or
    `U+03A3`), reads any character of a name."""
    negated = body[:1] in ("!", "^")
    body = body[1:] if negated else body
    if "[" in body:
        return NAME
    chars: set[str] = set()
    ranges: list[tuple[str, str]] = []
    index = 0
    while index < len(body):
        if index + 2 < len(body) and body[index + 1] == "-":
            low, high = body[index], body[index + 2]
            ranges.extend(folded_range(low, high))
            index += 3
        else:
            low = high = body[index]
            folded = low.lower()
            if len(folded) == 1:
                chars.add(folded)
            index += 1
        for special, folded_chars in SPECIAL_FOLDS:
            if low <= special <= high:
                if negated:
                    return NAME
                chars.update(folded_chars)
    return Test(frozenset(chars), tuple(ranges), negated)


class Builder:
    """The states of an automaton while it is built."""

    def __init__(self) -> None:
        self.moves: list[list[Move]] = []
        self.skips: list[list[int]] = []

    def state(self) -> int:
        """A new state, with no moves."""
        self.moves.append([])
        self.skips.append([])
        return len(self.moves) - 1

    def move(self, state: int, found: Move, target: int) -> None:
        """A move of `state` to `target` on the test and kind of `found`."""
        self.moves[state].append((found[0], target, found[2]))

    def built(self, accept: int, heads: frozenset[int] = frozenset()) -> Automaton:
        """The automaton of these states, which accepts in `accept`."""
        return Automaton(
            tuple(tuple(moves) for moves in self.moves), tuple(tuple(s) for s in self.skips), accept, heads
        )


@functools.lru_cache(maxsize=1024)
def glob_automaton(glob: str) -> Automaton:
    """The automaton of the shell glob `glob`, with literals and expanded bracket ranges folded to
    lower case, from the start of a name: `*` any text and `?` one character of a name, `[…]` a
    bracket expression, each a WILD move; DOT_STAR any text of a name and DEEP any text, each a
    DOTTED move; `\\x` the literal x, and a `[` that no `]` of its name closes a literal. The first
    `]` and the first `/` at or after each index are found in one pass from the end, so a glob of
    many `[` costs its length."""
    closes = [len(glob)] * (len(glob) + 3)
    slashes = [len(glob)] * (len(glob) + 1)
    for at in range(len(glob) - 1, -1, -1):
        closes[at] = at if glob[at] == "]" else closes[at + 1]
        slashes[at] = at if glob[at] == "/" else slashes[at + 1]
    build = Builder()
    heads = {0}
    index = 0
    while index < len(glob):
        state = build.state()
        char = glob[index]
        close = closes[index + 2] if char == "[" else len(glob)
        end = close if close < len(glob) and slashes[index] > close else -1
        if char in (DOT_STAR, DEEP):
            build.move(state, (ANY if char == DEEP else NAME, 0, DOTTED), state)
            build.skips[state].append(state + 1)
            if char == DEEP or state in heads:
                heads.update((state, state + 1))
        elif char == "*":
            build.move(state, (NAME, 0, WILD), state)
            build.skips[state].append(state + 1)
        elif char == "?":
            build.move(state, (NAME, 0, WILD), state + 1)
        elif end >= 0:
            build.move(state, (bracket(glob[index + 1 : end]), 0, WILD), state + 1)
            index = end
        else:
            if char == "\\" and index + 1 < len(glob):
                index += 1
                char = glob[index]
            for offset, found in enumerate(literal_moves(char)):
                cur = state if offset == 0 else build.state()
                build.move(cur, found, cur + 1)
            if char == "/":
                heads.add(state + 1)
        index += 1
    return build.built(build.state(), frozenset(heads))


@functools.cache
def rule_automaton(glob: str) -> Automaton:
    """The automaton of the path glob `glob` of a rule, read in lower case as `rule` reads it: `**/`
    no names or any names, `**` any text, `*` any text of a name, `?` one character of a name, a
    trailing `/**` also no text; each other character a literal."""
    glob = glob.lower()
    tail = glob.endswith("/**")
    glob = glob[:-3] if tail else glob
    build = Builder()
    current = build.state()
    index = 0
    while index < len(glob):
        if glob.startswith("**/", index):
            inner, after = build.state(), build.state()
            build.skips[current].append(after)
            build.move(current, (ANY, 0, WILD), inner)
            build.move(current, literal("/"), after)
            build.move(inner, (ANY, 0, WILD), inner)
            build.move(inner, literal("/"), after)
            current, index = after, index + 3
            continue
        after = build.state()
        char = glob[index]
        if glob.startswith("**", index) or char == "*":
            build.move(current, (ANY if glob.startswith("**", index) else NAME, 0, WILD), current)
            build.skips[current].append(after)
            index += 1 if char == "*" and not glob.startswith("**", index) else 2
        else:
            build.move(current, (NAME, 0, WILD) if char == "?" else literal(char), after)
            index += 1
        current = after
    if tail:
        inner, after = build.state(), build.state()
        build.skips[current].append(after)
        build.move(current, literal("/"), inner)
        build.move(inner, (ANY, 0, WILD), inner)
        build.skips[inner].append(after)
        current = after
    return build.built(current)


def closure(automaton: Automaton, states: set[int]) -> set[int]:
    """`states` and each state that the automaton reaches from them on no character."""
    todo = list(states)
    found = set(states)
    while todo:
        for target in automaton.skips[todo.pop()]:
            if target not in found:
                found.add(target)
                todo.append(target)
    return found


def after_text(automaton: Automaton, text: str, start: frozenset[int] | None = None) -> frozenset[int]:
    """The states of `automaton` after it reads `text` from the states `start`, by default from its
    first state."""
    current = closure(automaton, {0}) if start is None else set(start)
    for char in text:
        if not current:
            break
        current = closure(
            automaton,
            {target for s in current for test, target, _kind in automaton.moves[s] if test.admits(char)},
        )
    return frozenset(current)


@functools.lru_cache(maxsize=65536)
def rule_states(glob: str, prefix: str) -> frozenset[int]:
    """The states of the automaton of the rule `glob` after it reads `prefix`, a text that is empty
    or ends with `/`: from the states after the directory of `prefix`, so that the words of one
    directory share the reading of it. A prefix of more than NESTED names is read whole."""
    automaton = rule_automaton(glob)
    if prefix.count("/") > NESTED:
        return after_text(automaton, prefix)
    parent = prefix[: prefix.rfind("/", 0, len(prefix) - 1) + 1]
    if not prefix:
        return after_text(automaton, "")
    return after_text(automaton, prefix[len(parent) :], rule_states(glob, parent))


def candidates(first: Test, second: Test) -> set[str]:
    """Characters among which one lies in both tests whenever one does: each character that either
    names, each end of a range, the characters next to each of them, and one that neither names."""
    found = {"/", ".", "-", "0", OUTSIDE}
    for test in (first, second):
        for char in (*test.chars, *(end for pair in test.ranges for end in pair)):
            code = ord(char)
            found.update(chr(c) for c in (code - 1, code, code + 1) if 0 <= c <= sys.maxunicode)
    return found


@functools.lru_cache(maxsize=4096)
def shared(first: Test, second: Test) -> tuple[str, ...]:
    """The characters of `candidates` that both tests read, found once for each pair of tests, so
    that a glob of many moves of a few kinds tests each pair once."""
    return tuple(char for char in candidates(first, second) if first.admits(char) and second.admits(char))


@functools.cache
def named_glob(name: str, pattern: str) -> bool:
    """Whether the rule named `name` is the path glob `name`, whose pattern is `pattern`: a rule that
    a frontend writes as a regular expression, such as oh-my-pi's OWN_READABLE, is not."""
    return rule(name).pattern == pattern


def overlaps(path: str, glob: str, *, free: bool = False, dots: bool = False) -> bool:
    """Whether the absolute path `path`, which holds a `*`, `?` or `[`, and the path glob `glob` of
    a rule can match one path in which a literal character of `path`, after the directory of its
    first glob character, stands at a literal character of `glob`; a `.` counts only at the start of
    a name. A wildcard of `path` matches no leading dot of a name, as in the shell, unless `dots`.
    So `.e*` and `.en?` reach `**/.env`, and `*`, `*.py` and `build/*` reach no basename rule: a
    glob of wildcards only names no text of a denied name. With `free`, any one path that both
    match does: the full test of a glob whose expansion a listing does not settle. A DOT_STAR or a
    DEEP of `path` matches a leading dot too. The cost is the product of the two automata, once per
    rule, its states after the directory and the glob part (crossing)."""
    first = WILDCARD.search(path)
    if first is None:
        return False
    cut = path.rfind("/", 0, first.start()) + 1
    prefix = path[:cut].lower()
    known = rule_prefix(glob)
    if not (prefix.startswith(known) or known.startswith(prefix)):
        return False
    states = rule_states(glob, prefix)
    return bool(states) and crossing(glob, states, path[cut:], free=free, dots=dots)


def wildcards_only(path: str) -> bool:
    """Whether each name of the glob part of the absolute path `path`, from the name of its first
    glob character on, is made of wildcards alone (glob_tokens): `*`, `?`, a bracket expression,
    DOT_STAR and DEEP, as `*`, `?*` and `[a-z]*`. Such a glob names no text of a denied name, so
    the anchored test of `overlaps` passes it."""
    first = WILDCARD.search(path)
    if first is None:
        return False
    cut = path.rfind("/", 0, first.start()) + 1
    return all(
        piece in SPANS or piece == "?" or (piece.startswith("[") and piece.endswith("]"))
        for name in path[cut:].replace(DEEP, "/").split("/")
        for piece in glob_tokens(name)
    )


@functools.cache
def rule_prefix(glob: str) -> str:
    """The literal prefix of the rule `glob` in lower case, which starts each path that it matches,
    so that `overlaps` passes a path whose directory before its glob part neither starts with it
    nor is a start of it."""
    return literal_prefix(glob).lower()


@functools.lru_cache(maxsize=65536)
def crossing(glob: str, states: frozenset[int], text: str, *, free: bool = False, dots: bool = False) -> bool:
    """Whether the automaton of the rule `glob`, from `states`, and that of the glob part `text` of a
    path, from the start of a name, accept one text, as `overlaps` says: anchored from the start
    when `free`, a WILD move at a leading dot when `dots`."""
    rule = rule_automaton(glob)
    tail = glob_automaton(text)
    todo = [(0, state, True, free) for state in states]
    seen = set(todo)
    while todo:
        at, state, fresh, anchored = todo.pop()
        if anchored and at == tail.accept and state == rule.accept:
            return True
        following = [(target, state, fresh, anchored) for target in tail.skips[at]]
        following += [(at, target, fresh, anchored) for target in rule.skips[state]]
        for test, target, kind in tail.moves[at]:
            for other, then, other_kind in rule.moves[state]:
                for char in shared(test, other):
                    if (
                        fresh
                        and char == "."
                        and kind != DOTTED
                        and not (dots and kind == WILD)
                        and (kind != LITERAL or at not in tail.heads)
                    ):
                        continue
                    anchor = anchored or (kind == other_kind == LITERAL and (char != "." or fresh))
                    following.append((target, then, char == "/", anchor))
        for item in following:
            if item not in seen:
                seen.add(item)
                todo.append(item)
    return False


@dataclass(frozen=True, slots=True)
class Disk:
    """How the check reads a glob path of a call: with `by_segment`, its cut path as reaching only
    the names that its glob segment matches (segment_glob); when it `expands`, as the shell expands
    it against the file system (on_disk), a relative one in the working `directories`, None when the
    check cannot place them (directories), a wildcard matching a leading dot when `dots` (DOTS);
    `loose` when a listing cannot settle the expansion of the word, as after a part that can write
    into its directory first (Word); `spent`, the characters of glob parts that the textual test
    has read in the call, or None for no bound of the call (spent_on)."""

    by_segment: bool = False
    expands: bool = False
    directories: tuple[str, ...] | None = None
    dots: bool = False
    loose: bool = False
    spent: list[int] | None = None


def is_directory(path: str) -> bool:
    """Whether `path` is a directory (paths.is_directory), not asked below a parent that is none,
    so that the words of one missing directory cost one question; a path of more than NESTED names,
    or with a `..`, is asked whole."""
    parent = posixpath.dirname(path.rstrip("/"))
    whole = parent in ("", "/", path) or path.count("/") > NESTED or ".." in path.split("/")
    return (whole or is_directory(parent)) and paths.is_directory(path)


def bracket_pattern(body: str) -> str:
    """The bracket expression `[body]` of a shell glob as a regular expression: a leading `!` or `^`
    negates it, `a-z` is a range; one that holds a `[`, as `[[:lower:]]`, any character."""
    negated = body[:1] in ("!", "^")
    body = body[1:] if negated else body
    if "[" in body:
        return "."
    out: list[str] = []
    index = 0
    while index < len(body):
        if index + 2 < len(body) and body[index + 1] == "-":
            out.append(re.escape(body[index]) + "-" + re.escape(body[index + 2]))
            index += 3
        else:
            out.append(re.escape(body[index]))
            index += 1
    return "[" + ("^" if negated else "") + "".join(out) + "]"


@functools.lru_cache(maxsize=4096)
def name_pattern(segment: str, *, dots: bool) -> NameMatcher | None:
    """The shell glob `segment`, one name of a path, as a pattern that ignores case, as the shell
    matches it against the names of a directory: `*` and DOT_STAR any text, `?` one character, `[…]`
    a bracket expression, `\\x` the character x; a wildcard matches no leading dot unless `dots`, or
    the segment starts with a `.` or a DOT_STAR. None for a segment that it cannot read."""
    out: list[str | None] = []
    index = 0
    while index < len(segment):
        char = segment[index]
        end = segment.find("]", index + 2) if char == "[" else -1
        if char == "\\" and index + 1 < len(segment):
            out.append(re.escape(segment[index + 1]))
            index += 1
        elif char in ("*", DOT_STAR):
            out.append(None)
        elif char == "?":
            out.append(".")
        elif end >= 0:
            out.append(bracket_pattern(segment[index + 1 : end]))
            index = end
        else:
            out.append(re.escape(char))
        index += 1
    leading = dots or segment.startswith((".", "\\.", DOT_STAR))
    return compile_name(out, leading=leading, flags=re.IGNORECASE | re.DOTALL)


def walked(start: str, pattern: list[str], budget: list[int], *, dots: bool) -> list[str] | None:
    """The paths below the directory `start` that the names of `pattern` match, as the shell expands
    them: `**` and `***` any one name, as bash without `globstar` reads them, and any directories
    below, `***` also through a link; ALL_DEPTHS any directories below, through a link and hidden
    ones included, each to DEPTH names; `.`, `..` and an empty name the directory itself or
    its parent; any other name each entry that `name_pattern` matches, also `.` and `..` for a name
    that starts with a `.`, and a directory where more names follow. None when a name cannot be
    read, a directory cannot be listed, the listings pass `budget`, or a `**` passes DEPTH."""
    found: list[str] = []
    todo = [(start.rstrip("/"), 0, 0)]
    while todo:
        directory, index, depth = todo.pop()
        if index == len(pattern):
            found.append(directory or "/")
            continue
        segment = pattern[index]
        if segment in ("", ".", ".."):
            todo.append((directory + ("/" + segment if segment else ""), index + 1, depth))
            continue
        recursive = segment in ("**", "***", ALL_DEPTHS)
        matcher = None if segment == ALL_DEPTHS else name_pattern("*" if recursive else segment, dots=dots)
        if recursive:
            todo.append((directory, index + 1, depth))
            if depth >= DEPTH:
                return None
        elif matcher is None:
            return None
        entries = paths.typed_entries(directory or "/", LISTED)
        budget[0] -= len(entries or ())
        if entries is None or budget[0] < 0:
            return None
        last = index + 1 == len(pattern)
        if matcher is not None and segment.startswith((".", "\\.")):
            todo.extend((directory + "/" + name, index + 1, depth) for name in (".", "..") if matcher(name))
        for name, is_dir, itself in entries:
            hidden = segment == ALL_DEPTHS or dots or not name.startswith(".")
            if recursive and (itself if segment == "**" else is_dir) and hidden:
                todo.append((directory + "/" + name, index, depth + 1))
            if matcher is not None and matcher(name) and (last or is_dir):
                todo.append((directory + "/" + name, index + 1, depth))
    return found


def on_disk(raw: str, disk: Disk, *, wide: bool) -> tuple[list[str], int]:
    """(the paths that the shell's expansion of the glob word `raw` gives against the file system,
    as `walked` finds them, how far the listing settles that expansion: SETTLED, LOOSE or
    UNLISTED), from the directory before its first glob name: for a relative word, in each of
    `disk.directories`; for a word that the call reads below (`wide`), in any directory below that
    one, as a program that reads below matches it, and a wildcard matches a leading dot. It gives
    none, and the expansion is UNLISTED, for a word with a `$` that is left, before its first glob
    name or in its glob part, and in a directory before the glob name that `walked` cannot list
    within LISTED entries; it gives none, and the expansion is LOOSE, for a word with a backquote,
    a DEEP or a `~` left, a relative word with no directories, and in a directory before the glob
    name that is no
    directory: the glob expands to nothing there unless a part before it makes the directory, which
    the rule of a part that can write covers. Of a wide word, the expansion is the shell's, in that
    directory alone: a program's walk below that passes LISTED leaves it settled."""
    path = expanded(raw)
    names = path.split("/")
    first = next((index for index, name in enumerate(names) if WILDCARD.search(name)), None)
    if first is None:
        return [], SETTLED
    lead = "/".join(names[:first])
    if "$" in lead or "$" in "/".join(names[first:]):
        return [], UNLISTED
    if path.startswith("~") or any(char in path for char in ("`", DEEP)):
        return [], LOOSE
    if path.startswith("/"):
        starts = [lead or "/"]
    elif disk.directories is None:
        return [], LOOSE
    else:
        starts = [directory + "/" + lead if lead else directory for directory in disk.directories]
    pattern = [ALL_DEPTHS, *names[first:]] if wide else names[first:]
    budget = [LISTED]
    found: list[str] = []
    state = SETTLED
    for start in starts:
        if not is_directory(start):
            state = max(state, LOOSE)
            continue
        listed = walked(start, pattern, budget, dots=disk.dots or wide)
        whole = walked(start, names[first:], [LISTED], dots=disk.dots) if wide else listed
        state = state if whole is not None else UNLISTED
        found.extend((listed if listed is not None else whole) or ())
    return found, state


def spent_on(shape: str, glob: int, spent: list[int] | None) -> str | None:
    """The reason to refuse the glob word `shape`, whose first glob character is at `glob`, before
    the textual test reads it: its glob part, from the name of that character on, is longer than
    GLOB_PART, or the glob parts of the call, counted in `spent`, pass GLOB_TOTAL. None when the
    test may read it."""
    part = len(shape) - shape.rfind("/", 0, glob) - 1
    if part > GLOB_PART:
        return (
            f"{shape[:SHOWN]}… holds a glob part of {part} characters, longer than the {GLOB_PART} that "
            "the check reads"
        )
    if spent is not None:
        spent[0] += part
        if spent[0] > GLOB_TOTAL:
            return (
                f"the glob words of the call, up to {shape[:SHOWN]}, hold more than the {GLOB_TOTAL} "
                "characters of glob parts that the check reads"
            )
    return None


def free_texts(shape: str, cwd: str | None) -> list[str]:
    """The absolute globs that the full test reads for the glob word `shape`: the word with each
    variable that is left (VARIABLE) as DEEP, any text; a word that starts with one as a path below
    `/`, since the variable can hold an absolute path."""
    if VARIABLE.search(shape) is None:
        return [absolute(shape, cwd)]
    deep = VARIABLE.sub(DEEP, shape)
    return ["/" + deep] if VARIABLE.match(shape) else [absolute(deep, cwd)]


def other_targets(raw: str, cwd: str | None, disk: Disk) -> list[str]:
    """Targets reached through aliases from other possible shell directories. These directories
    are an overestimate, so do not reinterpret the lexical operands of the moves themselves."""
    return (
        []
        if raw.startswith("/")
        else [
            name
            for base in disk.directories or ()
            if base != cwd
            for name in policy_names(anchored(raw, base))[1:]
        ]
    )


def refused_path(
    raw: str, cwd: str | None, named: tuple[str, tuple[Rule, ...]], *, wide: bool, disk: Disk | None = None
) -> str | None:
    """The reason that the rules of `named`, (the name of the list, its rules), refuse the path
    `raw`, or None. A path with a glob character is checked as it is, against each rule as a glob
    (overlaps), and again cut to its directory before the first glob character, which is wide.
    When `disk` expands it, a glob path is also expanded against the file system (on_disk), and
    each path that it gives is checked: the expansion adds refusals to the textual test and removes
    none. Both read the glob collapsed; a glob that matches no name (NO_NAME) needs neither, and
    one whose name is too long for the textual test (TOO_LONG), or whose glob part is too long for
    it alone or with the glob words of the call before it (spent_on), is refused (fitted). The
    textual test is the full one (`overlaps` with `free`, free_texts) for a glob whose expansion
    the listing does not settle (on_disk), and for a glob of wildcards only (wildcards_only) that
    `disk` reads as loose; a wildcard matches a leading dot there when `disk.dots`. A wide path,
    one that the call reads below, is refused when it holds the literal prefix of an absolute rule;
    with `disk.by_segment`, the cut path holds only the prefixes whose name below it the glob
    segment matches (segment_glob), none for a glob that matches no name."""
    kind, rules = named
    disk = disk or Disk()
    raw = expanded(raw)
    target = absolute(raw, cwd)
    shape = collapsed(raw)
    glob = GLOB.search(shape)
    fit = FITS if glob is None else fitted(shape)
    if fit == TOO_LONG:
        return (
            f"{target[:SHOWN]}… holds a glob name longer than {LONGEST_NAME} characters, which the check "
            "does not read"
        )
    costly = spent_on(shape, glob.start(), disk.spent) if glob is not None and fit == FITS else None
    if costly is not None:
        return costly
    found, settled = (
        on_disk(shape, disk, wide=wide)
        if disk.expands and glob is not None and fit == FITS
        else ([], SETTLED)
    )
    names: list[tuple[str, bool, NameMatcher | None]] = [(target, wide, None)]
    concrete: list[tuple[str, bool, NameMatcher | None]] = [(path, wide, None) for path in found]
    concrete.append((anchored(raw, cwd), wide, None))
    if glob is not None:
        cut = shape.rfind("/", 0, glob.start())
        after = shape.find("/", glob.start())
        segment = None
        if disk.by_segment:
            segment = (
                no_name
                if fit == NO_NAME
                else segment_glob(shape[cut + 1 : len(shape) if after < 0 else after])
            )
        directory = (shape[:cut] or "/") if cut >= 0 else "."
        concrete.append((anchored(directory, cwd), True, segment))
    names.extend(
        (name, reads_below, segment)
        for spelling, reads_below, segment in dict.fromkeys(concrete)
        for name in policy_names(spelling)
    )
    names.extend((name, wide, None) for name in other_targets(raw, cwd, disk))
    for path, reads_below, segment in dict.fromkeys(names):
        under = "/" if path == "/" else path.lower() + "/"
        for name, pattern, prefix in rules:
            if pattern.fullmatch(path):
                return f"{path} matches the {kind} rule {name}"
            if (
                reads_below
                and prefix.startswith(under)
                and (segment is None or segment(prefix[len(under) :].split("/")[0]))
            ):
                return (
                    f"the call reads below {path}, which holds {prefix}, which the {kind} rule {name} covers"
                )
    if glob is not None and fit == FITS:
        shaped = absolute(shape, cwd)
        loose = settled == LOOSE or disk.loose
        free = disk.expands and (settled == UNLISTED or (loose and wildcards_only(shaped)))
        for text in free_texts(shape, cwd) if free else [shaped]:
            for name, pattern, _prefix in rules:
                if named_glob(name, pattern.pattern) and overlaps(text, name, free=free, dots=disk.dots):
                    unlisted = ", and the check cannot list what it expands to" if free else ""
                    return f"{target} can match a name that the {kind} rule {name} covers{unlisted}"
    return None


@dataclass(frozen=True, slots=True)
class ProgramGlob:
    """A pattern that a program matches itself against the paths below its start directories
    (program_globs): its text, `pattern`; its `syntax`, a shell glob ("glob"), a text that the path
    holds ("fixed"), or none, which matches every path ("every"); its `target`, what it matches:
    the name of a path ("name"), the path as the program shows it, from the start directory as the
    command names it ("shown"), the path below the start directory ("relative"), or the absolute
    path ("absolute"); and `starts`, the start directories as the command names them, each
    variable resolved where its value is known (resolved)."""

    pattern: str
    syntax: str
    target: str
    starts: tuple[str, ...]


@functools.lru_cache(maxsize=256)
def glob_steps(pattern: str) -> tuple[Test | None, ...]:
    """The steps of the glob `pattern` as a program matches it, in lower case (stepped): None for a
    `*`, and for any other token of `glob_tokens` the test of one character: `?` any character, a
    bracket expression its characters, `\\x` and any other character itself; each also a `/`."""
    steps: list[Test | None] = []
    for piece in glob_tokens(pattern):
        if piece == "*":
            steps.append(None)
        elif piece == "?":
            steps.append(ANY)
        elif piece[0] == "[" and piece[-1] == "]":
            steps.append(replace(bracket(piece[1:-1]), slash=True))
        elif piece[-1] == GREEK_SIGMA:
            steps.append(Test(SIGMA_LOWER, slash=True))
        else:
            steps.extend(Test(frozenset({char}), slash=True) for char in piece[-1].lower())
    return tuple(steps)


def stepped(steps: tuple[Test | None, ...], text: str) -> bool:
    """Whether the glob `steps` (glob_steps) matches all of `text`, a `*` any text: one pass that
    goes back only to the last `*`, so the cost is at most the product of the two lengths."""
    at = step = 0
    star, mark = -1, 0
    while at < len(text):
        test = steps[step] if step < len(steps) else NEVER_TEST
        if test is None:
            star, mark, step = step, at, step + 1
        elif test.admits(text[at]):
            at, step = at + 1, step + 1
        elif star >= 0:
            mark += 1
            at, step = mark, star + 1
        else:
            return False
    return all(test is None for test in steps[step:])


def program_items(pattern: str) -> list[str] | None:
    """The glob `pattern` and each item of its expansions, as rg and fd read a brace `{a,b}`, so
    that the walk and the full test match no fewer paths than the program; None for a pattern whose
    expansion is too large (TooLargeError) or gives more than PROGRAM_ITEMS items, each of which
    the walk would match against every path, which is then read as one that matches every path."""
    try:
        items = list(dict.fromkeys((pattern, *expansions(pattern))))
    except TooLargeError:
        return None
    return items if len(items) <= PROGRAM_ITEMS else None


def program_matcher(glob: ProgramGlob) -> Callable[[str], bool]:
    """Whether a path text, as `glob.target` gives it, matches the pattern of `glob`, as its program
    matches it, case ignored, so that it matches no fewer paths: a glob's `*` and `?` match a
    leading dot and a `/` too, each item of its braces is matched too (program_items), and a glob
    of a relative path that starts with `**/` also matches without it."""
    items = program_items(glob.pattern) if glob.syntax == "glob" else []
    if glob.syntax == "every" or items is None:
        return lambda _text: True
    if glob.syntax == "fixed":
        fixed = glob.pattern.lower()
        return lambda text: fixed in text.lower()
    texts = [item.lstrip("/") for item in items] if glob.target == "relative" else items
    if glob.target == "relative":
        texts = [*texts, *(text[3:] for text in texts if text.startswith("**/"))]
    steps = [glob_steps(text) for text in texts]
    return lambda text: any(stepped(each, text.lower()) for each in steps)


def program_paths(start: str, shown: str, glob: ProgramGlob, budget: list[int]) -> list[str] | None:
    """The paths at and below the start directory `start`, which the command names `shown`, that
    the pattern of `glob` matches (program_matcher), as its program walks them: links followed and
    hidden names included, by each path that reaches a directory, but a link to a directory above
    it, to DEPTH names below `start`; a start that is no directory is the one path. None when a
    directory cannot be listed or holds more than WALKED entries, which lowers `budget` by
    WALKED + 1, the walk passes DEPTH, or the listings pass `budget`."""
    matches = program_matcher(glob)

    def target(path: str, display: str, relative: str) -> str:
        """The text of the path that the pattern matches."""
        if glob.target == "name":
            return path.rsplit("/", 1)[-1]
        if glob.target == "absolute":
            return normal(path)
        return display if glob.target == "shown" else relative

    found = [start] if matches(target(normal(start), shown, "")) else []
    if not is_directory(start):
        return found
    # A directory is walked by each path that reaches it, so that a pattern of the path, as
    # `-path '*/keys/*'`, meets the path that the program shows, also after a link to it.
    above: frozenset[tuple[int, int]] = frozenset()
    todo = [(start.rstrip("/"), shown.rstrip("/") or shown, "", 0, above)]
    while todo:
        directory, display, relative, depth, above = todo.pop()
        key = paths.identity(directory or "/")
        if key in above:
            continue
        inside = above if key is None else above | {key}
        entries = paths.typed_entries(directory or "/", WALKED)
        # A directory past the cap has had WALKED + 1 entries read, which count too, so that starts
        # past it cannot list without bound; one that cannot be listed counts as such.
        budget[0] -= WALKED + 1 if entries is None else len(entries)
        if entries is None or budget[0] < 0:
            return None
        for name, is_dir, _itself in entries:
            path, inner, looked = f"{directory}/{name}", f"{relative}/{name}".lstrip("/"), f"{display}/{name}"
            if matches(target(path, looked, inner)):
                found.append(path)
            if is_dir:
                if depth >= DEPTH:
                    return None
                todo.append((path, looked, inner, depth + 1, inside))
    return found


def program_free_texts(glob: ProgramGlob, bases: list[str]) -> list[str]:
    """The absolute globs that the full test reads for the program glob `glob` below each directory
    of `bases`: the start itself and any descendant for a pattern of every path, any name below
    it for a pattern whose braces expand too far, any name that holds the text of a fixed one; a glob
    of a path with each
    `*` and `?` as DEEP, any text, after any text below the directory; for a glob, each item of its
    braces too (program_items)."""
    if glob.syntax == "every":
        return [text for base in bases for text in (base, base.rstrip("/") + "/" + DEEP)]
    items = program_items(glob.pattern) if glob.syntax == "glob" else []
    if items is None:
        names = [DOT_STAR]
    elif glob.syntax == "fixed":
        names = [DOT_STAR + re.sub(r"([*?\[\\])", r"\\\1", glob.pattern) + DOT_STAR]
    else:
        names = items
    if glob.syntax == "glob" and items is not None and glob.target != "name":
        patterns = [
            "".join(DEEP if token in ("*", "?") else token for token in glob_tokens(item)) for item in items
        ]
        return [f"{base}/{DEEP}{pattern}" for base in bases for pattern in patterns]
    return [text for base in bases for name in names for text in (f"{base}/{name}", f"{base}/{DEEP}/{name}")]


def program_starts(glob: ProgramGlob, disk: Disk) -> tuple[list[tuple[str, str]], list[str]]:
    """(each start directory of `glob` that the check places and that exists, as an absolute path
    and as the command names it, a relative one in each of `disk.directories`; the directories
    below which the pattern gets the full test: "/" DEEP, any directory, for each start that the
    check cannot place, one with a variable that is left, a substitution or a `~user` that is no
    user; and, for a pattern of wildcards alone, a relative start after a move that the check
    cannot place, as "/" DEEP, and a start that does not exist, where a glob word gets the full
    test too)."""
    placed: list[tuple[str, str]] = []
    unplaced: list[str] = []
    alone = glob.syntax == "every" or (glob.syntax == "glob" and wildcards_only("/" + glob.pattern))
    for start in glob.starts:
        text = expanded(start)
        if any(char in text for char in "$`") or text.startswith("~"):
            unplaced.append("/" + DEEP)
        elif text.startswith("/"):
            placed.append((text, text))
        elif disk.directories is None:
            unplaced.extend(["/" + DEEP] if alone else [])
        else:
            shown = text[2:] if isinstance(start, LiteralTilde) else text
            placed.extend((directory + "/" + text, shown) for directory in disk.directories)
    starts = [(path, shown) for path, shown in placed if paths.names_file(path)]
    if alone:
        unplaced.extend(
            name for path, _shown in placed if not paths.names_file(path) for name in policy_names(path)
        )
    return starts, unplaced


def program_refused(
    glob: ProgramGlob,
    disk: Disk,
    named: tuple[str, tuple[Rule, ...]],
    spent: list[int] | None,
    left: list[int],
) -> str | None:
    """The reason that the rules of `named` refuse a path that the program glob `glob` reaches, or
    None. Each start directory that the check places (program_starts) is walked as its program
    walks it (program_paths), within WALKED entries in all and within the entries `left` to the
    walks of the call, which it lowers, and each path that the pattern matches is checked. Where
    the walk does not settle what the program matches, a start that it cannot place, or a cap or
    DEPTH reached, the pattern gets the full textual test below that start, or below any directory
    (program_free_texts); below a start that does not exist, only a pattern of wildcards alone gets
    it (program_starts)."""
    kind, rules = named
    costly = spent_on(glob.pattern, 0, spent)
    if costly is not None:
        return costly
    starts, bases = program_starts(glob, disk)
    allowed = min(WALKED, left[0])
    budget = [allowed]
    for start, shown in dict.fromkeys(starts):
        found = program_paths(start, shown, glob, budget) if budget[0] > 0 else None
        if found is None:
            bases.extend(policy_names(start))
        for path in found or ():
            for checked in policy_names(path):
                for name, pattern, _prefix in rules:
                    if pattern.fullmatch(checked):
                        return (
                            f"{checked} matches the {kind} rule {name}, "
                            "and the command's own pattern reaches it"
                        )
    left[0] = max(0, left[0] - (allowed - budget[0]))
    for text in program_free_texts(glob, list(dict.fromkeys(bases))):
        shape = collapsed(text)
        if fitted(shape) == TOO_LONG:
            return (
                f"{shape[:SHOWN]}… holds a glob name longer than {LONGEST_NAME} characters, which the check "
                "does not read"
            )
        literal = not WILDCARD.search(shape)
        for name, pattern, _prefix in rules:
            if literal and glob.syntax == "every" and pattern.fullmatch(shape):
                return f"{shape} matches the {kind} rule {name}, and the command's walk may reach it"
            if named_glob(name, pattern.pattern) and overlaps(shape, name, free=True, dots=True):
                return (
                    f"the command's walk may reach the {kind} rule {name}, and the check cannot list it"
                    if glob.syntax == "every"
                    else f"the command's own pattern {glob.pattern[:SHOWN]} can match a name that the {kind} "
                    f"rule {name} covers, and the check cannot list what it reaches"
                )
    return None


def option_words(
    arguments: list[str], short: frozenset[str], long: frozenset[str]
) -> tuple[list[tuple[str, str, int]], list[tuple[str, int]]]:
    """(each option of `arguments` with its value and the index of the word that holds the value,
    each operand with its index), as a program reads them: a long option takes its value after a
    `=`, or as the next word when it is one of `long`; a cluster of short options ends at the
    first of `short`, whose value is the rest of the word, a `=` before it dropped, as rg and fd
    read `-g=x`, or the next word; `--` ends the options."""
    options: list[tuple[str, str, int]] = []
    operands: list[tuple[str, int]] = []
    index, ended = 0, False
    while index < len(arguments):
        word = arguments[index]
        if ended or not word.startswith("-") or word == "-":
            operands.append((word, index))
        elif word == "--":
            ended = True
        elif word.startswith("--"):
            name, equals, value = word.partition("=")
            if not equals and name in long and index + 1 < len(arguments):
                index += 1
                value = arguments[index]
            options.append((name, value, index))
        else:
            for at in range(1, len(word)):
                letter = "-" + word[at]
                if word[at] not in short:
                    options.append((letter, "", index))
                    continue
                if at + 1 == len(word) and index + 1 < len(arguments):
                    index += 1
                    options.append((letter, arguments[index], index))
                else:
                    options.append((letter, word[at + 1 :].removeprefix("="), index))
                break
        index += 1
    return options, operands


def find_globs(arguments: list[str]) -> list[tuple[ProgramGlob, int]]:
    """The path selection of `find` (program_globs). A conjunction of positive name and path
    tests, with implicit printing or a trailing print, can restrict the selection. For any other
    expression, check every path below the starts: a test may be negated, in a different branch,
    or evaluated after an action. With no expression, the implicit print selects every path.
    """
    index = 0
    starts: list[str] = []
    while index < len(arguments):
        word = arguments[index]
        if word in FIND_LEADING or (word.startswith("-O") and word[2:].isdigit()):
            index += 1
        elif word in ("-D", "-f") and index + 1 < len(arguments):
            if word == "-f":
                starts.append(arguments[index + 1])
            index += 2
        elif word == "--":
            index += 1
            break
        else:
            break
    while (
        index < len(arguments)
        and not arguments[index].startswith("-")
        and arguments[index] not in ("(", "!", ")", ",")
    ):
        starts.append(arguments[index])
        index += 1
    roots = tuple(starts or ["."])
    # An expanded start can select directories below paths that are not present in the text.
    if any(re.search(r"[*?\[{]", start) for start in roots):
        roots = ("$",)
    expression = arguments[index:]
    found: list[tuple[ProgramGlob, int]] = []
    while index + 1 < len(arguments) and arguments[index] in FIND_TESTS:
        pattern = arguments[index + 1]
        if re.search(r"[$`\[]", pattern) or (
            not isinstance(pattern, Quoted) and re.search(r"[*?{}~]", pattern)
        ):
            break
        found.append((ProgramGlob(pattern, "glob", FIND_TESTS[arguments[index]], roots), index + 1))
        index += 2
    if found and (
        index == len(arguments) or (arguments[index] in FIND_PRINT and index == len(arguments) - 1)
    ):
        return found
    if any(word == "-files0-from" or word.startswith("-files0-from=") for word in expression):
        # The list may name any path. The guard does not read it or consume stdin.
        roots = ("$",)
    return [(ProgramGlob("", "every", "shown", roots), -1)]


def tree_globs(arguments: list[str]) -> list[tuple[ProgramGlob, int]]:
    """The patterns of the `tree` with the words `arguments` (program_globs): each alternative of
    a `-P`, which tree separates with `|`, a glob of the name; the starts are its operands, `.` when
    there is none."""
    options, operands = option_words(arguments, TREE_SHORT, TREE_LONG)
    starts = tuple(word for word, _index in operands) or (".",)
    return [
        (ProgramGlob(item, "glob", "name", starts), index)
        for name, value, index in options
        if name == "-P"
        for item in value.split("|")
        if item
    ]


def search_globs(arguments: list[str], *, ripgrep: bool) -> list[tuple[ProgramGlob, int]]:
    """The globs of the `rg` (`ripgrep`) or the `grep` with the words `arguments`
    (program_globs): rg's positive `-g`, `--glob` and `--iglob`, and grep's `--include` when
    it limits unmatched files. A recursive search without an inclusion constraint matches
    every path, because exclusions and ignore rules do not narrow the guard's check.
    The starts are the path operands other than stdin, or `.` for an implicit recursive start."""
    if ripgrep and arguments == ["--type-list"]:
        return []
    options, operands = option_words(
        arguments, *((RG_SHORT, RG_LONG) if ripgrep else (GREP_SHORT, GREP_LONG))
    )
    names = {name for name, _value, _index in options}
    given = bool(names & {"-e", "--regexp", "-f", "--file"}) or (ripgrep and "--files" in names)
    below = (
        ripgrep
        or bool(names & {"-r", "-R", "--recursive", "--dereference-recursive"})
        or any(
            name in {"-d", "--directories"} and value and "recurse".startswith(value)
            for name, value, _index in options
        )
    )
    roots = operands[0 if given else 1 :]
    starts = tuple(word for word, _index in roots if word != "-") if roots else ((".",) if below else ())
    if not starts:
        return []
    taken = {"-g", "--glob", "--iglob"} if ripgrep else {"--include"}
    globs = [
        (ProgramGlob(value, "glob", "relative" if "/" in value else "name", starts), index)
        for name, value, index in options
        if name in taken and value and not (ripgrep and value.startswith("!"))
    ]
    if not ripgrep and below:
        # GNU grep searches unmatched files when the first file filter is an exclusion.
        first_filter = next(
            (name for name, _, _ in options if name in {"--include", "--exclude", "--exclude-from"}), None
        )
        if first_filter != "--include":
            globs = []
    return globs or ([(ProgramGlob("", "every", "name", starts), -1)] if below else [])


def fd_globs(arguments: list[str]) -> list[tuple[ProgramGlob, int]]:
    """The pattern of the `fd` with the words `arguments` (program_globs), its options read up to
    an option of FD_EXEC: a glob when `-g` is later than any `--regex`, a text with `-F`, a
    regular expression else, read as a text when it has no regex metacharacters and as every
    path when it does. With no pattern, match every path or a glob `*.<ext>` for each `-e`.
    Match the name, or the absolute path with `-p`. The starts are the operands after the pattern
    and each `--search-path`, each relative one below a `--base-directory`, and `.` when there is
    none."""
    cut = next((at for at, word in enumerate(arguments) if word in FD_EXEC), len(arguments))
    options, operands = option_words(arguments[:cut], FD_SHORT, FD_LONG)
    values = [(name, value) for name, value, _index in options]
    names = {name for name, _value in values}
    base = next((value for name, value in values if name == "--base-directory"), "")
    starts = [word for word, _index in operands[1:]] + [
        value for name, value in values if name == "--search-path"
    ]
    starts = [
        start if not base or start.startswith(("/", "~")) else f"{base}/{start}" for start in starts or ["."]
    ]
    target = "absolute" if names & {"-p", "--full-path"} else "name"
    pattern, at = operands[0] if operands else ("", -1)
    if not pattern:
        extensions = [value for name, value in values if name in ("-e", "--extension")]
        found = [ProgramGlob(f"*.{ext.lstrip('.')}", "glob", "name", tuple(starts)) for ext in extensions]
        return [(glob, at) for glob in found or [ProgramGlob("", "every", target, tuple(starts))]]
    # fd's glob and regex flags override each other; fixed strings is independent of --regex.
    mode = next((name for name, _value in reversed(values) if name in {"-g", "--glob", "--regex"}), None)
    if mode in {"-g", "--glob"}:
        syntax = "glob"
    elif names & {"-F", "--fixed-strings"} or re.search(r"[.^$*+?()\[\]{}|\\]", pattern) is None:
        syntax = "fixed"
    else:
        syntax = "every"
    return [(ProgramGlob(pattern, syntax, target, tuple(starts)), at)]


def simple_parts(sequence: list[tuple[bool, str]]) -> list[list[int]]:
    """The indices of the words of each part of `sequence`: a part ends at each operator but a
    redirection, whose target is no word of the part."""
    found: list[list[int]] = []
    part: list[int] = []
    target = False
    for index, (is_word, text) in enumerate(sequence):
        if is_word and not target:
            part.append(index)
        elif not is_word and REDIRECTION.fullmatch(text) is None and part:
            found.append(part)
            part = []
        target = not is_word and REDIRECTION.fullmatch(text) is not None
    return [*found, part] if part else found


def program_globs(
    sequence: list[tuple[bool, str]], states: list[dict[str, str | None]], names: frozenset[str]
) -> list[tuple[ProgramGlob, int]]:
    """(each pattern that a program of a part of `sequence` matches itself, the index of the word
    that holds it in `sequence`): of `find` (find_globs), `rg` and `grep` (search_globs), `fd`
    (fd_globs) and `tree` (tree_globs), each start directory with its variables resolved by the
    values of `states` (resolved), those of `names` left."""
    found: list[tuple[ProgramGlob, int]] = []
    for part in simple_parts(sequence):
        words = [sequence[index][1] for index in part]
        at = command_word(words)
        if at is None:
            continue
        name = program(words[at])
        arguments = words[at + 1 :]
        if name in FINDS:
            globs = find_globs(arguments)
        elif name in RIPGREPS or name in GREPS:
            globs = search_globs(arguments, ripgrep=name in RIPGREPS)
        elif name in FDS:
            globs = fd_globs(arguments)
        elif name in TREES:
            globs = tree_globs(arguments)
        else:
            continue
        values = states[part[0]]
        for glob, index in globs:
            starts = tuple(resolved(start, values, names) for start in glob.starts)
            found.append((replace(glob, starts=starts), part[at + 1 + index] if index >= 0 else -1))
    return found


def unknowable(command: str) -> frozenset[str]:
    """The names of the variables whose value `command` can set in a way that the check does not
    read (NAMED), or names inside single quotes, where `$NAME` is no variable."""
    found = {first or second for first, second in NAMED.findall(command)}
    for quoted in SINGLE_QUOTED.finditer(command):
        found.update(first or second for first, second in VARIABLE.findall(quoted.group()))
    return frozenset(found)


def opaque(words: list[str]) -> bool:
    """Whether the part `words` can set a variable in a way that the check does not read
    (known_values): its command word holds a `$` or a backquote, runs `eval` or sources a file
    (SOURCING), or is a builtin of NAMING with a `$` or a backquote in a word after it, `printf`
    and `print` only with an option that holds `v`."""
    at = command_word(words)
    if at is None:
        return False
    word, rest = words[at], words[at + 1 :]
    name = program(word)
    if "$" in word or "`" in word or word in SOURCING or name == "eval":
        return True
    if name in ("printf", "print") and not any(each.startswith("-") and "v" in each for each in rest):
        return False
    return name in NAMING and any("$" in each or "`" in each for each in rest)


def assignment_value(word: str, value: str, values: dict[str, str | None]) -> str | None:
    """Read a literal assignment's leading tilde only if its whole prefix is unquoted."""
    if not value.startswith("~"):
        return value
    prefix = value.partition("/")[0]
    if isinstance(word, Quoted) and word.quote_at <= word.index("=") + len(prefix) + 1:
        return value
    if TILDE_DIRECTORY.match(value) is not None:
        return None
    if prefix == "~":
        home = values.get("HOME", HOME)
        return None if home is None else home + value[1:]
    return expanded(value)


class LiteralTilde(str):
    """A word with `./` added to protect a leading tilde introduced by substitution."""

    __slots__ = ()


class QuotedLiteralTilde(Quoted, LiteralTilde):
    """A protected tilde in a word that the lexer marked as quoted."""

    __slots__ = ()


def variable_word(text: str, out: str) -> str:
    """Keep quote and tilde provenance after replacing part of a shell word."""
    quoted = isinstance(text, Quoted)
    if out.startswith("~") and not text.startswith("~"):
        out = "./" + out
    elif not isinstance(text, LiteralTilde):
        return Quoted(out) if quoted else out
    return QuotedLiteralTilde(out) if quoted else LiteralTilde(out)


def known_values(sequence: list[tuple[bool, str]]) -> tuple[list[dict[str, str | None]], bool]:
    """(for each item of `sequence`, the variables that a part before it assigns, each with its value
    where the check knows it, else None; whether a part of `sequence` is opaque): a part of
    assignments alone, or after a word of DECLARING with no option, whose values hold no `$`,
    backquote or backslash, that a `;`, a newline, `&&` or `||` ends, and before which every part
    ended at a `;` or a newline and opened no compound command (COMPOUND), so that it runs whenever
    the item does. Any other assignment makes its variable unknown, and so does a second assignment
    of the name anywhere in `sequence`, as in a loop that runs the item again after it; a name that
    `sequence` assigns is unknown before its assignment too, not read from the guard's environment
    (resolved). After a part that can set a variable in a way that the check does not read
    (opaque), every name is unknown, also one of the guard's environment; in a `sequence` with such
    a part and a loop or a function (AGAIN), which can run an item before it again after it, every
    name is unknown in every item. A `sequence` that assigns
    more than ASSIGNED names leaves each of them unknown, and the values are copied only where one
    changes, so the cost is linear in the length of `sequence`."""
    names = [word.partition("=")[0] for is_word, word in sequence if is_word and ASSIGNMENT.match(word)]
    once: set[str] = set()
    twice: set[str] = set()
    for name in names:
        (twice if name in once else once).add(name)
    crowded = len(once) > ASSIGNED
    states: list[dict[str, str | None]] = []
    values: dict[str, str | None] = dict.fromkeys(names)
    certain = not crowded
    hidden = again = False
    part: list[str] = []
    for is_word, text in [*sequence, (False, "")]:
        states.append(values)
        if is_word:
            part.append(text)
            continue
        if text and REDIRECTION.fullmatch(text) is not None:
            continue
        assigned = [word for word in part if ASSIGNMENT.match(word)]
        if part and part[0] in COMPOUND:
            certain = False
        # An option of a word of DECLARING, as the `-n` of a name reference, changes what the value
        # means.
        declaring = (
            bool(part) and part[0] in DECLARING and not any(word.startswith(("-", "+")) for word in part)
        )
        pure = bool(part) and (declaring or len(assigned) == len(part))
        # `lex` gives a newline after an operator with it, as `;\n` or `&&\n`.
        plain = text.replace("\n", "")
        lasting = plain in ("", ";", "&&", "||")
        for word in assigned:
            name, _equals, value = word.partition("=")
            literal = (
                pure
                and certain
                and lasting
                and not name.endswith("+")
                and name not in twice
                and not re.search(r"[$`\\]", value)
            )
            known = assignment_value(word, value, values) if literal else None
            if values.get(name.rstrip("+")) != known:
                values = {**values, name.rstrip("+"): known}
        certain = certain and plain in ("", ";")
        again = again or plain == "()" or any(word in AGAIN for word in part)
        if not hidden and opaque(part):
            hidden, certain = True, False
            values = dict.fromkeys((*values, *os.environ))
        part = []
    if hidden and again:
        # A loop or a function body can run an item again after the opaque part.
        return [dict.fromkeys((*values, *os.environ))] * len(sequence), hidden
    return states[: len(sequence)], hidden


def resolved(text: str, values: dict[str, str | None], names: frozenset[str]) -> str:
    """`text` with each variable (VARIABLE) whose value is known replaced by it: the value of
    `values`, else of the guard's environment, which the frontend's shell inherits, but for a name
    of `names` (unknowable) and one that the shell sets itself (SHELL_SET)."""
    if "$" not in text:
        return text

    def value(found: re.Match[str]) -> str:
        name = found.group(1) or found.group(2)
        if name in names or name in SHELL_SET:
            return found.group()
        known = values[name] if name in values else os.environ.get(name)
        return found.group() if known is None else known

    out = VARIABLE.sub(value, text)
    return text if out == text else variable_word(text, out)


def quoted_only(command: str) -> frozenset[str]:
    """The names of each `$NAME` that stands inside single quotes in `command` and nowhere else,
    where it is no variable but text (literal_dollars); none when single quotes are not the only
    quoting of `command` (OTHER_QUOTING), where a quote that SINGLE_QUOTED reads can be none, as
    the `'` of `echo "it's"; cat serv*$x; echo "don't"`."""
    if OTHER_QUOTING.search(SINGLE_QUOTED.sub("\x00", command)) is not None:
        return frozenset()
    inside = {
        first or second
        for quoted in SINGLE_QUOTED.finditer(command)
        for first, second in VARIABLE.findall(quoted.group())
    }
    outside = {first or second for first, second in VARIABLE.findall(SINGLE_QUOTED.sub("", command))}
    return frozenset(inside - outside)


def literal_dollars(text: str, literal: frozenset[str]) -> str:
    """The glob word `text` with the `$` of each `$NAME` dropped when every `$NAME` of it is one of
    `literal` (quoted_only), text that the lexer gives without its quotes, and none stands before
    its glob name, so that the check does not read it as a variable (on_disk). A `$` before the
    glob name stays, since a quoted text can be a script that a program runs later, as in
    `watch 'cat $D/serv*'`."""
    found = [first or second for first, second in VARIABLE.findall(text)]
    glob = WILDCARD.search(text)
    if not found or not set(found) <= literal or "$" in VARIABLE.sub("", text) or glob is None:
        return text
    if "$" in text[: text.rfind("/", 0, glob.start()) + 1]:
        return text
    return variable_word(text, VARIABLE.sub(lambda match: match.group()[1:], text))


def home_set(command: str) -> bool:
    """Whether `command` can give `HOME` another value than the guard's: it names `HOME`
    (HOME_NAMED), a part of a reading of it can set a variable in a way that the check does not
    read (opaque), as `eval`, `source`, `.` or `declare ${X}ME=d`, or no reading reads it."""
    if HOME_NAMED.search(QUOTING.sub("", command)) is not None:
        return True
    read = readings(command, nested=True)
    return read is None or any(opaque(words) for tokens in read for words in commands(tokens))


def rehomed(text: str, values: dict[str, str | None]) -> str:
    """The glob word `text` of a command that can set `HOME` (home_set) with a leading `~` or
    `$HOME` as the value of `HOME` that `values` knows, else as `${HOME-}`, a variable that the
    check leaves, so that its directory gets the full test (on_disk)."""
    found = HOME_LEAD.match(text)
    if found is None:
        return text
    known = values.get("HOME")
    out = ("${HOME-}" if known is None else known) + text[found.end() :]
    if out.startswith("~"):
        return QuotedLiteralTilde("./" + out) if isinstance(text, Quoted) else LiteralTilde("./" + out)
    return Quoted(out) if isinstance(text, Quoted) else out


def glob_word(
    text: str, values: dict[str, str | None], names: frozenset[str], *, homes: bool, literal: frozenset[str]
) -> str:
    """The word `text` as the check reads it: a glob word with a leading `~+` or `~-` with it as
    `$PWD` or `$OLDPWD`, as the shell reads it, and one with an entry of the directory stack, `~N`,
    `~+N` or `~-N`, which the check cannot know, as `$OLDPWD`; the check leaves both (SHELL_SET),
    so the word gets the full test (TILDE_DIRECTORY); a glob word of a
    command that can set `HOME` (`homes`) rehomed, and a glob word with a variable with each
    variable that `values` or the guard's environment knows resolved but those of `names`
    (resolved), and each `$NAME` of `literal` as text (literal_dollars); any other word as it is."""
    if WILDCARD.search(text) is None:
        return text
    found = TILDE_DIRECTORY.match(text)
    if found is not None:
        out = ("$PWD" if found.group(0) == "~+" else "$OLDPWD") + text[found.end() :]
        text = Quoted(out) if isinstance(text, Quoted) else out
    text = rehomed(text, values) if homes else text
    return literal_dollars(resolved(text, values, names), literal) if "$" in text else text


def trap_body(arguments: list[str]) -> str | None:
    """The script of the `trap` with the words `arguments`, which the shell runs at a signal: its
    first word after the options `-p`, `-l` and `--`, unless that is `-` or the one signal (SIGNAL)
    that a `trap` with no script resets; None when it has none."""
    words = list(arguments)
    while words and words[0] in TRAP_OPTIONS:
        words.pop(0)
    if not words or words[0] == "-" or (len(words) == 1 and SIGNAL.fullmatch(words[0])):
        return None
    return words[0]


def trap_bodies(read: list[Tokens] | None) -> list[str]:
    """The script of each `trap` of each reading of `read` (trap_body)."""
    found: list[str] = []
    for tokens in read or []:
        sequence = [(kind == "word", text) for kind, text in tokens]
        for part in simple_parts(sequence):
            words = [sequence[index][1] for index in part]
            at = command_word(words)
            body = trap_body(words[at + 1 :]) if at is not None and words[at] == "trap" else None
            if body is not None:
                found.append(body)
    return found


def body_writes(body: str) -> bool:
    """Whether the script `body` of a `trap` can write (loosened): a part of it writes, or no
    reading reads it."""
    read = readings(body, nested=True)
    return read is None or any(
        loosened([(kind == "word", text) for kind, text in tokens])[1] for tokens in read
    )


def at_backquotes(sequence: list[tuple[bool, str]]) -> list[tuple[bool, str]]:
    """`sequence` with each word cut at its backquotes, each backquote a separator: the reading in
    which a part ends at a backquote, so that `cd` before a substitution that expands to nothing,
    as in ``cd `true` ``, is a `cd` with no directory."""
    out: list[tuple[bool, str]] = []
    for is_word, text in sequence:
        if not is_word or "`" not in text:
            out.append((is_word, text))
            continue
        for index, piece in enumerate(text.split("`")):
            if index:
                out.append((False, "`"))
            if piece:
                out.append((True, piece))
    return out


def cd_words(sequence: list[tuple[bool, str]]) -> dict[tuple[str, bool], None]:
    """(word, True) of each word of a part of `sequence` that runs `cd` or `pushd`, and ("~", True)
    for each such `cd` with no directory or with `-`, which moves home; in the sequence as given and
    with each part ended at a backquote (at_backquotes)."""
    found: dict[tuple[str, bool], None] = {}
    part: list[str] = []
    for is_word, text in [*sequence, (False, ";"), *at_backquotes(sequence), (False, ";")]:
        if is_word:
            part.append(text)
            continue
        for index, word in enumerate(part):
            before = part[index - 1] if index else None
            if word in INTO and (before is None or before in LEAD or ASSIGNMENT.match(before)):
                found.update(dict.fromkeys((w, True) for w in part))
                to = [w for w in part[index + 1 :] if not (w.startswith("-") and len(w) > 1)]
                if not to or to[0] == "-":
                    found["~", True] = None
        part = []
    return found


def excluded(sequence: list[tuple[bool, str]]) -> set[int]:
    """The indices of the words of `sequence` of the form `--exclude=<pattern>` or
    `--exclude-dir=<pattern>`, in a part whose program, the first word after any assignment or word
    of LEAD, is one of EXCLUDING, and before a `--` of that part. The word after a bare `--exclude`
    stays a word: that `--exclude` can be the argument of the option before it, as in
    `grep -e --exclude <file>`, and the word after it a file that the program reads."""
    found: set[int] = set()
    program: str | None = None
    ended = False
    for index, (is_word, text) in enumerate(sequence):
        if not is_word:
            program, ended = None, False
            continue
        if program is None:
            if text not in LEAD and not ASSIGNMENT.match(text):
                program = text.rsplit("/", 1)[-1]
            continue
        if program not in EXCLUDING or ended:
            continue
        if text == "--":
            ended = True
        elif text.split("=", 1)[0] in EXCLUDE and "=" in text:
            found.add(index)
    return found


def move_target(word: str, arguments: list[str], *, pushed: bool, homed: bool = True) -> str | None:
    """The directory that the move `word`, a word of CHANGERS, with the words `arguments` after it
    goes to: the home for a `cd` or `chdir` with no directory; "" for no new one, a `popd` after a
    `pushd` of the same text or a `cd ""`; None when the check cannot place it (UNPLACED), a `cd -`,
    zsh's `cd old new`, a `pushd` with no directory or a `popd` with none before it, and, unless
    the home is the guard's (`homed`), a move to the home, a leading `~` or `$HOME`."""
    operands: list[str] = []
    for index, argument in enumerate(arguments):
        if argument == "--":
            operands.extend(arguments[index + 1 :])
            break
        if operands or not argument.startswith("-") or argument == "-" or UNPLACED.search(argument):
            operands.append(argument)
    if word == "popd":
        return "" if pushed and not operands else None
    if not operands:
        return HOME if word != "pushd" and homed else None
    if not homed and (HOME_VARIABLE.match(operands[0]) or re.match(r"~(?:/|$)", operands[0])):
        return None
    target = expanded(operands[0])
    if len(operands) > 1 or target == "-" or UNPLACED.search(target):
        return None
    return target


def moves(text: str, level: int = 0, *, homed: bool = True) -> list[str | None]:
    """The directory of each `cd`, `pushd`, `popd` or `chdir` of `text` in any reading, and of each
    text that it runs inside it to NESTING levels (move_target, `homed` passed on), up to the first
    that the check cannot place, None; [None] for a text that names one and that no reading reads."""
    if CHANGER.search(joined(text)) is None:
        return []
    read = readings(text, nested=True)
    if read is None:
        return [None]
    found: list[str | None] = []
    for tokens in read:
        pushed = False
        for index, (kind, word) in enumerate(tokens):
            if kind != "word" or word not in CHANGERS:
                continue
            arguments: list[str] = []
            after = index + 1
            while after < len(tokens) and tokens[after][0] == "word":
                arguments.append(tokens[after][1])
                after += 1
            found.append(move_target(word, arguments, pushed=pushed, homed=homed))
            if found[-1] is None:
                return found
            pushed = pushed or word == "pushd"
    for inner in inner_texts(text, read) if level < NESTING else ():
        found.extend(moves(inner, level + 1, homed=homed))
        if found and found[-1] is None:
            return found
    return found


def directories(command: str, cwd: str | None) -> tuple[str, ...] | None:
    """The working directories in which a relative word of `command` can stand, for a call in
    `cwd`: `cwd`, and the directory of each move of the command (moves), a relative one below each
    directory before it. None when the check cannot place them: no `cwd`, a text that names a move
    that no reading names, a move that it cannot place, a relative move in a text that can repeat
    it (REPEATING), or one that the shell looks up in a `CDPATH` of the environment or of the
    command, any but `.`, `..` and one that starts with `./` or `../`; a move to the home in a
    command that can set `HOME` (home_set); or more than DIRECTORIES."""
    if cwd is None:
        return None
    plain = joined(command)
    if CHANGER.search(plain) is None:
        return (cwd,)
    targets = moves(command, homed=not home_set(command))
    repeating = REPEATING.search(plain) is not None
    cdpath = "CDPATH" in os.environ or "CDPATH" in plain
    found = [cwd]
    for target in targets or [None]:
        if target is None:
            return None
        if target.startswith("/"):
            found.append(normal(target))
        elif target:
            if repeating or (cdpath and target not in (".", "..") and not target.startswith(("./", "../"))):
                return None
            found.extend([normal(directory + "/" + target) for directory in found])
        found = list(dict.fromkeys(found))
        if len(found) > DIRECTORIES:
            return None
    return tuple(found)


class TooLargeError(Exception):
    """An expansion of more than ITEMS items, or of a word longer than LONGEST."""


def sequence(body: str) -> list[str] | None:
    """The items of the brace sequence `body`, two integers or two characters with an optional step,
    as bash gives them, an integer padded with zeros to the width of the wider end when either end
    has a leading zero; None when `body` is no sequence. Raises TooLargeError beyond ITEMS items."""
    numbers = NUMBERS.fullmatch(body)
    found = numbers or LETTERS.fullmatch(body)
    if found is None:
        return None
    if len(body) > LONGEST:
        raise TooLargeError(body)
    ends = found.group(1), found.group(2)
    first, last = (int(ends[0]), int(ends[1])) if numbers else (ord(ends[0]), ord(ends[1]))
    step = abs(int(found.group(3) or "1")) or 1
    count = abs(last - first) // step + 1
    if count > ITEMS:
        raise TooLargeError(body)
    values = [first + (step if last >= first else -step) * k for k in range(count)]
    if not numbers:
        return [chr(value) for value in values]
    width = max(map(len, ends)) if any(re.match(r"-?0\d", end) for end in ends) else 0
    return [str(value).zfill(width) for value in values]


def brace(word: str, start: int) -> tuple[int, list[str]] | None:
    """(the index after the `}` that closes the `{` at `start` of `word`, the items of that brace),
    or None when no `}` closes it, or when its body holds no `,` outside an inner brace and is no
    sequence: the shell leaves such a brace as it is."""
    depth = 0
    commas: list[int] = []
    for index in range(start, len(word)):
        char = word[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                if commas:
                    bounds = [start, *commas, index]
                    return index + 1, [word[a + 1 : b] for a, b in itertools.pairwise(bounds)]
                items = sequence(word[start + 1 : index])
                return None if items is None else (index + 1, items)
        elif char == "," and depth == 1:
            commas.append(index)
    return None


def braces(word: str) -> list[str]:
    """The items of the brace expansion of `word`, as bash and zsh give them: the first brace that
    expands, then the braces of each item in turn; `[word]` when no brace expands. A `{` right after
    a `$` opens a parameter expansion. Raises TooLargeError beyond ITEMS items."""
    start = word.find("{")
    while start >= 0:
        found = None if start and word[start - 1] == "$" else brace(word, start)
        if found is not None:
            end, items = found
            out: list[str] = []
            for item in items:
                out.extend(braces(word[:start] + item + word[end:]))
                if len(out) > ITEMS:
                    raise TooLargeError(word)
            return out
        start = word.find("{", start + 1)
    return [word]


def alternatives(word: str) -> list[str]:
    """The texts that the zsh groups of `word` give, the innermost group first: each alternative of
    a group `(a|b)`, and the empty text, since a group can be a glob qualifier or a bash `extglob`
    that matches nothing, each with and without the `extglob` mark before it; and a `*` for a group
    that repeats or negates, `*(…)`, `+(…)` and `!(…)`, which matches more than its alternatives.
    Raises TooLargeError beyond ITEMS items."""
    found = GROUP.search(word)
    if found is None:
        return [word]
    head, tail = word[: found.start()], word[found.end() :]
    out: list[str] = alternatives(head + "*" + tail) if found.group(1) in ("*", "+", "!") else []
    for option in dict.fromkeys([*found.group(2).split("|"), ""]):
        for mark in dict.fromkeys((found.group(1), "")):
            out.extend(alternatives(head + mark + option + tail))
            if len(out) > ITEMS:
                raise TooLargeError(word)
    return out


def expansions(word: str) -> list[str]:
    """The items of `word` after its brace expansion (braces) and its zsh groups (alternatives).
    Raises TooLargeError beyond ITEMS items, for a word longer than LONGEST that holds a brace or a
    group, and for one with more than NESTED braces or groups, so that the recursion stays shallow."""
    if ("{" in word or "(" in word) and (
        len(word) > LONGEST or word.count("{") > NESTED or word.count("(") > NESTED
    ):
        raise TooLargeError(word)
    items = [found for item in braces(word) for found in alternatives(item)]
    if len(items) > ITEMS:
        raise TooLargeError(word)
    return items


def repeated(item: str) -> str:
    """`item` with each character or bracket expression that zsh's `extendedglob` repeats, `x#` or
    `x##`, and its `#` as a `*`: a bracket expression `[…]` that no `/` cuts, an escaped character
    other than a newline, or any character but `#` and `/`, each before a run of `#`. One pass, the
    next `]` or `/` after each index found once, so that a word of many `[` costs its length."""
    if "#" not in item:
        return item
    stops = [len(item)] * (len(item) + 1)
    for index in range(len(item) - 1, -1, -1):
        stops[index] = index if item[index] in "]/" else stops[index + 1]
    out: list[str] = []
    index = 0
    while index < len(item):
        char = item[index]
        close = stops[index + 1] if char == "[" else len(item)
        if close < len(item) and item[close] == "]" and item.startswith("#", close + 1):
            end = close + 1
        elif char == "\\" and index + 2 < len(item) and item[index + 1] != "\n" and item[index + 2] == "#":
            end = index + 2
        elif char not in "#/" and item.startswith("#", index + 1):
            end = index + 1
        else:
            out.append(char)
            index += 1
            continue
        while end < len(item) and item[end] == "#":
            end += 1
        out.append("*")
        index = end
    return "".join(out)


def negated(item: str) -> str:
    """`item` with each name that holds a `^` outside a bracket expression and an escape, which
    zsh's `extendedglob` reads as a pattern that matches any text but the rest of the name, cut at
    that `^` and ended with a `*` (glob_tokens): `^a.py` as `*`, `s^x` as `s*`."""
    if "^" not in item:
        return item
    names: list[str] = []
    for name in item.split("/"):
        tokens = glob_tokens(name) if "^" in name else []
        names.append("".join(tokens[: tokens.index("^")]) + "*" if "^" in tokens else name)
    return "/".join(names)


def carets(command: str) -> bool:
    """Whether `command` holds a `^` outside a single or a double quote and not escaped, so that a
    quoted word of it can hold a `^` that zsh reads as a pattern, as in `^'a.py'` and `s^'x'`."""
    return "^" in command and any(found.group() == "^" for found in CARET.finditer(command))


def word_texts(
    text: str, *, excluding: bool, negation: bool = False, literal_lead: bool = False
) -> tuple[list[str], bool]:
    """(the texts of the word `text` that the path list checks, whether its expansion is too large):
    the word, and each item of its expansions, each also with each name that holds a `^` cut there
    and ended with a `*` when `negation` (negated); of each, its parts that `=`, `:`, `,` or `#`
    separate and the glob with each character that zsh's `extendedglob` repeats, `x#` or `x##`, as
    a `*` (repeated), or, when `excluding`, its cut at the first `#`; and of each such text, its cut
    at a `~` that is not its first character, where zsh's `extendedglob` ends a pattern (`a~b`)."""
    try:
        items, large = expansions(text), False
    except TooLargeError:
        items, large = [], True
    seeds = dict.fromkeys((text, *items))
    if negation:
        seeds.update(dict.fromkeys([negated(item) for item in seeds]))
    found: dict[str, None] = {}
    for item in seeds:
        parts = (
            (item, item.split("#", 1)[0]) if excluding else (item, repeated(item), *re.split(r"[=:,#]", item))
        )
        for part in parts:
            found[part] = None
            tilde = part.find("~", 3 if literal_lead and part.startswith("./~") else 1)
            if tilde > 0:
                found[part[:tilde]] = None
    found.pop("", None)
    return list(found), large


def int_width(text: str) -> int:
    """Decimal character width of an integer literal without leading-zero padding."""
    return 1 if text == "-0" else len(text)


def group_has_slash(body: str) -> bool:
    """Whether any item of the brace group `{body}` can hold a `/`."""
    if NUMBERS.fullmatch(body) is not None:
        return False
    letters = LETTERS.fullmatch(body)
    if letters is not None:
        low, high = sorted((ord(letters.group(1)), ord(letters.group(2))))
        return low <= ord("/") <= high
    return "/" in body


def group_globs(body: str) -> list[str]:
    """The globs that stand for the brace group `{body}` in `starred`, which together match each of
    its items: for a sequence of integers, one `[-0-9]` per character, one glob for each width of
    an item (or DOT_STAR past ITEMS widths); for a sequence of characters between two letters,
    digits or `_`, the bracket of its range; for any other group, DOT_STAR, each with a `/` and a
    DOT_STAR after it once for each `/` that an item can hold (or DEEP past ITEMS slashes)."""
    numbers = NUMBERS.fullmatch(body)
    if numbers is not None:
        ends = numbers.group(1), numbers.group(2)
        width = max(map(len, ends)) if any(re.match(r"-?0\d", end) for end in ends) else 0
        low_width = max(width, 1)
        widest = max(width, *(int_width(end) for end in ends))
        if widest - low_width + 1 > ITEMS:
            return [DOT_STAR]
        return ["[-0-9]" * size for size in range(low_width, widest + 1)]
    letters = LETTERS.fullmatch(body)
    if letters is not None:
        low, high = sorted((ord(letters.group(1)), ord(letters.group(2))))
        if all(
            chr(code).isascii() and (chr(code).isalnum() or chr(code) == "_") for code in range(low, high + 1)
        ):
            return [f"[{chr(low)}-{chr(high)}]"]
        slashes = int(low <= ord("/") <= high)
    else:
        slashes = body.count("/")
        if slashes >= ITEMS:
            return [DEEP]
    return [DOT_STAR + ("/" + DOT_STAR) * count for count in range(slashes + 1)]


def brace_pairs(word: str) -> dict[int, tuple[int, bool]]:
    """(the index of the `}` that closes it, whether a `,` stands in it outside an inner brace) of
    each `{` of `word` that a `}` closes, found in one pass."""
    pairs: dict[int, tuple[int, bool]] = {}
    open_braces: list[tuple[int, bool]] = []
    for found in re.finditer(r"[{},]", word):
        char = found.group()
        if char == "{":
            open_braces.append((found.start(), False))
        elif open_braces and char == ",":
            open_braces[-1] = (open_braces[-1][0], True)
        elif open_braces:
            start, comma = open_braces.pop()
            pairs[start] = (found.start(), comma)
    return pairs


def starred(word: str) -> list[str]:
    """The globs that together match each item of the expansion of `word` (expansions), for a word
    whose expansion is too large: each brace group that expands, the outermost ones, as `brace`
    reads them, replaced by one of its globs (group_globs), and then each zsh group by DOT_STAR, to
    NESTED groups inside one another. When the globs of the groups make more than ITEMS words, or
    the word is longer than LONGEST, one word, with DEEP for each group whose items can hold a `/`
    and DOT_STAR for any other."""
    too_long = len(word) > LONGEST
    pairs = brace_pairs(word)
    texts: list[str] = []
    groups: list[list[str]] = []
    start = end = 0
    while (start := word.find("{", start)) >= 0:
        close, comma = pairs.get(start, (-1, False))
        placed = close >= 0 and not (start and word[start - 1] == "$")
        if not (
            placed
            and (
                comma
                or NUMBERS.fullmatch(word, start + 1, close)
                or LETTERS.fullmatch(word, start + 1, close)
            )
        ):
            start += 1
            continue
        texts.append(word[end:start])
        body = word[start + 1 : close]
        groups.append(([DEEP] if group_has_slash(body) else [DOT_STAR]) if too_long else group_globs(body))
        start = end = close + 1
    texts.append(word[end:])
    if not too_long and math.prod(map(len, groups)) > ITEMS:
        groups = [
            [DEEP if any("/" in glob or DEEP in glob for glob in globs) else DOT_STAR] for globs in groups
        ]
    globs = [
        "".join(itertools.chain.from_iterable(zip(texts, (*choice, ""), strict=True)))
        for choice in itertools.product(*groups)
    ]
    out: list[str] = []
    for glob in globs:
        text = glob
        for _level in range(NESTED + 1):
            text, count = GROUP.subn(DOT_STAR, text)
            if not count:
                break
        out.append(text)
    return list(dict.fromkeys(out))


def all_defaulted(text: str) -> str:
    """`text` with each parameter expansion `${name<op>word}` (PARAMETER) replaced by its `word`,
    found in one pass."""
    heads = {found.start() + 1: found.end() for found in PARAMETER.finditer(text)}
    pieces: list[str] = []
    last = 0
    open_braces: list[bool] = []
    for found in re.finditer(r"[{}]", text):
        index = found.start()
        if index < last:
            continue
        if found.group() == "{":
            head = heads.get(index)
            if head is not None:
                pieces.append(text[last : index - 1])
                last = head
            open_braces.append(head is not None)
        elif open_braces and open_braces.pop():
            pieces.append(text[last:index])
            last = index + 1
    pieces.append(text[last:])
    return "".join(pieces)


def defaulted(text: str, start: int = 0, out: list[str] | None = None) -> list[str]:
    """The texts of `text` with a parameter expansion `${name<op>word}` (PARAMETER), from `start`
    on, replaced by its `word`, the text that the shell gives for an unset, an empty or a set
    parameter: each such expansion in turn, with the ones before it replaced or not, an expansion
    in its word too; at most ITEMS texts, added to `out`. Of a text longer than LONGEST, the one
    text with each of them replaced (all_defaulted)."""
    if len(text) > LONGEST and out is None:
        replaced = all_defaulted(text)
        return [replaced] if replaced != text else []
    out = [] if out is None else out
    found = PARAMETER.search(text, start)
    if found is None or len(out) >= ITEMS:
        return out
    depth = 1
    for index in range(found.end(), len(text)):
        depth += {"{": 1, "}": -1}.get(text[index], 0)
        if depth == 0:
            replaced = text[: found.start()] + text[found.end() : index] + text[index + 1 :]
            out.append(replaced)
            defaulted(replaced, found.start(), out)
            defaulted(text, index + 1, out)
            break
    return out


@dataclass(frozen=True, slots=True)
class Context:
    """What the command of a word says of it beyond its text: `caret`, the command holds an
    unquoted `^` (carets); `loose`, a part before the word can write into a directory first or move
    the shell where the check cannot follow (loosened); `listed`, the word holds a pattern that its
    program matches itself and that the check lists (program_globs)."""

    caret: bool = False
    loose: bool = False
    listed: bool = False


def add_word(
    found: dict[Word, None], text: str, *, wide: bool, excluding: bool, context: Context | None = None
) -> None:
    """Add (text, wide, loose) to `found` for each text of `word_texts` of the word `text` and of
    each text that its parameter expansions give (defaulted), a `^` of a name read as zsh's
    negation when the word holds no quote or its `context` holds an unquoted `^` (carets). Of
    a word whose expansion is too large, add the word itself as wide, and each text of `word_texts`
    of each glob that `starred` gives for it. A word is loose when its `context` is, or when it
    holds a quote and a wildcard, a glob that a program can match itself, unless the check lists
    what that program matches (`context.listed`)."""
    context = context or Context()
    negation = context.caret or not isinstance(text, Quoted)
    quoted_glob = isinstance(text, Quoted) and WILDCARD.search(text) is not None
    loose = context.loose or (quoted_glob and not context.listed)
    literal_lead = isinstance(text, LiteralTilde)
    for word in dict.fromkeys((text, *defaulted(text))):
        texts, large = word_texts(word, excluding=excluding, negation=negation, literal_lead=literal_lead)
        found.update(dict.fromkeys((part, wide, loose) for part in texts))
        if large:
            found[word, True, loose] = None
            for glob in starred(word):
                globs = word_texts(glob, excluding=excluding, negation=negation, literal_lead=literal_lead)[0]
                found.update(dict.fromkeys((part, wide, loose) for part in globs))


def grouped(command: str) -> list[str]:
    """Each piece of `command` between the characters of RUN_BREAK, and between a `|` or a `)`
    outside a group, that holds a balanced group `(…)`, its quotes removed: a word that zsh reads
    as a pattern with groups, as `.en(v|)`, and bash with `extglob` as `.en@(v)`, which no reading
    of `lex` keeps whole, since it reads `(` and `|` as operators."""
    if "(" not in command:
        return []
    found: list[str] = []
    for run in RUN_BREAK.split(command):
        if "(" not in run:
            continue
        depth, start, grouping = 0, 0, False
        for index, char in enumerate(run + "|"):
            if char == "(":
                depth, grouping = depth + 1, True
            elif char == ")" and depth:
                depth -= 1
            elif char in "|)" and not depth:
                if grouping:
                    found.append(run[start:index].replace("'", "").replace('"', ""))
                start, grouping = index + 1, False
    return found


def quote_end(text: str, index: int) -> int:
    """The index after the single quote or the ANSI-C quote `$'…'` that opens at `index` of `text`;
    a quote that does not close is a character, and the index after it."""
    if text[index] == "$":
        body = ANSI_C_BODY.match(text, index + 2)
        end = body.end() if body else index + 2
        return end + 1 if end < len(text) and text[end] == "'" else index + 1
    end = text.find("'", index + 1)
    return index + 1 if end < 0 else end + 1


@dataclass(frozen=True, slots=True)
class Level:
    """A level of the reading of substitutions (scanned): the `close` that ends it, `)` for the body
    of a `$(`, a backquote for that of a backquote, "" for the whole text; its `depth` of
    substitutions inside one another; whether its quotes are characters, as in the body of a heredoc
    whose delimiter holds no quote (`literal`)."""

    close: str
    depth: int = 0
    literal: bool = False


type Heredoc = tuple[str, bool, bool]


def heredoc_bodies(text: str, index: int, pending: list[Heredoc], found: list[str], depth: int) -> int:
    """Read the bodies of the heredocs `pending`, each (delimiter, tabs stripped, body expanded), one
    after the other from the line that starts at `index` of `text`; add the substitutions of each
    expanded body, at `depth`, to `found` (scanned); the index after the last delimiter line."""
    for delimiter, tabs, expands in pending:
        start, stop = index, len(text)
        while index < len(text):
            end = text.find("\n", index)
            end = len(text) if end < 0 else end
            line = text[index:end]
            if (line.lstrip("\t") if tabs else line) == delimiter:
                stop, index = index, end + 1
                break
            index = end + 1
        body = text[start:stop]
        if expands:
            scanned(body, 0, Level("", depth, literal=True), found)
    return index


def opened_cases(body: str) -> int:
    """The `case` words of `body` less its `esac` words: a `case` whose `esac` is still to come."""
    words = CASE_WORD.findall(body)
    return words.count("case") - words.count("esac")


def substituted(text: str, index: int, depth: int, found: list[str]) -> int:
    """Add the body of the command substitution that opens at `index` of `text`, a `$(` or a
    backquote, to `found`, a backquote's with its escapes removed; the index after its close."""
    char = text[index]
    start = index + (1 if char == "`" else 2)
    level = Level("`" if char == "`" else ")", depth + 1)
    end = scanned(text, start, level, [])
    # A pattern of a `case` ends at a `)` that closes no `$(`: read on to the `)` after its `esac`.
    opened = opened_cases(text[start:end]) if char == "$" else 0
    while opened > 0 and end < len(text):
        after = scanned(text, end + 1, level, [])
        opened, end = opened + opened_cases(text[end:after]), after
    found.append(BACKQUOTE_ESCAPE.sub(r"\1", text[start:end]) if char == "`" else text[start:end])
    return end + 1


def unquoted(text: str, index: int, level: Level, depth: int, pending: list[Heredoc]) -> tuple[int, int]:
    """(the parentheses open in this level, the index after the character at `index` of `text`)
    outside a double quote: a single quote, an ANSI-C quote and a comment skipped; a parenthesis of
    the body of a `$(` counted; a heredoc operator added to `pending`, (delimiter, tabs stripped,
    body expanded), its body expanded when no quote or backslash stands in its delimiter word."""
    char = text[index]
    if char == "'" or text.startswith("$'", index):
        return depth, quote_end(text, index)
    if char == "#" and (index == 0 or text[index - 1] in " \t\n;&|()<>"):
        end = text.find("\n", index)
        return depth, len(text) if end < 0 else end
    if char in "()" and level.close == ")":
        return depth + (1 if char == "(" else -1), index + 1
    if text.startswith("<<<", index):
        return depth, index + 3
    heredoc = HEREDOC_WORD.match(text, index)
    if heredoc is not None:
        word = heredoc.group(2)
        delimiter = re.sub(r"['\"\\]", "", word)
        pending.append((delimiter, heredoc.group(1) == "-", delimiter == word))
        return depth, heredoc.end()
    return depth, index + 1


@functools.lru_cache(maxsize=8)
def bracket_pairs(text: str, brackets: str) -> dict[int, int]:
    """The index of the closing bracket of `brackets`, `()` or `[]`, that closes each opening one
    of `text`, an escaped bracket skipped, found in one pass."""
    pairs: dict[int, int] = {}
    open_brackets: list[int] = []
    for found in re.finditer(rf"\\.|[{re.escape(brackets)}]", text, re.DOTALL):
        if found.group() == brackets[0]:
            open_brackets.append(found.start())
        elif found.group() == brackets[1] and open_brackets:
            pairs[open_brackets.pop()] = found.start()
    return pairs


def arithmetic_end(text: str, index: int) -> int | None:
    """The index after the arithmetic expression whose `((`, `$((` or `$[` opens at `index` of
    `text`: after the `]` that closes the `[`, or after the `))` whose two `)` close the two `(`
    (bracket_pairs); None when no such close follows, as for `$( (cmd) )`, which is a command
    substitution."""
    if text.startswith("$[", index):
        end = bracket_pairs(text, "[]").get(index + 1)
        return None if end is None else end + 1
    outer = index + (1 if text[index] == "$" else 0)
    pairs = bracket_pairs(text, "()")
    inner = pairs.get(outer + 1)
    return inner + 2 if inner is not None and pairs.get(outer) == inner + 1 else None


def at_command(text: str, index: int) -> bool:
    """Whether `index` of `text` is where a command can start: at the start of `text` or of a line,
    after a control operator, `(` or `{`, or after a reserved word that a command follows, blanks
    between; so `((` there opens an arithmetic command, and zsh's pattern `x((a)|b)` opens none."""
    end = index
    while end and text[end - 1] in " \t":
        end -= 1
    if not end:
        return True
    word = re.search(r"(?:^|[\s;&|(){}])([!\w]+)$", text[max(end - 8, 0) : end])
    return text[end - 1] in ";&|({\n" or (word is not None and word.group(1) in COMMAND_LEAD)


def scanned(text: str, index: int, level: Level, found: list[str]) -> int:
    """Read `text` from `index` as the shell reads a command, to the close of `level`; add the body
    of each command substitution of this level to `found` (substituted), and return the index of the
    close, or the length of `text`. A single quote, an ANSI-C quote, an escaped character and a
    comment hide what they hold; a double quote does not; a quote that does not close is a
    character. The body of a heredoc whose delimiter holds no quote is read as a `literal` level;
    that of a quoted one is skipped. An arithmetic expression, `$((…))`, `$[…]`, or `((…))` where a
    command starts (at_command), is read as a `literal` level, so that its `<<` opens no heredoc.
    Below NESTING levels, the rest of the text is the body of the substitution."""
    if level.depth > NESTING:
        return len(text)
    quoted, depth = False, 0
    pending: list[Heredoc] = []
    while (stop := SCAN_STOP.search(text, index)) is not None:
        index = stop.start()
        char = text[index]
        if char == level.close == "`" or (char == level.close == ")" and not quoted and depth == 0):
            return index
        arithmetic = text.startswith(("$((", "$["), index) or (
            char == "("
            and text.startswith("((", index)
            and not (quoted or level.literal)
            and at_command(text, index)
        )
        end = arithmetic_end(text, index) if arithmetic else None
        if char == "\\":
            index += 2
        elif end is not None:
            start = index + (3 if text.startswith("$((", index) else 2)
            scanned(text[start:end], 0, Level("", level.depth, literal=True), found)
            index = end
        elif char == "`" or text.startswith("$(", index):
            index = substituted(text, index, level.depth, found)
        elif level.literal or (quoted and char != '"'):
            index += 1
        elif char == '"':
            quoted, index = not quoted, index + 1
        elif char == "\n" and pending:
            index = heredoc_bodies(text, index + 1, pending, found, level.depth)
            pending = []
        else:
            depth, index = unquoted(text, index, level, depth, pending)
    return len(text)


def substitution_bodies(command: str) -> list[str]:
    """The body of each command substitution of `command` at its outer level, also inside double
    quotes and in the body of a heredoc whose delimiter holds no quote (scanned)."""
    found: list[str] = []
    scanned(command, 0, Level(""), found)
    return found


def inner_texts(command: str, read: list[Tokens] | None) -> list[str]:
    """The texts that `command` runs inside it: the body of each command substitution
    (substitution_bodies), the script of each `sh -c`, `bash -c` or `eval` of each reading of
    `read` (script_of), and the script of each `trap` (trap_bodies)."""
    found = substitution_bodies(command)
    for tokens in read or []:
        index = 0
        while index < len(tokens):
            script = script_of(tokens, index) if tokens[index][0] == "word" else None
            if script is None:
                index += 1
                continue
            found.append(script[0])
            index = script[2]
    found.extend(trap_bodies(read))
    return list(dict.fromkeys(found))


def writes(words: list[str]) -> bool:
    """Whether the simple command `words` can write a file or move the shell where the check cannot
    follow: a word of it runs a command substitution, also in a quote (SUBSTITUTION), or sets a
    variable through which `git diff`, `log` or `show` runs a program (GIT_PROGRAM); its command
    word (`command_word`) holds a `$` or a backquote, or sources a file (SOURCING), or names a
    program outside READ_ONLY, or `git` with a subcommand outside READ_ONLY_GIT, or `trap` with a
    script that can write (body_writes). Any other part of assignments alone writes nothing."""
    if any(SUBSTITUTION.search(word) or GIT_PROGRAM.match(word) for word in words):
        return True
    at = command_word(words)
    if at is None:
        return False
    word = words[at]
    if "$" in word or "`" in word or word in SOURCING:
        return True
    if word == "trap":
        body = trap_body(words[at + 1 :])
        return body is not None and body_writes(body)
    name = program(word)
    if name == "git":
        sub = next((w for w in words[at + 1 :] if not w.startswith("-")), None)
        return sub not in READ_ONLY_GIT
    return name not in READ_ONLY


def loosened(sequence: list[tuple[bool, str]]) -> tuple[list[bool], bool]:
    """(for each item of `sequence`, whether a part of the command before its own can write into a
    directory first or move the shell where the check cannot follow (writes), or writes through a
    redirection to a file other than one of QUIET; whether any part of it can). A pipeline's parts
    run at once, so each part before counts. A part ends at each operator but a redirection. A loop
    runs a part again after the parts that follow it: when a part from the first that a loop
    repeats (REPEATS, or a `{` after a word of LOOPS) on writes, each item from there on counts
    too."""
    flags: list[bool] = []
    tainted = redirected = looped = wrote = False
    loop: int | None = None
    part: list[str] = []
    for index, (is_word, text) in enumerate(sequence):
        flags.append(tainted)
        if is_word:
            if loop is None and ((not part and text in REPEATS) or (looped and text == "{")):
                loop = index
            looped = looped or text in LOOPS
            part.append(text)
            continue
        if REDIRECTION.fullmatch(text) is not None:
            target = sequence[index + 1][1] if index + 1 < len(sequence) and sequence[index + 1][0] else ""
            quiet = target in QUIET or (text.endswith("&") and (target.isdigit() or target == "-"))
            redirected = redirected or (">" in text and not quiet)
            continue
        writing = redirected or (bool(part) and writes(part))
        tainted = tainted or writing
        wrote = wrote or (loop is not None and writing)
        part, redirected = [], False
    last = redirected or (bool(part) and writes(part))
    if loop is not None and (wrote or last):
        flags[loop:] = [True] * (len(flags) - loop)
    return flags, tainted or last


def command_words(
    command: str,
    reading: Reading | None = None,
    level: int = 0,
    globs: list[ProgramGlob] | None = None,
    names: frozenset[str] = frozenset(),
) -> dict[Word, None]:
    """(word, wide, loose) of each word of `command` in any reading, of each item of its expansions,
    and of each part of those (word_texts), in their first order; also of each piece that zsh reads
    as a pattern with groups (grouped), and of each word of each text that it runs inside it
    (inner_texts), read the same way to NESTING levels, below which the FALLBACK words of the text
    are wide and loose. Every word is wide in a command that reads below (recursive), and the word
    after `cd` or `pushd` is. A glob word with a variable has each variable whose value the check
    knows resolved (known_values, resolved), but those of `names` and of unknowable, and, in a text
    that runs inside the command, those that the command assigns, and every one when a part of the
    command is opaque; a `$NAME` of the glob part that stands only inside single quotes is text
    (literal_dollars), and in a command that can set `HOME` (home_set), a leading `~` of a glob
    word is read as `$HOME`
    (rehomed). A word is
    loose after a part that can write or move the shell (loosened), and so is each piece of zsh's
    groups and each word of a text that runs inside a command with such a part before its last,
    and each word of the script of a `trap`, which runs later, when any part of the command can
    write; a quoted glob is loose too, unless it is a pattern that the check lists (add_word). Each
    pattern that a program of a part matches itself (program_globs) is added to `globs`. In a
    reading, an `--exclude=<pattern>` of a program that leaves out what it names (excluded) gives
    the word and its items, each also cut at its first `#`, not their parts. `reading` adds the
    words of TEXT_PATH, wide where the text names it after a `cd`, and of the parts that run `cd`
    (cd_words)."""
    reading = reading or Reading()
    below = recursive(command)
    read = readings(command, nested=True)
    names = names | unknowable(command)
    sequences: list[list[tuple[bool, str]]] = (
        [[(True, word) for word in FALLBACK.split(command) if word]]
        if read is None
        else [[(kind == "word", text) for kind, text in tokens] for tokens in read]
    )
    found: dict[Word, None] = {}
    caret = carets(command)
    homes = home_set(command)
    literal = quoted_only(command)
    tainted = anywhere = hidden = False
    for sequence in sequences:
        before = ""
        # FALLBACK has no parts, so its first word would be the program of the whole command.
        patterns = excluded(sequence) if read is not None else set[int]()
        flags, wrote = loosened(sequence) if read is not None else ([False] * len(sequence), False)
        nothing: dict[str, str | None] = {}
        states, opaque_part = (
            known_values(sequence) if read is not None else ([nothing] * len(sequence), False)
        )
        hidden = hidden or opaque_part
        listed = program_globs(sequence, states, names) if read is not None else []
        if globs is not None:
            globs.extend(glob for glob, _index in listed)
        lists = {index for _glob, index in listed}
        # A part before the last one of the sequence can write: a piece of zsh's groups and a text
        # that runs inside the command, whose place in it the check does not keep, are loose.
        tainted = tainted or (bool(flags) and flags[-1])
        anywhere = anywhere or wrote
        for index, (is_word, text) in enumerate(sequence):
            if is_word:
                add_word(
                    found,
                    glob_word(text, states[index], names, homes=homes, literal=literal),
                    wide=below or before in INTO,
                    excluding=index in patterns,
                    context=Context(caret, flags[index], index in lists),
                )
            before = text if is_word else ""
        if reading.cd_parts:
            found.update(dict.fromkeys((word, wide, False) for word, wide in cd_words(sequence)))
    for text in grouped(command):
        add_word(found, text, wide=below, excluding=False, context=Context(loose=tainted))
    if level >= NESTING:
        found.update(dict.fromkeys((word, True, True) for word in FALLBACK.split(command) if word))
    else:
        # A `trap` runs its script after the parts that follow it: a part anywhere counts as before.
        later = set(trap_bodies(read)) if anywhere else set[str]()
        # A variable that the command assigns has a value in a text that runs inside it that is not
        # the guard's environment's, and so has every variable after an opaque part.
        assigning = frozenset(
            word.partition("=")[0]
            for sequence in sequences
            for is_word, word in sequence
            if is_word and ASSIGNMENT.match(word)
        ) | (frozenset(os.environ) if hidden else frozenset[str]())
        for inner in inner_texts(command, read):
            for word, wide, loose in command_words(inner, reading, level + 1, globs, names | assigning):
                found[word, wide or below, loose or tainted or inner in later] = None
    if reading.text_paths:
        # A path is wide when the text after a `cd` starts with it. Each such text is itself a match
        # of TEXT_PATH, which runs to the end of the path, so a path is wide when one of those
        # matches starts with it: the first of them that sorts at or after it does then.
        paths = [(match.start(1), match.group(1)) for match in TEXT_PATH.finditer(command)]
        ends = {match.end() for match in CD_TARGET.finditer(command)}
        targets = sorted(raw for start, raw in paths if start in ends)
        for _start, raw in paths:
            at = bisect.bisect_left(targets, raw)
            found[raw, below or (at < len(targets) and targets[at].startswith(raw)), tainted] = None
    return found


def segments(line: str) -> list[str]:
    """The segments of the command line `line`, as Claude Code checks a Bash rule on them: the line
    split at `;`, `&&`, `||`, `|`, `&` and a newline outside quotes, and the body of each `$(…)`,
    backtick and `( … )` a segment of its own, split the same way; a backslash-newline outside
    single quotes dropped; each stripped, none empty. Raises `TooLargeError` when aggregate
    retained segment text exceeds `SEGMENT_TEXT_LIMIT` characters."""
    found: list[str] = []
    total = 0

    def emit(pieces: list[str]) -> None:
        nonlocal total
        text = "".join(pieces)
        total += len(text)
        if total > SEGMENT_TEXT_LIMIT:
            raise TooLargeError(f"segments exceed {SEGMENT_TEXT_LIMIT} characters")
        found.append(text)

    stack: list[tuple[int, str | None, list[str], bool]] = [(0, None, [], False)]
    index, length = 0, len(line)
    while index < length:
        open_start, close, pieces, quoted = stack[-1]
        char = line[index]
        if char == "\\":  # a backslash-newline joins two lines, as in the shell
            pieces.append("" if line.startswith("\n", index + 1) else line[index : index + 2])
            index += 2
        elif char == "'" and not quoted:
            end = line.find("'", index + 1)
            end = length if end < 0 else end + 1
            pieces.append(line[index:end])
            index = end
        elif char == close and not quoted:
            emit(pieces)
            index += 1
            stack.pop()
            stack[-1][2].append(line[open_start:index])
        elif line.startswith("$(", index) or char == "`" or (char == "(" and not quoted):
            stack.append((index, "`" if char == "`" else ")", [], False))
            index += 2 if char == "$" else 1
        elif char == '"':
            pieces.append(char)
            stack[-1] = (open_start, close, pieces, not quoted)
            index += 1
        elif not quoted and char in ";|&\n":  # `&&` and `||` leave an empty segment, which is dropped
            emit(pieces)
            stack[-1] = (open_start, close, [], quoted)
            index += 1
        else:
            pieces.append(char)
            index += 1
    while stack:
        open_start, _close, pieces, _quoted = stack.pop()
        emit(pieces)
        if stack:
            stack[-1][2].append(line[open_start:length])
    return [segment.strip() for segment in found if segment.strip()]


def bash_matcher(body: str) -> Matcher:
    """`matches(words, text)`: whether `Bash(body)` matches a segment with the words `words`, `text`
    being those words joined by WORD_BREAK, from any of its words, so that an assignment, a wrapper
    such as `env` or a keyword such as `then` before the command does not hide it: `Bash(x *)` when
    the words of `x` are a run of `words`, any other body when it matches the words from one of them
    to the last, with `*` as any text and a trailing ` *` as no text too. A blank of the body matches
    only the boundary between two words, so that a quoted word such as the message of
    `git commit -m "git push --force"` matches no rule. The cost is linear in the length of `text`."""
    prefix = re.fullmatch(r"([^*]*[^*\s]) \*", body, re.DOTALL)
    if prefix is not None:
        run = prefix.group(1).split()
        return lambda words, _text: any(words[i : i + len(run)] == run for i in range(len(words)))
    trailing = body.endswith(" *")
    parts = [WORD_BREAK.join(re.split(r"\s+", part)) for part in (body[:-2] if trailing else body).split("*")]
    return lambda _words, text: placed(parts, text, trailing=trailing)


def placed(parts: list[str], text: str, *, trailing: bool) -> bool:
    """Whether the literal parts `parts` of a Bash body, with a `*` between each two, match `text`
    from one of its word starts to its end: the first part at a word start (the start of `text`, or
    just after a WORD_BREAK), each later part after the one before it, and the last part at the end
    of `text`, or, when the body has a `trailing` ` *`, also before a WORD_BREAK. Each part takes
    the earliest place that it can: a `*` matches any text, so an earlier place leaves the later
    parts all the text that a later place leaves them, and one `str.find` for each part decides."""
    if len(parts) == 1:
        if trailing:
            return (WORD_BREAK + text + WORD_BREAK).find(WORD_BREAK + parts[0] + WORD_BREAK) >= 0
        return (WORD_BREAK + text).endswith(WORD_BREAK + parts[0])
    first, *middle, last = parts
    at = (WORD_BREAK + text).find(WORD_BREAK + first)
    if at < 0:
        return False
    at += len(first)
    for part in middle:
        at = text.find(part, at)
        if at < 0:
            return False
        at += len(part)
    if text.endswith(last) and len(text) - len(last) >= at:
        return True
    return trailing and text.find(last + WORD_BREAK, at) >= 0


def needed(body: str) -> tuple[str, ...]:
    """The texts that a segment's words, joined by WORD_BREAK, hold whenever `Bash(body)` matches
    them: the run of words of `Bash(x *)`, or each literal part of any other body."""
    prefix = re.fullmatch(r"([^*]*[^*\s]) \*", body, re.DOTALL)
    if prefix is not None:
        return (WORD_BREAK.join(prefix.group(1).split()),)
    trailing = body.endswith(" *")
    parts = (WORD_BREAK.join(re.split(r"\s+", part)) for part in (body[:-2] if trailing else body).split("*"))
    return tuple(part for part in parts if part)


@functools.cache
def bash_rules(location: str, key: str) -> tuple[BashRule, ...] | str:
    """(body, bash_matcher(body), needed(body)) of each Bash body of the list `key`, or the reason to
    refuse."""
    bodies = listed(location, key)
    if isinstance(bodies, str):
        return bodies
    return tuple((body, bash_matcher(body), needed(body)) for body in bodies)


def segment_words(segment: str, level: int = 0) -> list[list[str]]:
    """The word lists of `segment` that a Bash rule is matched on: the words of each reading, also of
    a reading with a script of `sh -c` or `eval` spliced in (`readings` with `nested`), and of the
    reading that takes no `#` as a comment; the text between blanks when no reading reads it; and
    those of each segment of the script of each `trap` (trap_bodies), to NESTING levels."""
    read = readings(segment, nested=True)
    if read is None:
        return [segment.split()]
    found = [[text for kind, text in tokens if kind == "word"] for tokens in read]
    if "#" in segment:
        # An empty quote before each `#` puts it inside a word, where it starts no comment.
        tokens = lex(segment.replace("#", "''#"))
        if tokens is not None:
            found.append([text for kind, text in tokens if kind == "word"])
    for body in dict.fromkeys(trap_bodies(read)) if level < NESTING else ():
        for line in dict.fromkeys((body, body.replace("\\\n", "\n"))):
            for inner in dict.fromkeys(segments(line)):
                found.extend(segment_words(inner, level + 1))
    return found


@functools.lru_cache(maxsize=2)
def word_lists(command: str) -> tuple[list[tuple[list[str], str]], str, list[int]]:
    """(each word list of a segment of `command`, as written or with each backslash-newline as a
    line break, with its words joined by WORD_BREAK; all of them joined by newlines; the offset of
    each in the join), made once for both lists of `ruled`. No matcher changes a word list."""
    lines = dict.fromkeys((command, command.replace("\\\n", "\n")))
    split = [
        (words, WORD_BREAK.join(words))
        for line in lines
        for segment in dict.fromkeys(segments(line))
        for words in segment_words(segment)
    ]
    joined = "\n".join(text for _words, text in split)
    starts: list[int] = []
    offset = 0
    for _words, text in split:
        starts.append(offset)
        offset += len(text) + 1
    return split, joined, starts


def matched(rules: tuple[BashRule, ...], command: str) -> str | None:
    """The body of the first of `rules` that matches a word list of a segment of `command`
    (`word_lists`), or None; rule by rule, and word list by word list. A rule meets only the word
    lists that hold each of its needed texts: one search of the joined word lists for each distinct
    needed text finds the lists that hold it, by the offset of each hit, so a command of many
    segments costs each rule one matcher call per list that holds all its needed texts. A needed
    text holds no newline, the text between two joined lists."""
    split, joined, starts = word_lists(command)
    holders: dict[str, frozenset[int]] = {}

    def holding(need: str) -> frozenset[int]:
        """The indices of the word lists that hold `need`, searched once per command."""
        if need not in holders:
            found: list[int] = []
            at = joined.find(need)
            while at >= 0:
                found.append(bisect.bisect_right(starts, at) - 1)
                after = found[-1] + 1
                at = joined.find(need, starts[after]) if after < len(starts) else -1
            holders[need] = frozenset(found)
        return holders[need]

    for body, matches, needs in rules:
        held = [holding(need) for need in needs]
        indices = sorted(held[0].intersection(*held[1:])) if held else range(len(split))
        if any(matches(*split[index]) for index in indices):
            return body
    return None


def refusal(reason: str) -> Verdict:
    """The denial of a path that the list `deny` or `edit` refuses."""
    return Verdict(
        "deny",
        f"Refused by the path guard: {reason}. Use only the paths your task names. "
        "Do not reach this path in another form.",
    )


def check(call: Call, location: str, reading: Reading | None = None) -> Verdict:
    """Deny a call that reaches a path of the `deny` list, or a write to a path of the `edit` list,
    or a command that a `bash_deny` rule matches; ask for a write to a path of the `ask` list, and
    for a command that a `bash_ask` rule matches. `reading` says how the `deny` list reads the words
    of a command (denied)."""
    deny = path_rules(location, "deny")
    if isinstance(deny, str):
        return Verdict("deny", deny)
    try:
        refused = denied(call, deny, reading)
        if refused is None and call.action in ("write", "edit"):
            return written(call, location)
    except NeedsCwdError as error:
        return needs_cwd("path list", call.command if call.action == "shell" else str(error))
    if refused is not None:
        return refusal(refused)
    return ruled(call.command, location) if call.action == "shell" else PASS


def lettered_dots(text: str) -> bool:
    """Whether `text`, the shell's joined readings, gives zsh's single-letter option `4`,
    `GLOB_DOTS`, after a word of LETTERED, as in `set -4` or `setopt -x4`."""
    for part in PART_BREAK.split(text) if "4" in text else ():
        lettered = False
        for word in part.split():
            if lettered and LETTER_DOTS.fullmatch(word):
                return True
            lettered = lettered or word in LETTERED
    return False


@functools.cache
def startup_dots() -> bool:
    """Whether the frontend's shell lets a wildcard match a leading dot before it reads a command:
    a `GLOBIGNORE` in this process's environment, which the shell inherits, or a startup file of a
    non-interactive shell whose joined readings name an option of STARTUP_DOTS or give `-4`
    (lettered_dots): the
    file of `$BASH_ENV`, ZSHENV, `~/.zshenv` and `$ZDOTDIR/.zshenv`, and each file that a
    `source` or `.` of one of them names (SOURCE_LINE, sourced), to SOURCED_DEPTH files, each read
    once through `paths.startup_text`. A file that is there and cannot be read counts, and so does
    a `$BASH_ENV` or a `$ZDOTDIR` that the check cannot place: a relative one, or a `$BASH_ENV` with
    an expansion other than a leading `$HOME`; and a sourced file that it cannot place, or one
    deeper than SOURCED_DEPTH."""
    if "GLOBIGNORE" in os.environ:
        return True
    files = [*ZSHENV, HOME + "/.zshenv"]
    for name, leaf in (("BASH_ENV", ""), ("ZDOTDIR", "/.zshenv")):
        value = os.environ.get(name, "")
        home = HOME_VARIABLE.match(value) if name == "BASH_ENV" else None
        value = value if home is None else HOME + value[home.end() :]
        if value and (not value.startswith("/") or (leaf == "" and re.search(r"[$`]", value))):
            return True
        if value:
            files.append(value + leaf)
    todo = [(file, 1) for file in reversed(files)]
    seen: set[str] = set()
    while todo:
        file, depth = todo.pop()
        if file in seen:
            continue
        seen.add(file)
        text = paths.startup_text(file)
        if text is None:
            return True
        plain = joined(text)
        if STARTUP_DOTS.search(plain) is not None or lettered_dots(plain):
            return True
        for found in SOURCE_LINE.finditer(text):
            start = found.end()
            # Limit the amount lexed per match when many commands share a physical line.
            line, newline, _rest = text[start : start + LONGEST_NAME].partition("\n")
            target = sourced(line) if newline or len(line) < LONGEST_NAME else None
            if target is None or depth >= SOURCED_DEPTH:
                return True
            todo.append((target, depth + 1))
    return False


def sourced(line: str) -> str | None:
    """The absolute path in the first complete shell word of the rest of a source line.
    Resolve only literal paths and the supported leading home or ZDOTDIR expansions.
    For an incomplete line, a dialect-specific quote or another uncertain expansion, return None."""
    tokens = None if line.endswith("\\") or "\r" in line or "\x00" in line else lex(line, "plain")
    if tokens is None or len(tokens) == 0:
        return None
    if tokens[0][0] != "word" or (
        len(tokens) > 1 and tokens[1][0] == "op" and tokens[1][1].startswith(("(", "<(", ">("))
    ):
        return None
    path = tokens[0][1]
    variable = HOME_VARIABLE.match(path) or ZDOTDIR_VARIABLE.match(path)
    if variable is not None:
        name = variable[0]
        quoted = line.startswith('"' + name)
        if not (quoted or line.startswith(name)):
            return None
        value = HOME if HOME_VARIABLE.fullmatch(name) else os.environ.get("ZDOTDIR", "")
        if not value or (not quoted and any(char in value for char in " \t\n")):
            return None
        path = value + path[variable.end() :]
    elif path.startswith("~"):
        prefix = path.partition("/")[0]
        if isinstance(path, Quoted) and path.quote_at <= len(prefix):
            return None
        path = expanded(path)
    return path if path.startswith("/") and re.search(r"[$`*?\[{}^#~]", path) is None else None


def denied(call: Call, deny: tuple[Rule, ...], reading: Reading | None = None) -> str | None:
    """The reason that the `deny` list refuses a path of the call, a path that it reads below, or a
    word of its shell command, read as `reading` says, or a path that a program of the command
    reaches with a pattern of its own (program_refused), or None. A glob of a word is expanded as
    the shell expands it (Disk); one of a path of the call is not. The textual test reads at most
    GLOB_TOTAL characters of glob parts in the call (spent_on)."""
    reading = reading or Reading()
    fixed = Disk(by_segment=reading.segment_glob)
    for raw, wide in (*((path, False) for path in call.paths), *((path, True) for path in call.wide)):
        refused = refused_path(raw, call.cwd, ("deny", deny), wide=wide, disk=fixed)
        if refused is not None:
            return refused
    if call.action != "shell":
        return None
    plain = joined(call.command)
    disk = Disk(
        by_segment=reading.segment_glob,
        expands=True,
        directories=directories(call.command, call.cwd),
        dots=DOTS.search(plain) is not None or lettered_dots(plain) or startup_dots(),
        spent=[0],
    )
    disks = {False: disk, True: replace(disk, loose=True)}
    globs: list[ProgramGlob] = []
    for raw, wide, loose in command_words(call.command, reading, globs=globs):
        refused = refused_path(raw, call.cwd, ("deny", deny), wide=wide, disk=disks[loose])
        if refused is not None:
            return refused
    left = [WALKS * WALKED]
    for glob in dict.fromkeys(globs):
        refused = program_refused(glob, disk, ("deny", deny), disk.spent, left)
        if refused is not None:
            return refused
    return None


def written(call: Call, location: str) -> Verdict:
    """The verdict of the `edit` and `ask` lists on each path of a call that writes or edits."""
    edit = path_rules(location, "edit")
    if isinstance(edit, str):
        return Verdict("deny", edit)
    ask = path_rules(location, "ask")
    if isinstance(ask, str):
        return Verdict("deny", ask)
    return edited(call, edit, ask)


def edited(call: Call, edit: tuple[Rule, ...], ask: tuple[Rule, ...]) -> Verdict:
    """Deny a path of the call that `edit` refuses, else ask for one that `ask` matches."""
    for raw in call.paths:
        refused = refused_path(raw, call.cwd, ("edit", edit), wide=False)
        if refused is not None:
            return Verdict(
                "deny", f"Refused by the path guard: {refused}. Do not make the change in another form."
            )
    for raw in call.paths:
        asked = refused_path(raw, call.cwd, ("ask", ask), wide=False)
        if asked is not None:
            return Verdict("ask", f"The path guard asks the user: {asked}.")
    return PASS


def ruled(command: str, location: str) -> Verdict:
    """The verdict of the `bash_deny` and `bash_ask` lists on the segments of `command`."""
    bash_deny = bash_rules(location, "bash_deny")
    if isinstance(bash_deny, str):
        return Verdict("deny", bash_deny)
    bash_ask = bash_rules(location, "bash_ask")
    if isinstance(bash_ask, str):
        return Verdict("deny", bash_ask)
    try:
        hit = matched(bash_deny, command)
        if hit is not None:
            return Verdict(
                "deny",
                f"Refused by the settings template's rule Bash({hit}). "
                "Do not run the command in another form.",
            )
        asked = matched(bash_ask, command)
    except TooLargeError:
        return Verdict(
            "deny",
            "Refused by the path guard: nested command segments exceed the size limit.",
        )
    if asked is not None:
        return Verdict("ask", f"The settings template's rule Bash({asked}) asks the user.")
    return PASS


@functools.cache
def present(location: str) -> dict[str, object] | str | None:
    """The path list at `location`, read once per process (loaded); None when there is no file there,
    or the reason that it cannot be used."""
    try:
        contents(location)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as error:
        return f"{type(error).__name__}: {error}"
    return loaded(location)


def local_rules(location: str) -> tuple[tuple[Rule, ...], tuple[Rule, ...] | None] | str:
    """The `deny` rules and the `allow` rules of an optional path list at `location`: none when there
    is no file there, and `allow` None when it holds no `allow`; the reason to refuse every call when
    the file cannot be used. An `allow` rule matches with case."""
    found = present(location)
    if found is None:
        return (), None
    if isinstance(found, str):
        return f"The path list {location} cannot be used ({found}), so the call is blocked. {CLOSED}"
    lists: dict[str, list[str]] = {}
    for key in ("deny", "allow"):
        items = strings(location, found, key) if key in found else []
        if isinstance(items, str):
            return items
        if key in found:
            lists[key] = items
    deny = tuple((glob, rule(glob), literal_prefix(glob).lower()) for glob in lists.get("deny", []))
    if "allow" not in lists:
        return deny, None
    return deny, tuple((glob, rule(glob, ignore_case=False), literal_prefix(glob)) for glob in lists["allow"])


def outside(call: Call, allow: tuple[Rule, ...] | None) -> str | None:
    """The reason that a path of the call that ALLOW_PATH reads lies outside `allow`, or None: a path
    with a glob character is cut to its directory before it."""
    if allow is None:
        return None
    for text in (call.command if call.action == "shell" else "", *call.paths, *call.wide):
        for found in ALLOW_PATH.finditer(text):
            path = absolute(found.group(1), "/")
            glob = re.search(r"[*?\[]", path)
            if glob is not None:
                path = path[: path.rfind("/", 0, glob.start())] or "/"
            if not any(pattern.fullmatch(path) for _name, pattern, _prefix in allow):
                names = ", ".join(name for name, _pattern, _prefix in allow)
                return f"{path} is outside the paths this session may use: {names}"
    return None


def check_paths(call: Call, lists: Lists) -> Verdict:
    """Deny a call that reaches a path of `lists.deny` or one outside `lists.allow`, or a write to a
    path of `lists.edit`; ask for a write to a path of `lists.ask`."""
    try:
        refused = denied(call, lists.deny, lists.reading) or outside(call, lists.allow)
        if refused is None and call.action in ("write", "edit"):
            return edited(call, lists.edit, lists.ask)
    except NeedsCwdError as error:
        return needs_cwd("path list", call.command if call.action == "shell" else str(error))
    return PASS if refused is None else refusal(refused)


def in_place(call: Call) -> Verdict:
    """Deny a shell command that edits a file in place, such as `sed -i`, with a short reason."""
    if call.action != "shell" or not any(
        tool in joined(call.command) for tool in no_shell_file_write.INPLACE_TOOLS
    ):
        return PASS
    text, _ = no_shell_file_write.cut_heredocs(call.command)
    for words, _, _ in no_shell_file_write.segments_of(text, {}):
        at = command_word(words)
        if at is None:
            continue
        tool = program(words[at])
        if tool in no_shell_file_write.INPLACE_TOOLS and no_shell_file_write.inplace(tool, words[at + 1 :]):
            return Verdict(
                "deny",
                "Refused: an in-place shell edit (sed -i, perl -pi, awk -i). "
                "Change a file with the edit tool, or write a new file with the write tool.",
            )
    return PASS
