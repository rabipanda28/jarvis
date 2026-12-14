"""python -m jarvis [bot | run <job> | pending | approve <id> | reject <id>]"""
import asyncio
import sys

from . import agent, policy, store
from .google_api import Google
from .jobs import JOBS


def main(argv):
    cmd = argv[0] if argv else "bot"
    if cmd == "bot":
        from .bot import main as bot
        bot()
    elif cmd == "run" and len(argv) == 2 and argv[1] in JOBS:
        print(asyncio.run(agent.run(Google(), JOBS[argv[1]]["prompt"])))
    elif cmd == "pending":
        print("\n\n".join(map(policy.describe, store.pending())) or "Nothing pending.")
    elif cmd in ("approve", "reject") and len(argv) == 2:
        print(policy.decide(Google(), int(argv[1]), cmd == "approve"))
    else:
        print(__doc__)


main(sys.argv[1:])
