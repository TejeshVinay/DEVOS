"""Probe an operator-supplied local Linux worker image without making a model call."""
import re
import shutil
import subprocess
from uuid import uuid4


def docker(*args):
    result = subprocess.run(["docker", *args], capture_output=True, text=True, timeout=45)
    if result.returncode:
        raise ValueError(f"Docker {args[0]} failed: {result.stderr.strip()}")
    return result.stdout.strip()


def probe(image, binary_sha):
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", image) or not re.fullmatch(r"[a-f0-9]{64}", binary_sha):
        raise ValueError("Supply the local image ID and expected Linux executable SHA-256")
    if not shutil.which("docker"):
        raise ValueError("Docker CLI unavailable on this worker host")
    if docker("image", "inspect", "--format", "{{.Os}} {{.Id}}", image) != "linux " + image:
        raise ValueError("A preloaded Linux image matching the requested digest is required")
    if docker("image", "inspect", "--format", "{{len .Config.Volumes}}", image) != "0":
        raise ValueError("Probe image must have no declared writable volumes")
    name = "devos-probe-" + uuid4().hex
    try:
        docker("create", "--name", name, "--pull=never", "--network=none", "--read-only",
               "--cap-drop=ALL", "--security-opt=no-new-privileges", "--user=65534:65534",
               "--pids-limit=64", "--memory=512m", "--cpus=1", "--no-healthcheck",
               "--tmpfs", "/tmp:rw,nosuid,nodev,size=32m", "--env", "HOME=/tmp",
               "--entrypoint", "/bin/sh", image, "-c", "sleep 120")
        docker("start", name)
        actual = docker("exec", name, "sha256sum", "/usr/local/bin/opencode").split()
        if not actual or actual[0] != binary_sha:
            raise ValueError("Worker executable pin mismatch")
        version = docker("exec", name, "/usr/local/bin/opencode", "--version")
        if "2.1.4" not in version.split() and version != "v2.1.4":
            raise ValueError("Expected OpenCode 2.1.4 in the probe image")
        docker("exec", name, "/bin/sh", "-ec",
               'test "$(id -u)" = 65534 && test ! -S /var/run/docker.sock && test ! -w / && touch /tmp/probe')
    finally:
        # Resolve by the random name even if create timed out after reaching the daemon.
        if docker("ps", "-aq", "--filter", "name=^/" + name + "$"):
            docker("rm", "-f", name)
        if docker("ps", "-aq", "--filter", "name=^/" + name + "$"):
            raise ValueError("Probe container removal unconfirmed: " + name)
    return {"image": image, "version": version, "sha256": binary_sha, "removed": True,
            "probe": "offline worker metadata", "live_session": "UNKNOWN"}

