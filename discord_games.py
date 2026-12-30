"""Entry point; start.bat runs this file and stop.bat looks for it by name."""
import sys

from badge.app import main

if __name__ == '__main__':
    sys.exit(main())
