#!/usr/bin/env python3
"""Compile and render AGSL shaders with the real RuntimeShader compiler on a device.

Sends each shader over adb to the debug build of the sample app, which compiles it, draws it
offscreen on the GPU, and returns either the compiler error or a PNG. Uses only the Python
standard library plus adb.

Exit codes: 0 compiled and rendered, 1 the shader failed, 2 the setup failed.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agsl_check import iter_shader_paths, parse_uniforms, strip_comments  # noqa: E402

PACKAGE = "dev.alparslan.composeagsl"
RECEIVER = f"{PACKAGE}/.ShaderRunReceiver"
# FLAG_RECEIVER_FOREGROUND | FLAG_INCLUDE_STOPPED_PACKAGES
BROADCAST_FLAGS = "0x10000020"
MAX_REQUEST = 100_000
SIZE_NAMES = {"resolution", "iResolution", "size"}
TIME_NAMES = {"time", "iTime"}
COLOR_DEFAULTS = ["#FFF3A397", "#FFF8EE94", "#FF7FDBDA"]
COMPONENTS = re.compile(r"^(?P<base>float|half|vec|int|ivec)(?P<count>[234])?$")
MATRIX = re.compile(r"^(?:mat|float|half)(?P<n>[234])(?:x(?P<m>[234]))?$")
SKIA_ERROR = re.compile(r"^error:\s*(?P<line>\d+):\s*(?P<message>.*)$")


class SetupError(Exception):
    """The device, adb, or arguments are not usable."""


class ShaderError(Exception):
    """The request cannot match this shader."""


def find_adb() -> str:
    candidates = [os.environ.get("ADB"), shutil.which("adb")]
    for root in (os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT"), "~/Library/Android/sdk", "~/Android/Sdk"):
        if root:
            candidates.append(str(Path(root).expanduser() / "platform-tools" / "adb"))
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    raise SetupError("adb not found. Install Android platform-tools or set ANDROID_HOME.")


class Device:
    def __init__(self, adb: str, serial: str | None) -> None:
        self.command = [adb]
        self.command += ["-s", self.pick(serial)]
        installed = self.run("shell", "pm", "path", PACKAGE).stdout
        if b"package:" not in installed:
            raise SetupError(
                "The shader runner is not installed. From the compose-agsl-skills repository run: "
                "./gradlew :sample:installDebug"
            )

    def pick(self, serial: str | None) -> str:
        lines = self.run("devices").stdout.decode().splitlines()[1:]
        online = [line.split()[0] for line in lines if line.split()[1:2] == ["device"]]
        if serial:
            if serial not in online:
                raise SetupError(f"Device {serial} is not online.")
            return serial
        if not online:
            raise SetupError("No device or emulator is online.")
        if len(online) > 1:
            raise SetupError("Several devices are online, pass --device: " + ", ".join(online))
        return online[0]

    def run(self, *args: str) -> subprocess.CompletedProcess[bytes]:
        try:
            return subprocess.run([*self.command, *args], capture_output=True, check=False, timeout=60)
        except subprocess.TimeoutExpired as error:
            raise SetupError("adb did not answer within 60 seconds.") from error

    def send(self, request: dict[str, object]) -> dict[str, object]:
        encoded = base64.b64encode(json.dumps(request).encode()).decode()
        if len(encoded) > MAX_REQUEST:
            raise SetupError("The shader is too large to send over adb.")
        result = self.run(
            "shell", "am", "broadcast", "-f", BROADCAST_FLAGS, "-n", RECEIVER, "--es", "request", encoded
        )
        output = (result.stdout + result.stderr).decode(errors="replace")
        match = re.search(r'data="([A-Za-z0-9+/=]+)"', output)
        if match is None:
            raise SetupError(
                "The runner did not answer. Reinstall the debug build with ./gradlew :sample:installDebug.\n"
                + output.strip()
            )
        return json.loads(base64.b64decode(match.group(1)))

    def pull(self, remote: str) -> bytes:
        result = self.run("exec-out", "run-as", PACKAGE, "cat", remote)
        if not result.stdout.startswith(b"\x89PNG"):
            raise SetupError("Could not read the rendered frame: " + result.stdout.decode(errors="replace")[:200])
        return result.stdout


def parse_assignments(items: list[str], flag: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for item in items:
        name, separator, value = item.partition("=")
        if not separator or not name or not value:
            raise SetupError(f"{flag} expects name=value, got '{item}'.")
        values[name] = value
    return values


def component_count(uniform_type: str) -> tuple[str, int]:
    match = COMPONENTS.match(uniform_type)
    if match:
        kind = "int" if match.group("base") in {"int", "ivec"} else "float"
        return kind, int(match.group("count") or 1)
    match = MATRIX.match(uniform_type)
    if match:
        return "float", int(match.group("n")) * int(match.group("m") or match.group("n"))
    return "unknown", 0


def build_request(
    source: str,
    width: int,
    height: int,
    times: list[float],
    numbers: dict[str, str],
    colors: dict[str, str],
) -> tuple[dict[str, object], list[str]]:
    """Return the device request and the names of uniforms left at their default."""
    uniforms: list[dict[str, object]] = []
    defaults: list[str] = []
    time_uniform = ""
    declared = parse_uniforms(strip_comments(source))
    # Setting an undeclared uniform can abort the whole Android process, so stop here instead.
    unknown = sorted((set(numbers) | set(colors)) - {name for _, name, _, _ in declared})
    if unknown:
        raise ShaderError("no such uniform: " + ", ".join(unknown))

    palette = 0
    for uniform_type, name, layout_color, _ in declared:
        if uniform_type == "shader":
            uniforms.append({"name": name, "kind": "shader"})
            continue
        if layout_color:
            if name in numbers:
                raise ShaderError(f"'{name}' is a layout(color) uniform, set it with --color")
            if name not in colors:
                defaults.append(name)
            color = colors.get(name, COLOR_DEFAULTS[palette % len(COLOR_DEFAULTS)])
            palette += 1
            uniforms.append({"name": name, "kind": "color", "color": color})
            continue
        if name in colors:
            raise ShaderError(f"'{name}' has no layout(color), so setColorUniform would throw")
        kind, count = component_count(uniform_type)
        if kind == "unknown":
            # Not an AGSL uniform type, such as sampler2D. Let the compiler explain it.
            continue
        if name in numbers:
            try:
                values = [float(part) for part in numbers[name].split(",")]
            except ValueError as error:
                raise SetupError(f"--uniform {name} is not numeric: {numbers[name]}") from error
            if len(values) != count:
                raise ShaderError(f"'{name}' is {uniform_type} and needs {count} value(s), got {len(values)}")
        elif name in SIZE_NAMES and count in (2, 3):
            values = [float(width), float(height), 1.0][:count]
        elif name in TIME_NAMES and count == 1 and kind == "float":
            time_uniform = name
            continue
        else:
            values = [0.0] * count
            defaults.append(name)
        uniforms.append(
            {"name": name, "kind": kind, "values": [int(v) for v in values] if kind == "int" else values}
        )

    request: dict[str, object] = {
        "source": source,
        "width": width,
        "height": height,
        "uniforms": uniforms,
        "timeUniform": time_uniform,
        "times": times if time_uniform else times[:1],
    }
    return request, defaults


def compile_findings(message: str) -> list[dict[str, object]]:
    """Split a Skia compiler message into findings with 1-based lines."""
    findings: list[dict[str, object]] = []
    for line in message.splitlines():
        match = SKIA_ERROR.match(line.strip())
        if match:
            findings.append({"line": int(match.group("line")), "message": match.group("message")})
    if not findings:
        findings.append({"line": 1, "message": " ".join(message.split()) or "unknown error"})
    return findings


def run_shader(device: Device, path: Path, args: argparse.Namespace) -> dict[str, object]:
    source = path.read_text(encoding="utf-8")
    result: dict[str, object] = {"file": str(path), "ok": False, "errors": [], "warnings": [], "images": []}
    try:
        request, defaults = build_request(source, *args.size, args.time, args.uniform, args.color)
    except ShaderError as error:
        result["errors"] = [{"line": 1, "stage": "uniform", "message": str(error)}]
        return result

    reply = device.send(request)
    if not reply.get("ok"):
        stage = str(reply.get("stage"))
        message = str(reply.get("message"))
        if stage in {"device", "runner"}:
            raise SetupError(message)
        found = compile_findings(message) if stage == "compile" else [{"line": 1, "message": message}]
        result["errors"] = [{"stage": stage, **item} for item in found]
        return result

    warnings = [f"not set, so the runner used defaults: {', '.join(defaults)}"] if defaults else []
    args.out.mkdir(parents=True, exist_ok=True)
    frames = reply["frames"]
    for frame in frames:
        suffix = f"-{frame['time']:g}s" if len(frames) > 1 else ""
        target = args.out / f"{path.stem}{suffix}.png"
        target.write_bytes(device.pull(frame["file"]))
        result["images"].append(str(target))
        if frame["flat"]:
            warnings.append(f"every pixel of {target.name} is {frame['flat']}")
    result.update(ok=True, sdk=reply["sdk"], warnings=warnings)
    return result


def format_human(results: list[dict[str, object]]) -> str:
    lines: list[str] = []
    for item in results:
        for error in item["errors"]:
            lines.append(f"{item['file']}:{error['line']}: error: {error['stage']}: {error['message']}")
        for warning in item["warnings"]:
            lines.append(f"{item['file']}: warning: {warning}")
        if item["ok"]:
            lines.append(f"{item['file']}: compiled on API {item['sdk']}, wrote {', '.join(item['images'])}")
    return "\n".join(lines)


def parse_size(text: str) -> tuple[int, int]:
    match = re.fullmatch(r"(\d+)x(\d+)", text)
    if match is None or not all(1 <= int(part) <= 4096 for part in match.groups()):
        raise argparse.ArgumentTypeError("use WIDTHxHEIGHT, up to 4096x4096")
    return int(match.group(1)), int(match.group(2))


def parse_times(text: str) -> list[float]:
    try:
        return [float(part) for part in text.split(",")]
    except ValueError as error:
        raise argparse.ArgumentTypeError("use seconds, such as 0 or 0,0.5,1") from error


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Compile and render AGSL on a device or emulator.")
    parser.add_argument("paths", nargs="+", type=Path, help="Shader files or directories")
    parser.add_argument("--uniform", action="append", default=[], metavar="NAME=V[,V]", help="Set a number uniform")
    parser.add_argument("--color", action="append", default=[], metavar="NAME=#RRGGBB", help="Set a layout(color) uniform")
    parser.add_argument("--time", type=parse_times, default=[0.0], help="Seconds to render, comma separated for several frames")
    parser.add_argument("--size", type=parse_size, default=(800, 500), help="Render size, default 800x500")
    parser.add_argument("--out", type=Path, default=Path("agsl-out"), help="Folder for PNG files")
    parser.add_argument("--device", help="adb serial, needed when several devices are online")
    parser.add_argument("--json", action="store_true", help="Print machine-readable results")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    try:
        args.uniform = parse_assignments(args.uniform, "--uniform")
        args.color = parse_assignments(args.color, "--color")
        for name, color in args.color.items():
            if not re.fullmatch(r"#(?:[0-9A-Fa-f]{6}|[0-9A-Fa-f]{8})", color):
                raise SetupError(f"--color {name} must be #RRGGBB or #AARRGGBB.")
        try:
            paths = iter_shader_paths(args.paths)
        except FileNotFoundError as error:
            raise SetupError(f"Path not found: {error}") from error
        if not paths:
            raise SetupError("No shader files found.")
        device = Device(find_adb(), args.device)
        results = [run_shader(device, path, args) for path in paths]
    except SetupError as error:
        print(error, file=sys.stderr)
        return 2

    print(json.dumps({"results": results}, indent=2) if args.json else format_human(results))
    return 0 if all(item["ok"] for item in results) else 1


if __name__ == "__main__":
    sys.exit(main())
