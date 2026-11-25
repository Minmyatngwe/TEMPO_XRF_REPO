"""Detached GPU worker records the actual training process exit status."""
import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import subprocess
import sys

from .data import write_json


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--status', required=True)
    parser.add_argument('arguments', nargs=argparse.REMAINDER)
    a = parser.parse_args()
    arguments = a.arguments[1:] if a.arguments[:1] == ['--'] else a.arguments
    status = {'status': 'running', 'pid': os.getpid(), 'arguments': arguments,
              'started_utc': datetime.now(timezone.utc).isoformat()}
    write_json(a.status, status)
    try:
        result = subprocess.run([sys.executable, '-m', 'xrf_ai', *arguments],
                                cwd=os.environ['XRF_WORKDIR'], check=False)
        status.update(status='complete' if result.returncode == 0 else 'failed',
                      returncode=result.returncode)
    except BaseException as error:
        status.update(status='failed', error=str(error), returncode=1)
    status['finished_utc'] = datetime.now(timezone.utc).isoformat()
    write_json(a.status, status)
    sys.exit(status['returncode'])


if __name__ == '__main__':
    main()
