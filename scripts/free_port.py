"""Print the first port at or after the one asked for that nothing is serving.

`make start` needs two ports and 8000 and 3000 are the most contended numbers on a
developer's machine. Shifting up beats failing, as long as the target prints the
port it actually chose - which it does, and passes to the web app as LPS_API_URL so
the two halves cannot end up pointed at different ones.

Usage: free_port.py <port> [span]
"""

from __future__ import annotations

import socket
import sys

SPAN = 40
TIMEOUT = 0.15

# Asking "can I bind this?" is the wrong question. BSD lets SO_REUSEADDR bind
# 0.0.0.0 next to another process's 127.0.0.1, so a port Docker is already serving
# reads as free. Asking "is anyone answering?" is the question we mean, and it also
# ignores a socket left in TIME_WAIT by the previous run.
LOOPBACKS = ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1"))


def is_free(port: int) -> bool:
    for family, address in LOOPBACKS:
        try:
            with socket.socket(family, socket.SOCK_STREAM) as probe:
                probe.settimeout(TIMEOUT)
                if probe.connect_ex((address, port)) == 0:
                    return False
        except OSError:
            # No IPv6 on this host, or the address is unreachable. Not a listener.
            continue
    return True


def main() -> int:
    first = int(sys.argv[1])
    span = int(sys.argv[2]) if len(sys.argv) > 2 else SPAN

    for port in range(first, first + span):
        if is_free(port):
            print(port)
            return 0

    print(f"nothing free between {first} and {first + span - 1}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
