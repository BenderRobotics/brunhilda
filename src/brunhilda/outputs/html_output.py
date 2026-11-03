from __future__ import annotations

from os import PathLike
from typing import Sequence

import colorama
from docutils.core import publish_parts

from ..constants import CSI
from .output import Output


class HtmlOutput(Output):
    """
    Base class for all HTML-based output generators.

    It provides utility methods for:
    - Loading and embedding HTML preambles.
    - Converting Python docstrings (RST) into HTML.
    - Formatting Python logging records with CSS classes.
    - Converting ANSI terminal color codes into HTML `<span>` elements with corresponding classes.
    """

    def __init__(self, preamble: Sequence[str | PathLike[str]] | PathLike[str] | str | None = None, path='output.html'):
        """
        :param preamble: path or multiple paths to file(s) to include as a preamble
        :param path: output path where to create the HTML output
        """
        self._include_preamble = ''
        self.path = path

        if preamble:
            preambles = [preamble] if isinstance(preamble, (str, PathLike)) else preamble

            for p in preambles:
                with open(p, encoding='utf-8') as f:
                    self._include_preamble += f.read()

    def _format_doc(self, description: str) -> str:
        """
        This method formats python docstring to HTML.

        :param description: python docstring of the method or class
        :return: HTML string representation
        """
        if not isinstance(description, str):
            return ''
        else:
            description = description.strip('\n')  # description without first and last new line
            lines = description.split('\n')
            indent = len(lines[0]) - len(lines[0].lstrip())  # number of spaces from the left
            lines = [line.rstrip() for line in lines]  # cut out trailing spaces
            lines = [
                line[min(indent, len(line) - len(line.lstrip())) :] for line in lines
            ]  # cut out leading whitespaces
            description = '\n'.join(lines)  # join to string again
            description = description.replace('–', '-')  # TODO - use &ndash to be correct
            description = description.replace(' *.', r' \*.')
            return publish_parts(description, writer_name='html')['html_body']  # convert from RST to HTML

    def _format_logging(self, text: str) -> str:
        """
        Wraps output of the python logging into HTML spans with the severity classes.

        :param text: python log string
        :return: HTML string
        """
        formatting = {
            'DEBUG': '<span class="log log--debug">',
            'INFO': '<span class="log log--info">',
            'WARNING': '<span class="log log--warning">',
            'ERROR': '<span class="log log--error">',
            'CRITICAL': '<span class="log log--critical">',
        }

        lines = text.split('\n')
        for i in range(len(lines)):
            for level, f in formatting.items():
                # Currently only by te occurrence of the keyword in the string, is there a better way?
                if level in lines[i]:
                    lines[i] = f'{f}{lines[i]}</span>'
        return '\n'.join(lines)

    def _format_terminal(self, text: str) -> str:
        """
        Converts colorama terminal output into HTML string with the classes.

        :param text: colorama terminal string
        :return: HTML string with classes
        """
        formatting = {
            colorama.Fore.BLACK: '<span class="fore fore--black">',
            colorama.Fore.RED: '<span class="fore fore--red">',
            colorama.Fore.GREEN: '<span class="fore fore--green">',
            colorama.Fore.YELLOW: '<span class="fore fore--yellow">',
            colorama.Fore.BLUE: '<span class="fore fore--blue">',
            colorama.Fore.MAGENTA: '<span class="fore fore--magenta">',
            colorama.Fore.CYAN: '<span class="fore fore--cyan">',
            colorama.Fore.WHITE: '<span class="fore fore--white">',
            colorama.Back.BLACK: '<span class="back back--black">',
            colorama.Back.RED: '<span class="back back--red">',
            colorama.Back.GREEN: '<span class="back back--green">',
            colorama.Back.YELLOW: '<span class="back back--yellow">',
            colorama.Back.BLUE: '<span class="back back--blue">',
            colorama.Back.MAGENTA: '<span class="back back--magenta">',
            colorama.Back.CYAN: '<span class="back back--cyan">',
            colorama.Back.WHITE: '<span class="back back--white">',
            colorama.Style.DIM: '<span class="style style--dim">',
            colorama.Style.BRIGHT: '<span class="style style--bright">',
            colorama.Style.NORMAL: '<span class="style style--normal">',
        }

        start = 0
        opened = []  # list of opened tags

        while start >= 0:
            pos = text.find(CSI, start)  # nex loc of the CSI
            end = text.find('m', pos) + 1  # CSI ends with 'm'
            esc = text[pos:end]  # whole escape sequence, e.g. '\033[30m' for BACK

            if esc in formatting:
                opened.append(formatting[esc])
                text = text.replace(esc, formatting[esc])
            elif esc in (colorama.Style.RESET_ALL, colorama.Fore.RESET, colorama.Back.RESET):
                n = len(opened)  # number of currently opened spans

                # check which spans will be reopened because they are not reset
                if esc == colorama.Style.RESET_ALL:
                    opened = []
                elif esc == colorama.Fore.RESET:
                    opened = [op for op in opened if 'fore' not in op]
                elif esc == colorama.Back.RESET:
                    opened = [op for op in opened if 'back' not in op]

                # close all open spans and reopen not reset spans
                text = text.replace(esc, ''.join(['</span>'] * n + opened))
            else:
                # remove unknown formating
                text = text.replace(esc, '')

            start = pos
        return text
