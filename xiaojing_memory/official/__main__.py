"""Evaluator launcher; original runners and scoring stay upstream."""
import sys


def main():
    if len(sys.argv)<2 or sys.argv[1] not in ('main','natural'):
        raise SystemExit('usage: python -m xiaojing_memory.official {main|natural} <ordinary bench22 arguments>')
    kind=sys.argv.pop(1)
    from .bridge import register,label_main_ingest
    register()
    if kind=='main':
        from bench22 import runner as command
        label_main_ingest(command)
    else:
        from bench22 import natural as command
    command.main()

if __name__=='__main__':main()
