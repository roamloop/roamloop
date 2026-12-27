"""Rebuild a fixed macOS study environment or check it against the study records."""
import argparse
import concurrent.futures
import csv
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent
RECORDS = STUDY / "records"
VOCAB_URL = "https://openaipublic.blob.core.windows.net/encodings/o200k_base.tiktoken"
VOCAB = hashlib.sha1(VOCAB_URL.encode()).hexdigest()  # tiktoken cache filename only
VOCAB_SHA = "446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def clean_env(home):
    node = shutil.which("node")
    require(node, "Node is required.")
    return dict(PATH=f"{Path(node).parent}:/usr/bin:/bin", HOME=str(home), TMPDIR=str(home),
                LANG="en_US.UTF-8", TZ="UTC", CI="1", XDG_CACHE_HOME=str(home),
                XDG_CONFIG_HOME=str(home), PIP_CONFIG_FILE=os.devnull,
                PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD="1", DO_NOT_TRACK="1")


def fetch(path, url, sha, offline):
    require(not path.is_symlink(), "Cache symlink refused.")
    if path.exists():
        require(path.is_file() and digest(path) == sha, f"Bad cached hash for {path.name}")
        return
    require(not offline, f"Missing cached file {path.name}")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(url, timeout=90) as response:
        require(response.url == url, "Unexpected download URL.")
        data = response.read(32 * 1024 * 1024 + 1)
    require(hashlib.sha256(data).hexdigest() == sha, f"Download mismatch for {path.name}")
    with path.open("xb") as stream:
        stream.write(data)


def install_python(root, target, rows, wheels, scratch, env):
    # No pip, setuptools or other ambient packages in the runtime. A clean host
    # pip installs only the pre-hashed wheels, with no index or source builds.
    py = [sys.executable, "-I", "-B"]
    subprocess.run([*py, "-m", "venv", "--without-pip", target], check=True,
                   cwd=scratch, env=env)
    req = scratch / "requirements.txt"
    req.write_text("".join("{name}=={version} --hash=sha256:{sha256}\n".format(**r)
                           for r in rows), encoding="ascii")
    report = scratch / "report.json"
    subprocess.run([*py, "-m", "pip", "--isolated", "--python", target / "bin/python",
                    "install", "--no-index", "--disable-pip-version-check", "--no-cache-dir",
                    "--no-compile", "--only-binary=:all:", "--require-hashes", "--quiet",
                    "--find-links", wheels, "--report", report, "-r", req],
                   check=True, cwd=scratch, env=env)
    installed = {}
    for item in json.loads(report.read_bytes())["install"]:
        meta = item["metadata"]
        name = re.sub("[-_.]+", "-", meta["name"]).lower()
        installed[name] = (meta["version"], item["download_info"]["archive_info"]["hashes"]["sha256"])
    require(installed == {r["name"]: (r["version"], r["sha256"]) for r in rows},
            "Python installation differs from wheel lock.")
    if target == root / "py":
        # probe.py needs only name and version. Drop local URLs and package metadata.
        info = [{"metadata": {"name": k, "version": v}} for k, (v, _) in sorted(installed.items())]
        (root / "pydir").mkdir()
        (root / "pydir/install.json").write_text(json.dumps({"install": info}))
    print(f"{target.name} verified {len(rows)} wheels", flush=True)


def install_npm(root, cache, scratch, env, offline):
    folder = root / "npm"
    folder.mkdir()
    for name in ("package.json", "package-lock.json"):
        shutil.copyfile(HERE / name, folder / name)
    tree = json.loads((folder / "package-lock.json").read_bytes())["packages"]
    require(len(tree) == 236 and "" in tree, "Incomplete npm lock.")
    for path, entry in tree.items():
        if path:
            require(re.fullmatch(r"https://registry\.npmjs\.org/[\w@/.-]+\.tgz", entry["resolved"])
                    and re.fullmatch(r"sha512-[A-Za-z0-9+/]{86}==", entry["integrity"]),
                    "Unexpected npm lock entry.")
    subprocess.run([shutil.which("npm"), "ci", "--ignore-scripts", "--no-audit", "--no-fund",
                    "--no-update-notifier", "--registry=https://registry.npmjs.org/",
                    f"--userconfig={scratch / 'npmrc'}", f"--globalconfig={scratch / 'globalrc'}",
                    f"--cache={cache / 'npm'}", "--offline" if offline else "--prefer-offline"],
                   cwd=folder, check=True, env=env)
    for path, entry in tree.items():
        package = json.loads((folder / path / "package.json").read_bytes())
        name = path.rsplit("node_modules/", 1)[-1] if path else entry["name"]
        require(package["name"] == name and package["version"] == entry["version"],
                f"Unexpected npm package in {path}")
    print(f"npm verified {len(tree)-1} package entries", flush=True)


def build(args):
    root, cache = args.root.resolve(), args.cache.resolve()
    require(shutil.which("npm"), "npm is required.")
    require(not root.is_relative_to(cache) and not cache.is_relative_to(root),
            "Use separate environment and package cache directories.")
    require(not root.exists(), "Provide a new environment directory.")
    wheels = cache / "wheels"
    wheels.mkdir(parents=True, exist_ok=True)
    (cache / "enc").mkdir(exist_ok=True)
    with (HERE / "wheels.tsv").open(encoding="ascii") as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
    base = [r for r in rows if r["group"] in ("base", "both")]
    code = [r for r in rows if r["group"] in ("code", "both")]
    require((len(rows), len(base), len(code)) == (94, 59, 64), "Incomplete wheel lock.")
    jobs = [(cache / "enc" / VOCAB, VOCAB_URL, VOCAB_SHA, args.offline)]
    for row in rows if args.with_code else base:
        url = row["url"]
        require(re.fullmatch(r"https://files\.pythonhosted\.org/packages/[a-f0-9/]+/[\w.+-]+\.whl", url),
                "Unexpected wheel URL.")
        jobs.append((wheels / url.split("/")[-1], url, row["sha256"], args.offline))
    with concurrent.futures.ThreadPoolExecutor(5) as pool:
        list(pool.map(lambda job: fetch(*job), jobs))
    root.mkdir(parents=True)
    (root / "enc").mkdir()
    shutil.copyfile(cache / "enc" / VOCAB, root / "enc" / VOCAB)
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        scratch = Path(tmp)
        env = clean_env(scratch)
        install_npm(root, cache, scratch, env, args.offline)
        install_python(root, root / "py", base, wheels, scratch, env)
        if args.with_code:
            install_python(root, root / "pycode/fm", code, wheels, scratch, env)


def verify_sources(capture):
    expected = json.loads((RECORDS / "sources.json").read_bytes())
    require(len(expected) == 12 and len({r["key"] for r in expected}) == 12,
            "Expected twelve source keys.")
    files = {r["key"] + suffix for r in expected for suffix in (".json", ".meta.json")}
    paths = list(capture.iterdir())
    require({f.name for f in paths} == files and all(not f.is_symlink() and f.is_file() for f in paths),
            "Capture file set differs.")
    reports = []
    names = []
    for item in expected:
        key = item["key"]
        meta = json.loads((capture / (key + ".meta.json")).read_bytes())
        data = capture / (key + ".json")
        require(meta == item and data.stat().st_size == item["bytes"]
                and digest(data) == item["sha256"], f"Capture or metadata differs for {key}")
        tools = json.loads(data.read_bytes())["tools"]
        require(len(tools) == item["count"], f"Tool count differs for {key}")
        names.extend(tool["name"] for tool in tools)
        reports.append(meta)
    require(len(names) == len(set(names)) == 205, "Expected 205 distinct tools.")
    print("Matched all 12 sources and 205 declarations", flush=True)
    return (json.dumps(reports, indent=2) + "\n").encode()


def check(args):
    sys.path.insert(0, str(STUDY))
    from probe import sandbox
    root, output = args.root.resolve(strict=True), args.output.resolve()
    require(not output.is_relative_to(root), "Keep outputs outside the environment.")
    require(digest(root / "enc" / VOCAB) == VOCAB_SHA, "Incorrect tokenizer cache.")
    for name in ("package.json", "package-lock.json"):
        require(digest(root / "npm" / name) == digest(HERE / name), "Unexpected npm manifest.")
    output.mkdir(parents=True)
    capture = output / "capture"
    with tempfile.TemporaryDirectory(dir=output) as tmp:
        scratch = Path(tmp)
        env = clean_env(scratch)
        # The stdlib-only probe applies its own per-service sandbox. Avoid nested profiles.
        subprocess.run([sys.executable, "-I", "-B", "-S", STUDY / "probe.py", root, capture],
                       check=True, env=env, cwd=scratch, timeout=300)
        result = scratch / "records"
        result.mkdir()
        (result / "sources.json").write_bytes(verify_sources(capture))
        # Analysis has read-only access to the study, bridge and verified capture.
        profile = sandbox(root, scratch)
        for path in (STUDY, STUDY.parents[1] / "bridge", capture):
            profile[-1] += "\n(allow file-read* (subpath " + json.dumps(str(path), ensure_ascii=False) + "))"

        def run(*command, data=b""):
            return subprocess.check_output([*profile, *command], input=data,
                                           cwd=scratch, env=env, timeout=150)

        py = [root / "py/bin/python", "-I", "-B"]
        run(*py, STUDY / "measure.py", "--capture", capture, "--encoding-cache", root / "enc",
            "--output", result)
        contract = run(*py, STUDY / "diff_contract.py", "--capture", capture)
        (result / "contract.json").write_bytes(contract)
        files = ("sources.json", "overview.json", "tools.tsv", "changes.tsv", "routing.json", "contract.json")
        for name in files:
            require(digest(result / name) == digest(RECORDS / name), f"Replay differs for {name}")
        if (root / "pycode").exists():
            views = json.loads(run("node", STUDY / "tables.cjs", "views", capture))
            items = json.dumps({"items": views["full"]}).encode() + b"\n"
            info = json.loads(run(root / "pycode/fm/bin/python", "-I", "-B", STUDY / "code_layer.py",
                                  data=items))
            require(info["runtime"] == {"fastmcp": "4.2.11", "fastmcp-slim": "4.2.11",
                                        "pydantic-monty": "1.7.0"}, "Unexpected CodeMode runtime.")
            print("Listed CodeMode search and execute using local recording stubs")
        (output / "records").mkdir()
        for name in files:
            shutil.copyfile(result / name, output / "records" / name)
        print("All six record files matched byte for byte")


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    setup = actions.add_parser("build", help="prepare local packages and tokenizer")
    setup.add_argument("root", type=Path)
    setup.add_argument("--cache", type=Path, required=True)
    setup.add_argument("--with-code", action="store_true", help="add the isolated CodeMode runtime")
    setup.add_argument("--offline", action="store_true", help="require a populated cache")
    replay = actions.add_parser("check", help="list tools and compare local study artifacts")
    replay.add_argument("root", type=Path)
    replay.add_argument("output", type=Path)
    args = parser.parse_args()
    require(sys.platform == "darwin" and platform.machine() == "arm64"
            and platform.python_implementation() == "CPython" and sys.version_info[:2] == (3, 11)
            and Path("/usr/bin/sandbox-exec").is_file(),
            "Use macOS arm64, CPython 3.11 and sandbox-exec.")
    if args.action == "build":
        build(args)
    else:
        check(args)


if __name__ == "__main__":
    main()
