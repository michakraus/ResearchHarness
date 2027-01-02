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
runs. A relative path of a call that names no working directory is refused, since the check cannot
place it. A path with a glob character, GLOB, is checked as it is, against each rule as a glob
(`overlaps`), and again cut to its directory before the glob character. The glob is refused when it
can match a path of the rule in which a literal character of its glob part stands at a literal
character of the rule, so `.e*` reaches `**/.env` and `*`, `*.py` and `build/*` reach no basename
rule. A word of a command with a glob is also expanded as the shell expands it against the file
system (`on_disk`), in each working directory where the command can run it (`directories`), and
each path that it gives is checked, so `*` is refused beside a `server.key`: the expansion adds
refusals to the textual test and removes none. A glob word's variable whose value the check knows
is resolved first (`resolved`): a literal assignment earlier in the command that runs whenever the
word does, and the only one of its name, else the guard's environment for a name that the command
does not assign (`known_values`); none after a part that can set a variable in a way that the check
does not read (`opaque`), and none at all where a loop or a function can run a word again after
such a part. In a command that can set `HOME` (`home_set`), a leading `~` of a glob word is read as
that `HOME` (`rehomed`). Where the listing cannot place or list the directory of the glob, a `$`
that is left before the glob name or in it, but text in single quotes in it (`literal_dollars`), or
a listing past LISTED entries (`UNLISTED`), every glob gets the full textual test, which refuses it
when it and a rule can match one path at all, each variable that is left read as any text
(`free_texts`). Where it does not settle the expansion for another reason, as a directory that does
not exist, or the word is loose (`Word`), only a glob of wildcards alone (`wildcards_only`) gets
the full test, and any other glob keeps the anchored one, since the full test would refuse `*.py`
beside `**/id_rsa*`. A pattern that a program matches itself, the `-name`, `-path` or `-regex` of
`find`, the `-g` of `rg`, the `--include` of `grep`, the `-P` of `tree` and the pattern of `fd`
(`program_globs`), is also matched as that program matches it, each item of its braces too
(`program_items`), against the paths that it walks below its start directories (`program_refused`),
within WALKED entries for one pattern and WALKS times as many for all the patterns of the call;
where that walk does not settle it, the pattern gets the full test there. A wildcard of both tests
matches a leading dot when the command names an option of DOTS or gives zsh's `-4`
(`lettered_dots`), or the frontend's shell gets one before the command (`startup_dots`), also in a
file that a startup file sources. Both tests read a run of `*` as one (`collapsed`); a glob name
whose shortest match is longer than NAME_MAX matches no name and needs neither test, and one that
can match a name and is longer than LONGEST_NAME refuses its word (`fitted`), and so does a glob
part longer than GLOB_PART, or one past GLOB_TOTAL characters of the glob parts of the call
(`spent_on`). The check lists directories and reads no file but the startup files of a shell. The
cut path is wide, and so is every path of `Call.wide`, every word of a command that reads below
(`recursive`), and the word after `cd` or `pushd`: a wide path is refused when it holds the literal
prefix of an absolute rule (`literal_prefix`).

THE WORDS of a command are those of each reading of `shell.readings` with `nested`, so also the
words of a script of `sh -c`, `bash -c` or `eval`; each item of a word's brace expansion, nested
braces and sequences included, and of its zsh groups `(a|b)`, with a `*` for a bash `extglob`
group `*(...)`, `+(...)` or `!(...)` (`expansions`); and each part of those that `=`, `:`, `,` or
`#` separates, and the glob with each `a#` or `a##` as a `*` (zsh's `extendedglob` reads `a#` as a
pattern that matches no `a` or more), each also cut at a `~` that is not its first character
(zsh's `a~b`); each also with each name that holds a `^` outside quotes cut there and ended with a
`*`, zsh's negation (`negated`, `carets`); the same of the word with each parameter expansion
`${x:-word}` replaced by its word (`defaulted`). A word whose expansion is too large is also
checked whole as a wide path, and as the globs that together match each of its items (`starred`). A
command that no reading reads, as one with a quote that does not close, gives the text between
blanks, quotes and control characters (`FALLBACK`). The pieces that zsh reads as a pattern with
groups, which `lex` splits at `(` and `|`, give their words too (`grouped`), and so does the text
of each command substitution, `$(...)` or a backquote, outside a single quote or a quoted heredoc,
and of each script, of `sh -c`, `eval` or `trap`, read the same way to NESTING levels
(`inner_texts`); an arithmetic expression opens no heredoc there (`scanned`). The script of a
`trap` runs after the parts that follow it, so it is loose when any part of the command can write,
and a `trap` whose script can write loosens the parts after it (`writes`). A word that any of them
gives is checked, so a reading cannot hide one. In a reading, a word `--exclude=<pattern>` or
`--exclude-dir=<pattern>` before a `--`, in a part whose program is one of EXCLUDING (`excluded`),
gives itself and each item of its expansions, each also cut at its first `#`, and not its parts at
`=` or `:`: the pattern names what the program leaves out, and each item is the file that an option
before it, such as `grep -f`, would open.

THE BASH RULES apply to each segment of the command (`segments`), in each of its two lines: as
written, and with each backslash-newline read as a line break. A rule matches the words of a
segment from any of its words (`bash_matcher`): those of each reading of the segment, with `nested`
as for THE WORDS, those of the reading that takes no `#` as a comment, or, when no reading reads
it, the text between blanks, and those of each segment of the script of a `trap` (`segment_words`).
A `bash_deny` rule refuses, a `bash_ask` rule asks. A rule meets only the word lists that hold each
of its needed texts (`needed`), which one search of the joined word lists per needed text finds.

A TABLE WITHOUT BASH RULES (`check_paths`) takes its lists as `Lists`: `deny`, `edit` and `ask`,
any rules that the table adds, and an `allow` list, which refuses each path outside it that
ALLOW_PATH reads. Its `Reading` adds to the words of a command: each home path and each absolute
path below a directory of user data that TEXT_PATH finds in the text, wherever it stands, wide
after a `cd`; every word of a part that runs `cd` or `pushd`, as a wide path, and the home, wide,
for a `cd` with no directory or with `-`, also where a part ends at a backquote (`cd_words`); and
it lets a glob path reach only the names that its glob segment matches (`segment_glob`).

It is a text check: a path that a command builds at run time passes it.
"""

import bisect
import functools
import os
import posixpath
import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import cast

from . import HarnessError, dir_track, no_shell_file_write, paths
from .contract import PASS, Call, Verdict, needs_cwd
from .glob_match import (
    ANY,
    ASCII_MAX,
    DEEP,
    DOT_STAR,
    DOTTED,
    FITS,
    GLOB,
    GLOB_PART,
    GLOB_TOTAL,
    GREEK_SIGMA,
    LITERAL,
    LONGEST_NAME,
    NAME,
    NAME_MAX,
    NESTED,
    NEVER_TEST,
    NO_NAME,
    OUTSIDE,
    SHOWN,
    SIGMA_LOWER,
    SLASH,
    SPANS,
    SPECIAL_FOLDS,
    STARS,
    TOO_LONG,
    TURKISH_I,
    WILD,
    WILDCARD,
    Automaton,
    BracketMemo,
    Builder,
    Move,
    NameMatcher,
    Rule,
    Test,
    after_text,
    bracket,
    bracket_closes,
    bracket_end,
    bracket_pattern,
    candidates,
    closure,
    collapsed,
    compile_name,
    crossing,
    fitted,
    folded_range,
    glob_automaton,
    glob_step_variants,
    glob_steps,
    glob_token_variants,
    glob_tokens,
    literal,
    literal_moves,
    literal_prefix,
    match_runs,
    name_pattern,
    named_glob,
    no_name,
    non_ascii_folds,
    overlaps,
    rule,
    rule_automaton,
    rule_prefix,
    rule_states,
    segment_glob,
    shared,
    shortest,
    spent_on,
    stepped,
    wildcards_only,
)
from .jsonio import loads
from .paths import contents
from .program_globs import (
    DEPTH,
    FD_EXEC,
    FD_LONG,
    FD_SHORT,
    FDS,
    FIND_LEADING,
    FIND_PRINT,
    FIND_TESTS,
    FINDS,
    GREP_LONG,
    GREP_SHORT,
    GREPS,
    HOME,
    HOME_VARIABLE,
    PROGRAM_ITEMS,
    RG_LONG,
    RG_SHORT,
    RIPGREPS,
    TREE_LONG,
    TREE_SHORT,
    TREES,
    WALKED,
    WALKS,
    Disk,
    ProgramGlob,
    expand_path,
    fd_globs,
    find_globs,
    is_directory,
    normal,
    option_words,
    policy_names,
    program_free_texts,
    program_globs,
    program_items,
    program_matcher,
    program_paths,
    program_refused,
    program_starts,
    search_globs,
    tree_globs,
    user_home,
)
from .shell import REDIRECTION, Quoted, command_word, commands, joined, lex, program, readings
from .word_expand import (
    BACKQUOTE_ESCAPE,
    CARET,
    CASE_WORD,
    COMMAND_LEAD,
    GROUP,
    HEREDOC_WORD,
    ITEMS,
    LETTERS,
    LONGEST,
    NESTING,
    NUMBERS,
    PARAMETER,
    RUN_BREAK,
    SCAN_STOP,
    SEGMENT_TEXT_LIMIT,
    SHELL_SET,
    VARIABLE,
    Context,
    Heredoc,
    Level,
    LiteralTilde,
    QuotedLiteralTilde,
    TooLargeError,
    Word,
    add_word,
    all_defaulted,
    alternatives,
    arithmetic_end,
    at_command,
    brace,
    brace_pairs,
    braces,
    bracket_pairs,
    carets,
    defaulted,
    expansions,
    group_globs,
    group_has_slash,
    grouped,
    heredoc_bodies,
    inner_texts,
    int_width,
    negated,
    opened_cases,
    quote_end,
    repeated,
    resolved,
    scanned,
    segments,
    sequence,
    simple_parts,
    starred,
    substituted,
    substitution_bodies,
    trap_bodies,
    trap_body,
    unquoted,
    variable_word,
    word_texts,
)

__all__ = [
    "AGAIN",
    "ALLOW_PATH",
    "ALL_DEPTHS",
    "ANY",
    "ASCII_MAX",
    "ASSIGNED",
    "ASSIGNMENT",
    "ASSIGN_APPEND",
    "BACKQUOTE_ESCAPE",
    "CARET",
    "CASE_WORD",
    "CD_TARGET",
    "CHANGER",
    "CHANGERS",
    "CLOSED",
    "COMMAND_LEAD",
    "COMPOUND",
    "DECLARING",
    "DEEP",
    "DEPTH",
    "DIRECTORIES",
    "DOTS",
    "DOTTED",
    "DOT_OPTIONS",
    "DOT_STAR",
    "EXCLUDE",
    "EXCLUDING",
    "FALLBACK",
    "FDS",
    "FD_EXEC",
    "FD_LONG",
    "FD_SHORT",
    "FINDS",
    "FIND_LEADING",
    "FIND_PRINT",
    "FIND_TESTS",
    "FITS",
    "GIT_PROGRAM",
    "GLOB",
    "GLOB_PART",
    "GLOB_TOTAL",
    "GREEK_SIGMA",
    "GREPS",
    "GREP_LONG",
    "GREP_SHORT",
    "GROUP",
    "HEREDOC_WORD",
    "HOME",
    "HOME_LEAD",
    "HOME_NAMED",
    "HOME_VARIABLE",
    "INTO",
    "ITEMS",
    "LEAD",
    "LETTERED",
    "LETTERS",
    "LETTER_DOTS",
    "LISTED",
    "LITERAL",
    "LONGEST",
    "LONGEST_NAME",
    "LOOPS",
    "LOOSE",
    "NAME",
    "NAMED",
    "NAME_MAX",
    "NAMING",
    "NESTED",
    "NESTING",
    "NEVER_TEST",
    "NO_INDEX",
    "NO_NAME",
    "NUMBERS",
    "OTHER_QUOTING",
    "OUTSIDE",
    "PARAMETER",
    "PART_BREAK",
    "PROGRAM_ITEMS",
    "QUIET",
    "QUOTING",
    "READ_ONLY",
    "READ_ONLY_GIT",
    "RECURSIVE",
    "RECURSIVE_OPTION",
    "RECURSIVE_PROGRAM",
    "REPEATING",
    "REPEATS",
    "RG_LONG",
    "RG_SHORT",
    "RIPGREPS",
    "RUN_BREAK",
    "SCAN_STOP",
    "SEGMENT_TEXT_LIMIT",
    "SETTLED",
    "SHELL_SET",
    "SHOWN",
    "SIGMA_LOWER",
    "SINGLE_QUOTED",
    "SLASH",
    "SOURCED_DEPTH",
    "SOURCE_LINE",
    "SOURCING",
    "SPANS",
    "SPECIAL_FOLDS",
    "STARS",
    "STARTUP_DOTS",
    "SUBSTITUTION",
    "TEXT_PATH",
    "TILDE_DIRECTORY",
    "TOO_LONG",
    "TREES",
    "TREE_LONG",
    "TREE_SHORT",
    "TURKISH_I",
    "UNLISTED",
    "UNPLACED",
    "VARIABLE",
    "WALKED",
    "WALKS",
    "WILD",
    "WILDCARD",
    "WORD_BREAK",
    "ZDOTDIR_VARIABLE",
    "ZSHENV",
    "Automaton",
    "BashRule",
    "BracketMemo",
    "Builder",
    "Context",
    "Disk",
    "Heredoc",
    "Level",
    "Lists",
    "LiteralTilde",
    "Matcher",
    "Move",
    "NameMatcher",
    "NeedsCwdError",
    "ProgramGlob",
    "QuotedLiteralTilde",
    "Reading",
    "Rule",
    "Test",
    "TooLargeError",
    "Word",
    "absolute",
    "add_word",
    "after_text",
    "all_defaulted",
    "alternatives",
    "anchored",
    "arithmetic_end",
    "assignment_value",
    "at_backquotes",
    "at_command",
    "bash_matcher",
    "bash_rules",
    "body_writes",
    "brace",
    "brace_pairs",
    "braces",
    "bracket",
    "bracket_closes",
    "bracket_end",
    "bracket_pairs",
    "bracket_pattern",
    "candidates",
    "carets",
    "cd_words",
    "check",
    "check_paths",
    "closure",
    "collapsed",
    "command_words",
    "compile_name",
    "crossing",
    "defaulted",
    "denied",
    "directories",
    "edited",
    "excluded",
    "expanded",
    "expansions",
    "fd_globs",
    "find_globs",
    "fitted",
    "folded_range",
    "free_texts",
    "glob_automaton",
    "glob_step_variants",
    "glob_steps",
    "glob_token_variants",
    "glob_tokens",
    "glob_word",
    "group_globs",
    "group_has_slash",
    "grouped",
    "heredoc_bodies",
    "home_set",
    "in_place",
    "inner_texts",
    "int_width",
    "is_directory",
    "kept",
    "known_values",
    "lettered_dots",
    "listed",
    "literal",
    "literal_dollars",
    "literal_moves",
    "literal_prefix",
    "loaded",
    "local_rules",
    "loosened",
    "match_runs",
    "matched",
    "move_target",
    "moves",
    "name_pattern",
    "named_glob",
    "needed",
    "negated",
    "no_name",
    "non_ascii_folds",
    "normal",
    "on_disk",
    "opaque",
    "opened_cases",
    "option_words",
    "other_targets",
    "outside",
    "overlaps",
    "path_rules",
    "path_text",
    "placed",
    "policy_names",
    "present",
    "program_free_texts",
    "program_globs",
    "program_items",
    "program_matcher",
    "program_paths",
    "program_refused",
    "program_starts",
    "quote_end",
    "quoted_only",
    "recursive",
    "refusal",
    "refused_path",
    "rehomed",
    "repeated",
    "resolved",
    "rule",
    "rule_automaton",
    "rule_prefix",
    "rule_states",
    "ruled",
    "scanned",
    "search_globs",
    "segment_glob",
    "segment_words",
    "segments",
    "sequence",
    "shared",
    "shortest",
    "simple_parts",
    "sourced",
    "spent_on",
    "starred",
    "startup_dots",
    "stepped",
    "strings",
    "substituted",
    "substitution_bodies",
    "trap_bodies",
    "trap_body",
    "tree_globs",
    "unknowable",
    "unquoted",
    "user_home",
    "variable_word",
    "walked",
    "wildcards_only",
    "word_lists",
    "word_texts",
    "writes",
    "written",
]

type Matcher = Callable[[list[str], str], bool]
type BashRule = tuple[str, Matcher, tuple[str, ...]]

# A command that names `HOME` but as `$HOME` or `${HOME}`, as `HOME=d`, `export HOME` or
# `read HOME` (`home_set`).
HOME_NAMED = re.compile(r"(?<![\w${])HOME(?!\w)")
# A leading `~`, `$HOME` or `${HOME}` of a word (`rehomed`).
HOME_LEAD = re.compile(r"(?:~|\$HOME|\$\{HOME\})(?=/|$)")
# A leading `~+` or `~-` of a word, the shell's `$PWD` and `$OLDPWD`, or `~N`, `~+N` or `~-N`, an
# entry of its directory stack (`glob_word`).
TILDE_DIRECTORY = re.compile(r"~(?:[+-][0-9]*|[0-9]+)(?=/|$)")
# A command that reads below its paths (`recursive`): a program that always does, one of
# RECURSIVE_PROGRAM with a RECURSIVE_OPTION after it in the same part of the command (PART_BREAK),
# or `git diff --no-index` (NO_INDEX).
RECURSIVE = re.compile(r"\b(?:find|rg|tree|du|tar|zip|rsync|walkdir|readdir)\b")
RECURSIVE_PROGRAM = re.compile(r"\b(?:grep|egrep|ls|cp|chmod|chown|diff)\b")
RECURSIVE_OPTION = re.compile(r"\s(?:--recursive\b|-[A-Za-z]*[rR])")
NO_INDEX = re.compile(r"\bgit\b.*\bdiff\b.*\s--no-index\b")
PART_BREAK = re.compile(r"[|;&\n]")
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
ASSIGN_APPEND = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\+?=")
# The programs whose options of EXCLUDE take a pattern of the names that the program leaves out,
# not a path that it reads: such an option's word is checked whole, not by its parts
# (`command_words`). Each item of its expansion, cut at its first `#`, is still the file that an
# option before it opens.
EXCLUDING = frozenset({"rsync", "tar", "gtar", "bsdtar", "grep", "egrep", "fgrep", "du"})
EXCLUDE = frozenset({"--exclude", "--exclude-dir"})
# The most entries that the expansion of one glob word lists (`on_disk`): past it, the expansion
# gives no path (`overlaps` still reads the word).
LISTED = 5000
# How far a listing settles the expansion of a glob word (`on_disk`): it does; it does not, for a
# reason that a program or a part of the command can also give, so that only a glob of wildcards
# alone gets the full textual test; it does not, since the check cannot place or list the
# directory that the glob is below, so that every glob gets the full test.
SETTLED, LOOSE, UNLISTED = 0, 1, 2
# A name of a glob that stands for any directories below, hidden ones and links included: what a
# program that reads below adds before its word (`on_disk`).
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
# The most working directories in which the check expands a relative glob (`directories`).
DIRECTORIES = 16
# A text that lets a wildcard match a leading dot: bash's `dotglob` or `GLOBIGNORE`, zsh's
# `GLOB_DOTS` in any case and with any underscores, or a zsh glob qualifier that holds `D`; the
# check reads it in the shell's joined readings.
DOT_OPTIONS = r"(?i:dot_?glob|g_*l_*o_*b_*d_*o_*t_*s|globignore)"
DOTS = re.compile(DOT_OPTIONS + r"|\((?:#q)?[^()|\s]*D[^()|\s]*\)")
# The options of DOTS alone, as a startup file names them (`startup_dots`).
STARTUP_DOTS = re.compile(DOT_OPTIONS)
# The commands whose single-letter option `4` is zsh's `GLOB_DOTS`, as in `set -4` (`lettered_dots`).
LETTERED = frozenset({"set", "setopt", "zsh"})
LETTER_DOTS = re.compile(r"-[A-Za-z0-9]*4[A-Za-z0-9]*")
# The startup files that a non-interactive zsh reads before the command, beside `~/.zshenv` and
# `$ZDOTDIR/.zshenv` (`startup_dots`).
ZSHENV = ("/etc/zshenv", "/etc/zsh/zshenv")
# A `source` or `.` where a command starts in a startup file, also at the start of a quote, as in
# `eval ". x"`; the argument starts after the match and is read by `sourced`.
SOURCE_LINE = re.compile(
    r"(?:^|[;&|({\"'`]|\b(?:then|do|else)\b)[ \t]*"
    r"(?:(?:builtin|command)[ \t]+)?(?:source|\.)[ \t]+",
    re.MULTILINE,
)
SOURCED_DEPTH = 4
# A leading `$ZDOTDIR` or `${ZDOTDIR}` of a sourced file (`sourced`).
ZDOTDIR_VARIABLE = re.compile(r"(?:\$ZDOTDIR|\$\{ZDOTDIR\})(?=/|$)")
# The programs after which a glob of the same command is listed as it stands (`writes`): they write
# no file and move the shell only where `directories` follows it. Any other program, a command word
# with a `$` or a backquote, and a source of a file (SOURCING) can write into a directory first or
# move the shell, so a glob after them is loose (`loosened`). `git` is read-only with a subcommand
# of READ_ONLY_GIT. A redirection to a file other than one of QUIET writes too.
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
# A command substitution in a word, which runs a command also inside a double quote (`writes`).
SUBSTITUTION = re.compile(r"\$\(|`")
# An assignment of a variable through which `git diff`, `log` or `show` runs a program: the
# external diff, or a configuration such as `diff.external` or a `textconv` (`writes`).
GIT_PROGRAM = re.compile(r"GIT_(?:EXTERNAL_DIFF|CONFIG\w*)=")
# The words that open a part that a loop runs again after the parts that follow it (`loosened`):
# the condition of a `while` or an `until` loop and the body after `do`; and the words after which
# a `{` opens the body of a loop, as in zsh's `for x in a b; { ... }` and `repeat 2 { ... }`.
REPEATS = frozenset({"while", "until", "do"})
LOOPS = frozenset({"for", "foreach", "select", "repeat", "while", "until"})
# The words that make a part one that can run again after the parts that follow it, anywhere in it,
# as after the `then` of `if x; then for ...`: a loop and the body of a function, which a `()`
# after its name opens too (`known_values`).
AGAIN = LOOPS | {"function"}
# A name that a command names in another way, which can give it a value that the check does not
# know (`unknowable`): a word such as the `d` of `for d in`, `read d` or `unset d`, a `${NAME` with
# an operator after the name, or a `$NAME` inside single quotes, which is no variable there.
NAMED = re.compile(r"(?<![$\w{])([A-Za-z_][A-Za-z0-9_]*)(?![\w=])|\$\{([A-Za-z_][A-Za-z0-9_]*)[^}\w]")
SINGLE_QUOTED = re.compile(r"'[^']*'")
# Outside the single quotes of a command, each with a NUL in its place, a quoting other than
# theirs: a backslash, a double quote, a backquote, a quote left open, a comment, a heredoc, or the
# `$` of an ANSI-C or a locale quote (`quoted_only`).
OTHER_QUOTING = re.compile(r"[\\\"`'#]|<<|\$\x00")
# The words that make a part's assignments set the shell's variables, but `local`, which sets none
# outside a function in bash.
DECLARING = frozenset({"export", "declare", "typeset", "readonly"})
# The builtins that set a variable that one of their words names, which a `$` or a backquote in a
# word hides from the check (`opaque`); `printf` and `print` set one only with `-v`.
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
# follows (`known_values`): past it, each of them is unknown.
ASSIGNED = 64
# The words that open a compound command or the body of a function, after which an assignment may
# not run (`resolved`).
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
        found = RECURSIVE_PROGRAM.search(part)
        if found is not None and RECURSIVE_OPTION.search(part, found.end()) is not None:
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


@functools.cache
def path_rules(location: str, key: str) -> tuple[Rule, ...] | str:
    """(glob, pattern, literal prefix in lower case) of each glob of the list `key`, or the reason
    to refuse the call."""
    globs = listed(location, key)
    if isinstance(globs, str):
        return globs
    return tuple((glob, rule(glob), literal_prefix(glob).lower()) for glob in globs)


def expanded(raw: str) -> str:
    """`raw` with a leading `~`, `~user`, `$HOME` or `${HOME}` expanded as the shell expands it."""
    return expand_path(raw, home=HOME)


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


def walked(start: str, pattern: list[str], budget: list[int], *, dots: bool) -> list[str] | None:
    """The paths below the directory `start` that the names of `pattern` match, as the shell
    expands them: `**` and `***` any one name, as bash without `globstar` reads them, and any
    directories below, `***` also through a link; ALL_DEPTHS any directories below, through a link
    and hidden ones included, each to DEPTH names; `.`, `..` and an empty name the directory itself
    or its parent; any other name each entry that `name_pattern` matches, also `.` and `..` for a
    name that starts with a `.`, and a directory where more names follow. None when a name cannot
    be read, a directory cannot be listed, the listings pass `budget`, or a `**` passes DEPTH."""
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
        deep_dir = segment in ("**", "***", ALL_DEPTHS)
        matcher = None if segment == ALL_DEPTHS else name_pattern("*" if deep_dir else segment, dots=dots)
        if deep_dir:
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
            if deep_dir and (itself if segment == "**" else is_dir) and hidden:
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
    name that is no directory: the glob expands to nothing there unless a part before it makes the
    directory, which the rule of a part that can write covers. Of a wide word, the expansion is the
    shell's, in that directory alone: a program's walk below that passes LISTED leaves it settled."""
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
        listed_paths = walked(start, pattern, budget, dots=disk.dots or wide)
        whole = walked(start, names[first:], [LISTED], dots=disk.dots) if wide else listed_paths
        state = state if whole is not None else UNLISTED
        found.extend((listed_paths if listed_paths is not None else whole) or ())
    return found, state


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


def _match_concrete(
    names: list[tuple[str, bool, NameMatcher | None]],
    kind: str,
    rules: tuple[Rule, ...],
) -> str | None:
    """Return a refusal reason if any concrete or wide path in `names` matches `rules`."""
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
    return None


def refused_path(
    raw: str, cwd: str | None, named: tuple[str, tuple[Rule, ...]], *, wide: bool, disk: Disk | None = None
) -> str | None:
    """The reason that the rules of `named`, (the name of the list, its rules), refuse the path
    `raw`, or None. A path with a glob character is checked as it is, against each rule as a glob
    (`overlaps`), and again cut to its directory before the first glob character, which is wide.
    When `disk` expands it, a glob path is also expanded against the file system (`on_disk`), and
    each path that it gives is checked: the expansion adds refusals to the textual test and removes
    none. Both read the glob collapsed; a glob that matches no name (NO_NAME) needs neither, and
    one whose name is too long for the textual test (TOO_LONG), or whose glob part is too long for
    it alone or with the glob words of the call before it (`spent_on`), is refused (`fitted`). The
    textual test is the full one (`overlaps` with `free`, `free_texts`) for a glob whose expansion
    the listing does not settle (`on_disk`), and for a glob of wildcards only (`wildcards_only`)
    that `disk` reads as loose; a wildcard matches a leading dot there when `disk.dots`. A wide
    path, one that the call reads below, is refused when it holds the literal prefix of an absolute
    rule; with `disk.by_segment`, the cut path holds only the prefixes whose name below it the glob
    segment matches (`segment_glob`), none for a glob that matches no name."""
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
    hit = _match_concrete(names, kind, rules)
    if hit is not None:
        return hit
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


def unknowable(command: str) -> frozenset[str]:
    """The names of the variables whose value `command` can set in a way that the check does not
    read (NAMED), or names inside single quotes, where `$NAME` is no variable."""
    found = {first or second for first, second in NAMED.findall(command)}
    for quoted in SINGLE_QUOTED.finditer(command):
        found.update(first or second for first, second in VARIABLE.findall(quoted.group()))
    return frozenset(found)


def opaque(words: list[str]) -> bool:
    """Whether the part `words` can set a variable in a way that the check does not read
    (`known_values`): its command word holds a `$` or a backquote, runs `eval` or sources a file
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


def known_values(seq: list[tuple[bool, str]]) -> tuple[list[dict[str, str | None]], bool]:
    """(for each item of `seq`, the variables that a part before it assigns, each with its value
    where the check knows it, else None; whether a part of `seq` is opaque): a part of assignments
    alone, or after a word of DECLARING with no option, whose values hold no `$`, backquote or
    backslash, that a `;`, a newline, `&&` or `||` ends, and before which every part ended at a `;`
    or a newline and opened no compound command (COMPOUND), so that it runs whenever the item does.
    Any `+=` append assignment or any other non-literal assignment makes its base variable unknown,
    and so does a second assignment of the base name anywhere in `seq`, as in a loop that runs the
    item again after it; a name that `seq` assigns is unknown before its assignment too, not read
    from the guard's environment (`resolved`). After a part that can set a variable in a way that
    the check does not read (`opaque`), every name is unknown, also one of the guard's environment;
    in a `seq` with such a part and a loop or a function (AGAIN), which can run an item before it
    again after it, every name is unknown in every item. A `seq` that assigns more than ASSIGNED
    names leaves each of them unknown, and the values are copied only where one changes, so the
    cost is linear in the length of `seq`."""
    names = [
        word.partition("=")[0].rstrip("+") for is_word, word in seq if is_word and ASSIGN_APPEND.match(word)
    ]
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
    for is_word, text in [*seq, (False, "")]:
        states.append(values)
        if is_word:
            part.append(text)
            continue
        if text and REDIRECTION.fullmatch(text) is not None:
            continue
        assigned = [word for word in part if ASSIGN_APPEND.match(word)]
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
            base = name.rstrip("+")
            is_literal = (
                pure
                and certain
                and lasting
                and not name.endswith("+")
                and base not in twice
                and not re.search(r"[$`\\]", value)
            )
            known = assignment_value(word, value, values) if is_literal else None
            if values.get(base) != known:
                values = {**values, base: known}
        certain = certain and plain in ("", ";")
        again = again or plain == "()" or any(word in AGAIN for word in part)
        if not hidden and opaque(part):
            hidden, certain = True, False
            values = dict.fromkeys((*values, *os.environ))
        part = []
    if hidden and again:
        # A loop or a function body can run an item again after the opaque part.
        return [dict.fromkeys((*values, *os.environ))] * len(seq), hidden
    return states[: len(seq)], hidden


def quoted_only(command: str) -> frozenset[str]:
    """The names of each `$NAME` that stands inside single quotes in `command` and nowhere else,
    where it is no variable but text (`literal_dollars`); none when single quotes are not the only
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


def literal_dollars(text: str, literal_names: frozenset[str]) -> str:
    """The glob word `text` with the `$` of each `$NAME` dropped when every `$NAME` of it is one of
    `literal_names` (`quoted_only`), text that the lexer gives without its quotes, and none stands
    before its glob name, so that the check does not read it as a variable (`on_disk`). A `$` before
    the glob name stays, since a quoted text can be a script that a program runs later, as in
    `watch 'cat $D/serv*'`."""
    found = [first or second for first, second in VARIABLE.findall(text)]
    glob = WILDCARD.search(text)
    if not found or not set(found) <= literal_names or "$" in VARIABLE.sub("", text) or glob is None:
        return text
    if "$" in text[: text.rfind("/", 0, glob.start()) + 1]:
        return text
    return variable_word(text, VARIABLE.sub(lambda match: match.group()[1:], text))


def home_set(command: str) -> bool:
    """Whether `command` can give `HOME` another value than the guard's: it names `HOME`
    (HOME_NAMED), a part of a reading of it can set a variable in a way that the check does not
    read (`opaque`), as `eval`, `source`, `.` or `declare ${X}ME=d`, or no reading reads it."""
    if HOME_NAMED.search(QUOTING.sub("", command)) is not None:
        return True
    read = readings(command, nested=True)
    return read is None or any(opaque(words) for tokens in read for words in commands(tokens))


def rehomed(text: str, values: dict[str, str | None]) -> str:
    """The glob word `text` of a command that can set `HOME` (`home_set`) with a leading `~` or
    `$HOME` as the value of `HOME` that `values` knows, else as `${HOME-}`, a variable that the
    check leaves, so that its directory gets the full test (`on_disk`)."""
    found = HOME_LEAD.match(text)
    if found is None:
        return text
    known = values.get("HOME")
    out = ("${HOME-}" if known is None else known) + text[found.end() :]
    if out.startswith("~"):
        return QuotedLiteralTilde("./" + out) if isinstance(text, Quoted) else LiteralTilde("./" + out)
    return Quoted(out) if isinstance(text, Quoted) else out


def glob_word(
    text: str,
    values: dict[str, str | None],
    names: frozenset[str],
    *,
    homes: bool,
    literal_names: frozenset[str],
) -> str:
    """The word `text` as the check reads it: a glob word with a leading `~+` or `~-` with it as
    `$PWD` or `$OLDPWD`, as the shell reads it, and one with an entry of the directory stack, `~N`,
    `~+N` or `~-N`, which the check cannot know, as `$OLDPWD`; the check leaves both (SHELL_SET),
    so the word gets the full test (TILDE_DIRECTORY); a glob word of a command that can set `HOME`
    (`homes`) rehomed, and a glob word with a variable with each variable that `values` or the
    guard's environment knows resolved but those of `names` (`resolved`), and each `$NAME` of
    `literal_names` as text (`literal_dollars`); any other word as it is."""
    if WILDCARD.search(text) is None:
        return text
    found = TILDE_DIRECTORY.match(text)
    if found is not None:
        out = ("$PWD" if found.group(0) == "~+" else "$OLDPWD") + text[found.end() :]
        text = Quoted(out) if isinstance(text, Quoted) else out
    text = rehomed(text, values) if homes else text
    return literal_dollars(resolved(text, values, names), literal_names) if "$" in text else text


def body_writes(body: str) -> bool:
    """Whether the script `body` of a `trap` can write (`loosened`): a part of it writes, or no
    reading reads it."""
    read = readings(body, nested=True)
    return read is None or any(
        loosened([(kind == "word", text) for kind, text in tokens])[1] for tokens in read
    )


def at_backquotes(seq: list[tuple[bool, str]]) -> list[tuple[bool, str]]:
    """`seq` with each word cut at its backquotes, each backquote a separator: the reading in which
    a part ends at a backquote, so that `cd` before a substitution that expands to nothing, as in
    ``cd `true` ``, is a `cd` with no directory."""
    out: list[tuple[bool, str]] = []
    for is_word, text in seq:
        if not is_word or "`" not in text:
            out.append((is_word, text))
            continue
        for index, piece in enumerate(text.split("`")):
            if index:
                out.append((False, "`"))
            if piece:
                out.append((True, piece))
    return out


def cd_words(seq: list[tuple[bool, str]]) -> dict[tuple[str, bool], None]:
    """(word, True) of each word of a part of `seq` that runs `cd` or `pushd`, and ("~", True) for
    each such `cd` with no directory or with `-`, which moves home; in the sequence as given and
    with each part ended at a backquote (`at_backquotes`)."""
    found: dict[tuple[str, bool], None] = {}
    part: list[str] = []
    for is_word, text in [*seq, (False, ";"), *at_backquotes(seq), (False, ";")]:
        if is_word:
            part.append(text)
            continue
        for index, word in enumerate(part):
            before = part[index - 1] if index else None
            if word in INTO and (before is None or before in LEAD or ASSIGN_APPEND.match(before)):
                found.update(dict.fromkeys((w, True) for w in part))
                to = [w for w in part[index + 1 :] if not (w.startswith("-") and len(w) > 1)]
                if not to or to[0] == "-":
                    found["~", True] = None
        part = []
    return found


def excluded(seq: list[tuple[bool, str]]) -> set[int]:
    """The indices of the words of `seq` of the form `--exclude=<pattern>` or
    `--exclude-dir=<pattern>`, in a part whose program, the first word after any assignment or word
    of LEAD, is one of EXCLUDING, and before a `--` of that part. The word after a bare `--exclude`
    stays a word: that `--exclude` can be the argument of the option before it, as in
    `grep -e --exclude <file>`, and the word after it a file that the program reads."""
    found: set[int] = set()
    prog: str | None = None
    ended = False
    for index, (is_word, text) in enumerate(seq):
        if not is_word:
            prog, ended = None, False
            continue
        if prog is None:
            if text not in LEAD and not ASSIGN_APPEND.match(text):
                prog = text.rsplit("/", 1)[-1]
            continue
        if prog not in EXCLUDING or ended:
            continue
        if text == "--":
            ended = True
        elif text.split("=", 1)[0] in EXCLUDE and "=" in text:
            found.add(index)
    return found


def move_target(word: str, arguments: list[str], *, pushed: bool, homed: bool = True) -> str | None:
    """The directory that the move `word`, a word of CHANGERS, with the words `arguments` after it
    goes to, parsed through `dir_track`: the home for a `cd` or `chdir` with no directory; "" for
    no new one, a `popd` after a `pushd` of the same text or a `cd ""`; None on unknown flags,
    `UNPLACED`, a `cd -`, zsh's `cd old new`, a `pushd` with no directory or a `popd` with none
    before it, and, unless the home is the guard's (`homed`), a move to the home, a leading `~` or
    `$HOME`."""
    if word == "popd":
        move = dir_track.popd_move_args(arguments)
        return "" if pushed and move.kind in ("pop", "drop") else None
    if word == "pushd":
        move = dir_track.pushd_move_args(arguments)
        raw = move.target if move.kind == "push" else None
    elif word in ("cd", "chdir"):
        raw = dir_track.cd_move_args(arguments).target
    else:
        return None
    if raw is None:
        return None
    if not homed and (HOME_VARIABLE.match(raw) or re.match(r"~(?:/|$)", raw)):
        return None
    target = expanded(raw)
    if target == "-" or UNPLACED.search(target):
        return None
    return target


def moves(text: str, level: int = 0, *, homed: bool = True) -> list[str | None]:
    """The directory of each `cd`, `pushd`, `popd` or `chdir` of `text` in any reading, and of each
    text that it runs inside it to NESTING levels (`move_target`, `homed` passed on), up to the
    first that the check cannot place, None; [None] for a text that names one and that no reading
    reads."""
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
    `cwd`: `cwd`, and the directory of each move of the command (`moves`), a relative one below
    each directory before it. None when the check cannot place them: no `cwd`, a text that names a
    move that no reading names, a move that it cannot place, a relative move in a text that can
    repeat it (REPEATING), or one that the shell looks up in a `CDPATH` of the environment or of
    the command, any but `.`, `..` and one that starts with `./` or `../`; a move to the home in a
    command that can set `HOME` (`home_set`); or more than DIRECTORIES."""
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


def writes(words: list[str]) -> bool:
    """Whether the simple command `words` can write a file or move the shell where the check cannot
    follow: a word of it runs a command substitution, also in a quote (SUBSTITUTION), or sets a
    variable through which `git diff`, `log` or `show` runs a program (GIT_PROGRAM); its command
    word (`command_word`) holds a `$` or a backquote, or sources a file (SOURCING), or names a
    program outside READ_ONLY, or `git` with a subcommand outside READ_ONLY_GIT, or `trap` with a
    script that can write (`body_writes`). Any other part of assignments alone writes nothing."""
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


def loosened(seq: list[tuple[bool, str]]) -> tuple[list[bool], bool]:
    """(for each item of `seq`, whether a part of the command before its own can write into a
    directory first or move the shell where the check cannot follow (`writes`), or writes through a
    redirection to a file other than one of QUIET; whether any part of it can). A pipeline's parts
    run at once, so each part before counts. A part ends at each operator but a redirection. A loop
    runs a part again after the parts that follow it: when a part from the first that a loop
    repeats (REPEATS, or a `{` after a word of LOOPS) on writes, each item from there on counts
    too."""
    flags: list[bool] = []
    tainted = redirected = looped = wrote = False
    loop: int | None = None
    part: list[str] = []
    for index, (is_word, text) in enumerate(seq):
        flags.append(tainted)
        if is_word:
            if loop is None and ((not part and text in REPEATS) or (looped and text == "{")):
                loop = index
            looped = looped or text in LOOPS
            part.append(text)
            continue
        if REDIRECTION.fullmatch(text) is not None:
            target = seq[index + 1][1] if index + 1 < len(seq) and seq[index + 1][0] else ""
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
    """(word, wide, loose) of each word of `command` in any reading, of each item of its
    expansions, and of each part of those (`word_texts`), in their first order; also of each piece
    that zsh reads as a pattern with groups (`grouped`), and of each word of each text that it runs
    inside it (`inner_texts`), read the same way to NESTING levels, below which the FALLBACK words
    of the text are wide and loose. Every word is wide in a command that reads below (`recursive`),
    and the word after `cd` or `pushd` is. A glob word with a variable has each variable whose
    value the check knows resolved (`known_values`, `resolved`), but those of `names` and of
    `unknowable`, and, in a text that runs inside the command, those that the command assigns, and
    every one when a part of the command is opaque; a `$NAME` of the glob part that stands only
    inside single quotes is text (`literal_dollars`), and in a command that can set `HOME`
    (`home_set`), a leading `~` of a glob word is read as `$HOME` (`rehomed`). A word is loose
    after a part that can write or move the shell (`loosened`), and so is each piece of zsh's
    groups and each word of a text that runs inside a command with such a part before its last, and
    each word of the script of a `trap`, which runs later, when any part of the command can write;
    a quoted glob is loose too, unless it is a pattern that the check lists (`add_word`). Each
    pattern that a program of a part matches itself (`program_globs`) is added to `globs`. In a
    reading, an `--exclude=<pattern>` of a program that leaves out what it names (`excluded`) gives
    the word and its items, each also cut at its first `#`, not their parts. `reading` adds the
    words of TEXT_PATH, wide where the text names it after a `cd`, and of the parts that run `cd`
    (`cd_words`)."""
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
    literal_names = quoted_only(command)
    tainted = anywhere = hidden = False
    for seq in sequences:
        before = ""
        # FALLBACK has no parts, so its first word would be the program of the whole command.
        patterns = excluded(seq) if read is not None else set[int]()
        flags, wrote = loosened(seq) if read is not None else ([False] * len(seq), False)
        nothing: dict[str, str | None] = {}
        states, opaque_part = known_values(seq) if read is not None else ([nothing] * len(seq), False)
        hidden = hidden or opaque_part
        listed_globs = program_globs(seq, states, names) if read is not None else []
        if globs is not None:
            globs.extend(glob for glob, _index in listed_globs)
        lists = {index for _glob, index in listed_globs}
        # A part before the last one of the sequence can write: a piece of zsh's groups and a text
        # that runs inside the command, whose place in it the check does not keep, are loose.
        tainted = tainted or (bool(flags) and flags[-1])
        anywhere = anywhere or wrote
        for index, (is_word, text) in enumerate(seq):
            if is_word:
                add_word(
                    found,
                    glob_word(text, states[index], names, homes=homes, literal_names=literal_names),
                    wide=below or before in INTO,
                    excluding=index in patterns,
                    context=Context(caret, flags[index], index in lists),
                )
            before = text if is_word else ""
        if reading.cd_parts:
            found.update(dict.fromkeys((word, wide, False) for word, wide in cd_words(seq)))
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
            word.partition("=")[0].rstrip("+")
            for seq in sequences
            for is_word, word in seq
            if is_word and ASSIGN_APPEND.match(word)
        ) | (frozenset(os.environ) if hidden else frozenset[str]())
        for inner in inner_texts(command, read):
            for word, wide, loose in command_words(inner, reading, level + 1, globs, names | assigning):
                found[word, wide or below, loose or tainted or inner in later] = None
    if reading.text_paths:
        # A path is wide when the text after a `cd` starts with it. Each such text is itself a match
        # of TEXT_PATH, which runs to the end of the path, so a path is wide when one of those
        # matches starts with it: the first of them that sorts at or after it does then.
        found_paths = [(match.start(1), match.group(1)) for match in TEXT_PATH.finditer(command)]
        ends = {match.end() for match in CD_TARGET.finditer(command)}
        targets = sorted(raw for start, raw in found_paths if start in ends)
        for _start, raw in found_paths:
            at = bisect.bisect_left(targets, raw)
            found[raw, below or (at < len(targets) and targets[at].startswith(raw)), tainted] = None
    return found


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
    """(body, bash_matcher(body), needed(body)) of each Bash body of the list `key`, or the reason
    to refuse."""
    bodies = listed(location, key)
    if isinstance(bodies, str):
        return bodies
    return tuple((body, bash_matcher(body), needed(body)) for body in bodies)


def segment_words(segment: str, level: int = 0) -> list[list[str]]:
    """The word lists of `segment` that a Bash rule is matched on: the words of each reading, also
    of a reading with a script of `sh -c` or `eval` spliced in (`readings` with `nested`), and of
    the reading that takes no `#` as a comment; the text between blanks when no reading reads it;
    and those of each segment of the script of each `trap` (`trap_bodies`), to NESTING levels."""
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
    joined_lists = "\n".join(text for _words, text in split)
    starts: list[int] = []
    offset = 0
    for _words, text in split:
        starts.append(offset)
        offset += len(text) + 1
    return split, joined_lists, starts


def matched(rules: tuple[BashRule, ...], command: str) -> str | None:
    """The body of the first of `rules` that matches a word list of a segment of `command`
    (`word_lists`), or None; rule by rule, and word list by word list. A rule meets only the word
    lists that hold each of its needed texts: one search of the joined word lists for each distinct
    needed text finds the lists that hold it, by the offset of each hit, so a command of many
    segments costs each rule one matcher call per list that holds all its needed texts. A needed
    text holds no newline, the text between two joined lists."""
    split, joined_lists, starts = word_lists(command)
    holders: dict[str, frozenset[int]] = {}

    def holding(need: str) -> frozenset[int]:
        """The indices of the word lists that hold `need`, searched once per command."""
        if need not in holders:
            found: list[int] = []
            at = joined_lists.find(need)
            while at >= 0:
                found.append(bisect.bisect_right(starts, at) - 1)
                after = found[-1] + 1
                at = joined_lists.find(need, starts[after]) if after < len(starts) else -1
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
    of a command (`denied`)."""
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
    (`lettered_dots`): the file of `$BASH_ENV`, ZSHENV, `~/.zshenv` and `$ZDOTDIR/.zshenv`, and
    each file that a `source` or `.` of one of them names (SOURCE_LINE, `sourced`), to
    SOURCED_DEPTH files, each read once through `paths.startup_text`. A file that is there and
    cannot be read counts, and so does a `$BASH_ENV` or a `$ZDOTDIR` that the check cannot place: a
    relative one, or a `$BASH_ENV` with an expansion other than a leading `$HOME`; and a sourced
    file that it cannot place, or one deeper than SOURCED_DEPTH."""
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
    reaches with a pattern of its own (`program_refused`), or None. A glob of a word is expanded as
    the shell expands it (`Disk`); one of a path of the call is not. The textual test reads at most
    GLOB_TOTAL characters of glob parts in the call (`spent_on`)."""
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
        walked=WALKED,
        expand=expanded,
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
    """The path list at `location`, read once per process (`loaded`); None when there is no file
    there, or the reason that it cannot be used."""
    try:
        contents(location)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as error:
        return f"{type(error).__name__}: {error}"
    return loaded(location)


def local_rules(location: str) -> tuple[tuple[Rule, ...], tuple[Rule, ...] | None] | str:
    """The `deny` rules and the `allow` rules of an optional path list at `location`: none when
    there is no file there, and `allow` None when it holds no `allow`; the reason to refuse every
    call when the file cannot be used. An `allow` rule matches with case."""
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
    """The reason that a path of the call that ALLOW_PATH reads lies outside `allow`, or None: a
    path with a glob character is cut to its directory before it."""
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
    """Deny a call that reaches a path of `lists.deny` or one outside `lists.allow`, or a write to
    a path of `lists.edit`; ask for a write to a path of `lists.ask`."""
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
