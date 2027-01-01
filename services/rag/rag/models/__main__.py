"""Start the model server on the compute machine and keep a tunnel to it open (``make models``).

An *SSH tunnel* makes a port of this machine lead to one over there, through the encrypted SSH
connection. So the service talks to ``127.0.0.1``, nothing is opened to the network, and the
connection is made once: opening one takes seconds, a question over an open one does not.

It carries two ports: the model server, and Ollama for the language model that will answer. Ollama
runs over there by itself; this does not start or stop it.

Usage:
    TAXHUB_COMPUTE_HOST=<ssh name, or local> python -m rag.models
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from rag.compute import HOST_VARIABLE, LOCAL, SSH_OPTIONS, ComputeError, run_step
from rag.models.server import PORT

SERVER = Path(__file__).with_name("server.py")
FOLDER = "taxhub-models"
"""Created in the home directory over there."""
OLLAMA_PORT = 11434
OLLAMA_HERE = 8078
"""Another number on this side, which may run its own Ollama."""
SECONDS_TO_STOP = 20


def command(host: str) -> list[str]:
    script = ["uv", "run", "--script"]
    if host == LOCAL:
        return [*script, str(SERVER)]
    forwards = [(PORT, PORT), (OLLAMA_HERE, OLLAMA_PORT)]
    tunnel = [
        word for here, there in forwards for word in ("-L", f"127.0.0.1:{here}:127.0.0.1:{there}")
    ]
    # Without this option a port that is taken here would only be a warning.
    options = [*SSH_OPTIONS, "-o", "ExitOnForwardFailure=yes"]
    return ["ssh", *options, *tunnel, host, *script, f"{FOLDER}/{SERVER.name}"]


def ollama_alone(host: str) -> list[str]:
    """A tunnel to Ollama without the model server, so that the language model has the card for
    itself."""
    options = [*SSH_OPTIONS, "-o", "ExitOnForwardFailure=yes"]
    return ["ssh", *options, "-N", "-L", f"127.0.0.1:{OLLAMA_HERE}:127.0.0.1:{OLLAMA_PORT}", host]


def copy_to(host: str) -> None:
    with tempfile.TemporaryDirectory() as temporary:
        package = Path(temporary) / FOLDER
        package.mkdir()
        shutil.copy(SERVER, package)
        copy = ["scp", *SSH_OPTIONS, "-q", "-r", str(package), f"{host}:."]
        run_step(f"copy the server to {host}", copy)


def main() -> None:
    host = os.environ.get(HOST_VARIABLE)
    if not host:
        raise SystemExit(f"set {HOST_VARIABLE} to the ssh name of the compute machine, or to local")
    try:
        if host != LOCAL:
            copy_to(host)
    except ComputeError as error:
        raise SystemExit(str(error)) from None
    # The server stops when its input closes. This process holds the other end and never writes, so
    # the server ends with it, however it ends.
    with subprocess.Popen(command(host), stdin=subprocess.PIPE) as running:
        try:
            code = running.wait()
        except KeyboardInterrupt:
            assert running.stdin is not None
            running.stdin.close()
            try:
                code = running.wait(SECONDS_TO_STOP)
            except subprocess.TimeoutExpired:
                running.terminate()
                code = running.wait()
    if code:
        raise SystemExit(f"the model server ended with code {code}")


if __name__ == "__main__":
    main()
