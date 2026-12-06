"""Minimal Docker driver used for VeriForge's *local container validation*.

This is not Harbor. It builds the task's own ``environment/Dockerfile`` and runs the
task's own verifier (``tests/test.sh`` -> ``grade.py``) against a given source tree, with
networking disabled and the source mounted read-only. Harbor's ``nop``/``oracle`` runs
are performed separately (see ``harbor_cli``) and are reported separately.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

DOCKER_CANDIDATES = (
    "/opt/homebrew/bin/docker",
    "/usr/local/bin/docker",
    "/usr/bin/docker",
    "/Applications/Docker.app/Contents/Resources/bin/docker",
)


class ContainerError(RuntimeError):
    pass


def docker_bin() -> str:
    """A docker client that actually exists (dangling symlinks are skipped)."""
    explicit = os.environ.get("VERIFORGE_DOCKER_BIN")
    candidates = [explicit] if explicit else []
    found = shutil.which("docker")
    if found:
        candidates.append(found)
    candidates.extend(DOCKER_CANDIDATES)
    for candidate in candidates:
        if candidate and os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return os.path.realpath(candidate)
    raise ContainerError("no working docker client found (set VERIFORGE_DOCKER_BIN)")


def tool_env() -> Dict[str, str]:
    """Environment for docker/harbor subprocesses: the working docker client first on PATH."""
    env = dict(os.environ)
    try:
        link_dir = None
        for candidate in ([os.environ.get("VERIFORGE_DOCKER_BIN")] + [shutil.which("docker")]
                          + list(DOCKER_CANDIDATES)):
            if candidate and os.path.isfile(candidate):
                link_dir = os.path.dirname(candidate)
                break
        if link_dir:
            env["PATH"] = link_dir + os.pathsep + env.get("PATH", "")
    except Exception:  # pragma: no cover - PATH stays as is
        pass
    return env


def docker(*args: str, timeout: int = 1800, check: bool = True,
           input_text: Optional[str] = None) -> subprocess.CompletedProcess:
    proc = subprocess.run([docker_bin(), *args], capture_output=True, text=True,
                          timeout=timeout, env=tool_env(), input=input_text)
    if check and proc.returncode != 0:
        raise ContainerError(f"docker {' '.join(args[:3])} ... failed ({proc.returncode}): "
                             f"{(proc.stderr or proc.stdout).strip()[-1500:]}")
    return proc


def docker_available() -> Tuple[bool, str]:
    try:
        proc = docker("version", "--format", "{{.Server.Version}}", timeout=60, check=False)
    except (ContainerError, OSError, subprocess.SubprocessError) as exc:
        return False, str(exc)
    if proc.returncode != 0:
        return False, (proc.stderr or proc.stdout).strip()[-300:]
    return True, proc.stdout.strip()


def image_tag_for(dockerfile_text: str) -> str:
    return "veriforge-env:" + hashlib.sha256(dockerfile_text.encode()).hexdigest()[:16]


def build_image(context_dir: Path, tag: str, log_path: Optional[Path] = None) -> Dict:
    proc = docker("build", "--progress", "plain", "-t", tag, str(context_dir), timeout=3600,
                  check=False)
    if log_path:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(proc.stdout + proc.stderr)
    if proc.returncode != 0:
        raise ContainerError(f"image build failed: {(proc.stderr or proc.stdout)[-1500:]}")
    inspect = docker("image", "inspect", tag, "--format", "{{.Id}} {{.Size}}", timeout=120)
    image_id, size = inspect.stdout.strip().split()
    return {"tag": tag, "image_id": image_id, "size_bytes": int(size)}


def run(image: str, command: Sequence[str], *, mounts: Sequence[Tuple[str, str, str]] = (),
        user: Optional[str] = None, workdir: Optional[str] = None, timeout: int = 1800,
        env: Optional[Dict[str, str]] = None) -> subprocess.CompletedProcess:
    """Run ``command`` in a throwaway container with networking disabled."""
    args: List[str] = ["run", "--rm", "--network", "none", "--pids-limit", "512"]
    for host, target, mode in mounts:
        args += ["-v", f"{os.path.abspath(host)}:{target}:{mode}"]
    if user:
        args += ["--user", user]
    if workdir:
        args += ["--workdir", workdir]
    for key, value in (env or {}).items():
        args += ["-e", f"{key}={value}"]
    args.append(image)
    args.extend(command)
    return docker(*args, timeout=timeout, check=False)
