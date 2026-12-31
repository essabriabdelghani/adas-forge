"""Check deployment inputs without a Docker daemon, image downloads or environment dumps."""
import json
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def check_images():
    backend = ROOT / "backend"
    frontend = ROOT / "frontend"
    api = (backend / "Dockerfile").read_text(encoding="utf8")
    web = (frontend / "Dockerfile").read_text(encoding="utf8")
    assert "HEALTHCHECK " in api and "http://127.0.0.1:8000/api/ready" in api
    assert "HEALTHCHECK " in web and "http://127.0.0.1:8080/" in web
    assert "COPY package.json package-lock.json ./" in web
    assert "RUN npm ci " in web and "npm install" not in web and "||" not in web
    assert "--require-hashes -r requirements.lock" in api and "pip check" in api
    assert "\nUSER app\n" in api and "\nUSER nginx\n" in web
    registry = (backend / "app/vision/registry.py").read_text(encoding="utf8")
    model = re.search(r"--checksum=sha256:[0-9a-f]{64} \\\s+(\S+)", api).group(1)
    assert all(part in registry for part in model.rsplit("/", 1)), "The bundled model differs from the registry"
    requirements = (backend / "requirements.txt").read_text().splitlines()
    pins = (backend / "constraints-docker.txt").read_text().splitlines()
    direct = {re.match(r"[\w.-]+", line).group() for line in requirements if line and not line.startswith("#")}
    pinned = [line.split("==")[0] for line in pins if re.fullmatch(r"[\w.-]+==[\w.]+", line)]
    assert direct == set(pinned) and len(pinned) == len(direct), "Refresh the Docker constraints"
    for name in ("requirements.lock", "requirements-dev.lock"):
        lock = (backend / name).read_text(encoding="utf8")
        # Every entry starts in the first column: name, optional extras, exact version, then its hashes.
        entries = re.split(r"\n(?=\w)", lock.strip())
        assert all(re.match(r"[\w.-]+(\[[\w,-]+\])?==\S+ \\\n    --hash=sha256:", entry) for entry in entries), name
        locked = {re.sub(r"\[.*?\]", "", entry.split()[0]) for entry in entries}
        assert {line for line in pins if "==" in line} <= locked, f"Refresh {name}"

    package = json.loads((frontend / "package.json").read_bytes())
    locked = json.loads((frontend / "package-lock.json").read_bytes())["packages"][""]
    for key in ("dependencies", "devDependencies"):
        assert package[key] == locked[key], "Manifest and lockfile differ"
    for context, dockerfile in ((backend, api), (frontend, web)):
        rules = (context / ".dockerignore").read_text().splitlines()
        assert rules[0] == "**" and "**/.env*" in rules
        for line in dockerfile.splitlines():
            if line.startswith("COPY ") and not line.startswith("COPY --from="):
                for name in line.split()[1:-1]:
                    path = context / name
                    assert path.exists() and name != ".", path
                    assert "!" + name + ("/" if path.is_dir() else "") in rules, path
    print("Verified Dockerfile inputs, health probes, direct pins and npm lockfile")


def check_compose(overrides):
    env = {k: v for k, v in os.environ.items() if k not in
           ("ADAS_BACKEND_PORT", "ADAS_FRONTEND_PORT", "ADAS_STOP_GRACE_PERIOD")}
    if overrides:
        env.update(ADAS_BACKEND_PORT="18000", ADAS_FRONTEND_PORT="18081", ADAS_STOP_GRACE_PERIOD="90s")
    command = ["docker", "compose", "-f", "docker-compose.yml", "config", "--no-env-resolution", "--format", "json"]
    services = json.loads(subprocess.check_output(command, cwd=ROOT, env=env))["services"]
    api = services["backend"]
    assert api["init"] and api["environment"]["DATA_DIR"] == "/data"
    assert any(v["type"] == "volume" and v["source"] == "adasforge-data" and v["target"] == "/data"
               for v in api["volumes"])
    assert api["stop_grace_period"] in (("90s", "1m30s") if overrides else ("60s", "1m", "1m0s"))
    assert services["frontend"]["depends_on"]["backend"]["condition"] == "service_healthy"
    assert services["storage"]["user"] == "0" and services["storage"]["volumes"] == api["volumes"]
    assert api["depends_on"]["storage"]["condition"] == "service_completed_successfully"
    for name, target, default in (("backend", 8000, 8000), ("frontend", 8080, 8081)):
        service = services[name]
        assert Path(service["build"]["context"]).resolve() == (ROOT / name).resolve()
        port, = service["ports"]
        assert port["host_ip"] == "127.0.0.1" and int(port["target"]) == target
        assert int(port["published"]) == int(env.get(f"ADAS_{name.upper()}_PORT", default))
    print("Verified Compose", "overrides" if overrides else "defaults")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without Python optimization flags to enable assertions.")
    check_images()
    check_compose(False)
    check_compose(True)
