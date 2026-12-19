# Copyright 2016 Andy Chu. All rights reserved.
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#   http://www.apache.org/licenses/LICENSE-2.0
"""
reader.py - Read lines of input.
"""
from __future__ import print_function

from _devbuild.gen.id_kind_asdl import Id
from core.error import p_die
from mycpp import iolib
from mycpp import mylib
from mycpp.mylib import log

from typing import Optional, Tuple, List, TYPE_CHECKING
if TYPE_CHECKING:
    from _devbuild.gen.syntax_asdl import Token, SourceLine
    from core.alloc import Arena
    from core.comp_ui import PromptState
    from osh import history
    from osh import prompt
    from frontend.py_readline import Readline

_ = log

_PS2 = '> '


class _Reader(object):

    def __init__(self, arena):
        # type: (Arena) -> None
        self.arena = arena
        self.line_num = 1  # physical line numbers start from 1

    def SetLineOffset(self, n):
        # type: (int) -> None
        """For --location-line-offset."""
        self.line_num = n

    def _GetLine(self):
        # type: () -> Optional[str]
        raise NotImplementedError()

    def GetLine(self):
        # type: () -> Tuple[SourceLine, int]
        line_str = self._GetLine()
        if line_str is None:
            eof_line = None  # type: Optional[SourceLine]
            return eof_line, 0

        src_line = self.arena.AddLine(line_str, self.line_num)
        self.line_num += 1
        return src_line, 0

    def Reset(self):
        # type: () -> None
        """Called after command execution in main_loop.py."""
        pass

    def DiscardPendingInput(self):
        # type: () -> None
        """Called by main_loop.py when a command is interrupted or fails to
        parse."""
        pass

    def LastLineHint(self):
        # type: () -> bool
        """A hint if we're on the last line, for optimization.

        This is only for performance, not correctness.
        """
        return False


class DisallowedLineReader(_Reader):
    """For CommandParser in YSH expressions."""

    def __init__(self, arena, blame_token):
        # type: (Arena, Token) -> None
        _Reader.__init__(self, arena)  # TODO: This arena is useless
        self.blame_token = blame_token

    def _GetLine(self):
        # type: () -> Optional[str]
        p_die("Here docs aren't allowed in expressions", self.blame_token)


class FileLineReader(_Reader):
    """For -c and stdin?"""

    def __init__(self, f, arena):
        # type: (mylib.LineReader, Arena) -> None
        """
        Args:
          lines: List of (line_id, line) pairs
        """
        _Reader.__init__(self, arena)
        self.f = f
        self.last_line_hint = False

    def _GetLine(self):
        # type: () -> Optional[str]
        line = self.f.readline()
        if len(line) == 0:
            return None

        if not line.endswith('\n'):
            self.last_line_hint = True

        return line

    def LastLineHint(self):
        # type: () -> bool
        return self.last_line_hint


def StringLineReader(s, arena):
    # type: (str, Arena) -> FileLineReader
    return FileLineReader(mylib.BufLineReader(s), arena)


# TODO: Should be BufLineReader(Str)?
# This doesn't have to copy.  It just has a pointer.


class VirtualLineReader(_Reader):
    """Allows re-reading from lines we already read from the OS.

    Used by here docs.
    """

    def __init__(self, arena, lines, do_lossless):
        # type: (Arena, List[Tuple[SourceLine, int]], bool) -> None
        _Reader.__init__(self, arena)
        self.lines = lines
        self.do_lossless = do_lossless

        self.num_lines = len(lines)
        self.pos = 0

    def GetLine(self):
        # type: () -> Tuple[SourceLine, int]
        if self.pos == self.num_lines:
            eof_line = None  # type: Optional[SourceLine]
            return eof_line, 0

        src_line, start_offset = self.lines[self.pos]

        self.pos += 1

        # Maintain lossless invariant for STRIPPED tabs: add a Token to the
        # arena invariant, but don't refer to it.
        if self.do_lossless:  # avoid garbage, doesn't affect correctness
            if start_offset != 0:
                self.arena.NewToken(Id.Lit_CharsWithoutPrefix, start_offset, 0,
                                    src_line)

        # NOTE: we return a partial line, but we also want the lexer to create
        # tokens with the correct line_spans.  So we have to tell it 'start_offset'
        # as well.
        return src_line, start_offset


def _PlainPromptInput(prompt):
    # type: (str) -> str
    """
    Returns line WITH trailing newline, like Python's f.readline(), and unlike
    raw_input() / GNU readline

    Same interface as readline.prompt_input():

    Raises
      EOFError: on Ctrl-D
      KeyboardInterrupt: on Ctrl-C
    """
    w = mylib.Stderr()
    w.write(prompt)
    w.flush()

    line = mylib.Stdin().readline()
    assert line is not None
    if len(line) == 0:
        # empty string == EOF
        raise EOFError()

    return line


class InteractiveLineReader(_Reader):

    def __init__(
            self,
            arena,  # type: Arena
            prompt_ev,  # type: prompt.Evaluator
            hist_ev,  # type: history.Evaluator
            line_input,  # type: Optional[Readline]
            prompt_state,  # type:PromptState
    ):
        # type: (...) -> None
        """
        Args:
          prompt_state: Current prompt is PUBLISHED here.
        """
        _Reader.__init__(self, arena)
        self.prompt_ev = prompt_ev
        self.hist_ev = hist_ev
        self.line_input = line_input
        self.prompt_state = prompt_state

        self.prev_line = None  # type: Optional[str]
        self.prompt_str = ''
        self.pending_input = ''

        self.Reset()

    def Reset(self):
        # type: () -> None
        """Called after command execution."""
        self.render_ps1 = True

    def DiscardPendingInput(self):
        # type: () -> None
        self.pending_input = ''

    def _SplitFirstLine(self, s):
        # type: (str) -> str
        """Return the first line of s, and save the rest for later calls.

        GNU readline returns a multi-line paste as one string when bracketed
        paste is enabled.
        """
        i = s.find('\n')
        if i == -1 or i == len(s) - 1:
            self.pending_input = ''
            return s
        self.pending_input = s[i + 1:]
        return s[:i + 1]

    def _ReadlinePromptInput(self):
        # type: () -> str
        if mylib.CPP:
            line = self.line_input.prompt_input(self.prompt_str)
        else:
            # Hack to restore CPython's signal handling behavior while
            # raw_input() is called.
            #
            # A cleaner way to do this would be to fork CPython's raw_input()
            # so it handles EINTR.  It's called in frontend/pyreadline.py
            import signal

            tmp = signal.signal(signal.SIGINT, iolib.gOrigSigIntHandler)
            try:
                line = self.line_input.prompt_input(self.prompt_str)
            finally:
                signal.signal(signal.SIGINT, tmp)
        return line

    def _GetLine(self):
        # type: () -> Optional[str]

        line = None  # type: Optional[str]
        if len(self.pending_input):
            line = self.pending_input
        else:
            # NOTE: In bash, the prompt goes to stderr, but this seems to cause
            # drawing problems with readline?  It needs to know about the
            # prompt.
            #sys.stderr.write(self.prompt_str)

            if self.render_ps1:
                self.prompt_str = self.prompt_ev.EvalFirstPrompt()
                self.prompt_state.SetLastPrompt(self.prompt_str)

            try:
                # Note: Python/bltinmodule.c builtin_raw_input() has the
                # isatty() logic, but doing it in Python reduces our C++ code
                if (not self.line_input or not mylib.Stdout().isatty() or
                        not mylib.Stdin().isatty()):
                    line = _PlainPromptInput(self.prompt_str)
                else:
                    line = self._ReadlinePromptInput()
            except EOFError:
                print('^D')  # bash prints 'exit'; mksh prints ^D.

        if line is not None:
            line = self._SplitFirstLine(line)
            # NOTE: Like bash, OSH does this on EVERY line in a multi-line command,
            # which is confusing.

            # Also, in bash this is affected by HISTCONTROL=erasedups.  But I
            # realized I don't like that behavior because it changes the numbers!  I
            # can't just remember a number -- I have to type 'hi' again.
            line = self.hist_ev.Eval(line)

            # Add the line if it's not EOL, not whitespace-only, not the same as the
            # previous line, and we have line_input.
            if (len(line.strip()) and line != self.prev_line and
                    self.line_input is not None):
                # no trailing newlines
                self.line_input.add_history(line.rstrip())
                self.prev_line = line

        self.prompt_str = _PS2  # TODO: Do we need $PS2?  Would be easy.
        self.prompt_state.SetLastPrompt(self.prompt_str)
        self.render_ps1 = False
        return line
