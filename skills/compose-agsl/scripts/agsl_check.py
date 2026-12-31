#!/usr/bin/env python3
"""Lint AGSL shaders for mistakes that commonly appear when porting GLSL.

Uses only the Python standard library. This is a static checker, not a compiler:
it will not catch every RuntimeShader compile error.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

SHADER_SUFFIXES = {".agsl", ".glsl", ".frag", ".rts"}
KOTLIN_SETTER = re.compile(
    r"""\bset(?:Float|Int|Color)Uniform\s*\(\s*"([^"]+)"|"""
    r"""\bsetInput(?:Shader|Buffer)\s*\(\s*"([^"]+)"|"""
    r"""\bcreateRuntimeShaderEffect\s*\([^,]+,\s*"([^"]+)"\s*\)"""
)
UNIFORM_DECL = re.compile(
    r"(?:layout\s*\(\s*color\s*\)\s*)?uniform\s+"
    r"(?P<type>[A-Za-z_][A-Za-z0-9_]*)\s+"
    r"(?P<name>[A-Za-z_][A-Za-z0-9_]*)"
    r"(?:\s*\[[^\]]+\])?\s*;"
)
MAIN_DECL = re.compile(
    r"\b(?P<ret>half4|float4|vec4)\s+main\s*\("
)
LOCAL_DECL = re.compile(
    r"\b(?P<type>half(?:[234])?|float(?:[234])?|vec[234]|int(?:[234])?|"
    r"ivec[234]|bool(?:[234])?|bvec[234]|short(?:[234])?|"
    r"mat[234]|float[234]x[234]|half[234]x[234])\s+"
    r"(?P<name>[A-Za-z_][A-Za-z0-9_]*)\b"
)
FUNC_DECL = re.compile(
    r"\b(?:void|half(?:[234])?|float(?:[234])?|vec[234]|int(?:[234])?|"
    r"bool(?:[234])?|mat[234])\s+(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s*\("
)
IDENT = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\b")
COLOR_TYPES = {"half4", "float4", "vec4", "half3", "float3", "vec3"}
COLOR_NAME = re.compile(r"(color|colour|tint|albedo)", re.IGNORECASE)
HALF_TYPES = {"half", "half2", "half3", "half4"}
FLOAT_TYPES = {"float", "float2", "float3", "float4", "vec2", "vec3", "vec4"}

BUILTINS = {
    "main",
    "fragCoord",
    "in",
    "out",
    "inout",
    "uniform",
    "layout",
    "color",
    "const",
    "true",
    "false",
    "if",
    "else",
    "for",
    "while",
    "switch",
    "case",
    "default",
    "break",
    "continue",
    "return",
    "struct",
    "radians",
    "degrees",
    "sin",
    "cos",
    "tan",
    "asin",
    "acos",
    "atan",
    "pow",
    "exp",
    "log",
    "exp2",
    "log2",
    "sqrt",
    "inversesqrt",
    "abs",
    "sign",
    "floor",
    "ceil",
    "fract",
    "mod",
    "min",
    "max",
    "clamp",
    "saturate",
    "mix",
    "step",
    "smoothstep",
    "length",
    "distance",
    "dot",
    "cross",
    "normalize",
    "faceforward",
    "reflect",
    "refract",
    "matrixCompMult",
    "inverse",
    "lessThan",
    "lessThanEqual",
    "greaterThan",
    "greaterThanEqual",
    "equal",
    "notEqual",
    "any",
    "all",
    "not",
    "unpremul",
    "toLinearSrgb",
    "fromLinearSrgb",
    "eval",
    "shader",
    "half",
    "half2",
    "half3",
    "half4",
    "float",
    "float2",
    "float3",
    "float4",
    "vec2",
    "vec3",
    "vec4",
    "int",
    "int2",
    "int3",
    "int4",
    "ivec2",
    "ivec3",
    "ivec4",
    "bool",
    "bool2",
    "bool3",
    "bool4",
    "bvec2",
    "bvec3",
    "bvec4",
    "short",
    "short2",
    "short3",
    "short4",
    "mat2",
    "mat3",
    "mat4",
    "void",
}


@dataclass(frozen=True)
class Finding:
    file: str
    line: int
    severity: str
    code: str
    message: str


def strip_comments(source: str) -> str:
    """Replace comments with spaces, preserving newlines and string contents."""
    out: list[str] = []
    i = 0
    n = len(source)
    while i < n:
        if source.startswith("//", i):
            while i < n and source[i] != "\n":
                out.append(" ")
                i += 1
            continue
        if source.startswith("/*", i):
            out.append("  ")
            i += 2
            while i < n and not source.startswith("*/", i):
                out.append("\n" if source[i] == "\n" else " ")
                i += 1
            if i < n:
                out.append("  ")
                i += 2
            continue
        out.append(source[i])
        i += 1
    return "".join(out)


def line_of(source: str, index: int) -> int:
    return source.count("\n", 0, index) + 1


def iter_shader_paths(paths: Iterable[Path]) -> list[Path]:
    files: list[Path] = []
    for path in paths:
        if path.is_dir():
            files.extend(
                sorted(
                    child
                    for child in path.rglob("*")
                    if child.is_file() and child.suffix.lower() in SHADER_SUFFIXES
                )
            )
        elif path.is_file():
            files.append(path)
        else:
            raise FileNotFoundError(path)
    return files


def parse_uniforms(source: str) -> list[tuple[str, str, bool, int]]:
    uniforms: list[tuple[str, str, bool, int]] = []
    for match in UNIFORM_DECL.finditer(source):
        layout_color = "layout" in source[max(0, match.start() - 24) : match.start()] or match.group(0).lstrip().startswith("layout")
        # Re-evaluate layout from the full match text.
        layout_color = match.group(0).lstrip().startswith("layout")
        uniforms.append(
            (
                match.group("type"),
                match.group("name"),
                layout_color,
                line_of(source, match.start()),
            )
        )
    return uniforms


def declared_names(source: str) -> set[str]:
    names = set(BUILTINS)
    names.update(match.group("name") for match in UNIFORM_DECL.finditer(source))
    names.update(match.group("name") for match in LOCAL_DECL.finditer(source))
    names.update(match.group("name") for match in FUNC_DECL.finditer(source))
    names.update(re.findall(r"\bstruct\s+([A-Za-z_][A-Za-z0-9_]*)", source))
    return names


def local_types(source: str) -> dict[str, str]:
    types: dict[str, str] = {}
    for match in UNIFORM_DECL.finditer(source):
        types[match.group("name")] = match.group("type")
    for match in LOCAL_DECL.finditer(source):
        types[match.group("name")] = match.group("type")
    return types


def check_shader(path: Path, kotlin_source: str | None) -> list[Finding]:
    original = path.read_text(encoding="utf-8")
    source = strip_comments(original)
    findings: list[Finding] = []
    file_label = str(path)

    def add(index: int, severity: str, code: str, message: str) -> None:
        findings.append(
            Finding(
                file=file_label,
                line=line_of(original, index) if index >= 0 else 1,
                severity=severity,
                code=code,
                message=message,
            )
        )

    glsl_patterns = [
        (r"\bvoid\s+main\s*\(", "glsl-void-main", "AGSL main returns a color; do not use void main()."),
        (r"\bgl_FragColor\b", "glsl-frag-color", "gl_FragColor is GLSL-only; return the color from main."),
        (r"\bgl_FragCoord\b", "glsl-frag-coord", "gl_FragCoord is GLSL-only; use the fragCoord parameter."),
        (r"\bgl_FragData\b", "glsl-frag-data", "gl_FragData is GLSL-only; return the color from main."),
        (r"\bsampler(?:2D|Cube|ExternalOES)\b", "glsl-sampler", "AGSL has no sampler types; use uniform shader and eval()."),
        (r"\btexture(?:2D|Cube)?\s*\(", "glsl-texture", "texture/texture2D are GLSL-only; sample with shader.eval()."),
        (r"(?m)^\s*#", "glsl-preprocessor", "AGSL has no preprocessor; replace #version/#define/#ifdef with const values."),
        (r"\bprecision\s+(?:lowp|mediump|highp)\b", "glsl-precision", "precision statements are GLSL-only; use half/float types."),
        (r"\b(?:attribute|varying|invariant)\b", "glsl-varying", "attribute, varying, and invariant are not supported in AGSL."),
        (r"\bdiscard\s*;", "agsl-discard", "discard is not allowed in AGSL."),
    ]
    for pattern, code, message in glsl_patterns:
        for match in re.finditer(pattern, source):
            add(match.start(), "error", code, message)

    main_match = MAIN_DECL.search(source)
    if main_match is None and not re.search(r"\bvoid\s+main\s*\(", source):
        add(0, "error", "missing-main", "AGSL shaders must declare half4/float4/vec4 main(float2 fragCoord).")

    uniforms = parse_uniforms(source)
    declared = declared_names(source)
    types = local_types(source)

    for uniform_type, name, layout_color, line in uniforms:
        occurrences = len(re.findall(rf"\b{re.escape(name)}\b", source))
        if occurrences <= 1:
            findings.append(
                Finding(
                    file=file_label,
                    line=line,
                    severity="warning",
                    code="unused-uniform",
                    message=f"Uniform '{name}' is declared but never used.",
                )
            )
        if uniform_type in COLOR_TYPES and COLOR_NAME.search(name) and not layout_color:
            findings.append(
                Finding(
                    file=file_label,
                    line=line,
                    severity="warning",
                    code="color-uniform-layout",
                    message=(
                        f"Color uniform '{name}' should use layout(color) so Android can "
                        "convert it into the working color space."
                    ),
                )
            )

    for match in IDENT.finditer(source):
        name = match.group(0)
        if name in declared:
            continue
        # Swizzles such as resolution.xy or color.rgb are field selectors, not identifiers.
        if match.start() > 0 and source[match.start() - 1] == ".":
            continue
        findings.append(
            Finding(
                file=file_label,
                line=line_of(source, match.start()),
                severity="error",
                code="missing-uniform",
                message=f"'{name}' is used but not declared as a uniform, local, or function.",
            )
        )

    if main_match is not None:
        ret = main_match.group("ret")
        for match in re.finditer(r"\breturn\s+(float4|vec4|half4)\s*\(", source):
            ctor = match.group(1)
            if ret in HALF_TYPES and ctor in {"float4", "vec4"}:
                add(
                    match.start(),
                    "warning",
                    "half-float",
                    f"main returns {ret}, but this returns {ctor}. It compiles with an implicit conversion; make it explicit.",
                )
            if ret in FLOAT_TYPES and ctor == "half4":
                add(
                    match.start(),
                    "warning",
                    "half-float",
                    f"main returns {ret}, but this returns half4. It compiles with an implicit conversion; make it explicit.",
                )

    for match in re.finditer(
        r"\b(?P<dest_type>half(?:[234])?)\s+(?P<dest>[A-Za-z_][A-Za-z0-9_]*)\s*=\s*(?P<src>[A-Za-z_][A-Za-z0-9_]*)\s*;",
        source,
    ):
        src_type = types.get(match.group("src"))
        if src_type in FLOAT_TYPES:
            add(
                match.start(),
                "warning",
                "half-float",
                (
                    f"{src_type} '{match.group('src')}' is narrowed to {match.group('dest_type')} "
                    f"'{match.group('dest')}' implicitly. Cast it if the precision loss is intended."
                ),
            )

    if kotlin_source is not None:
        kotlin_names = {
            next(group for group in match.groups() if group)
            for match in KOTLIN_SETTER.finditer(kotlin_source)
        }
        shader_names = {name for _, name, _, _ in uniforms}
        missing_in_kotlin = sorted(shader_names - kotlin_names)
        extra_in_kotlin = sorted(kotlin_names - shader_names)
        if missing_in_kotlin or extra_in_kotlin:
            details = []
            if missing_in_kotlin:
                details.append("shader uniforms with no Kotlin setter: " + ", ".join(missing_in_kotlin))
            if extra_in_kotlin:
                details.append("Kotlin setters with no shader uniform: " + ", ".join(extra_in_kotlin))
            findings.append(
                Finding(
                    file=file_label,
                    line=1,
                    severity="error",
                    code="kotlin-uniform-mismatch",
                    message="; ".join(details),
                )
            )

    findings.sort(key=lambda item: (item.file, item.line, item.code, item.message))
    # Deduplicate identical findings from overlapping regexes.
    unique: list[Finding] = []
    seen: set[tuple[object, ...]] = set()
    for finding in findings:
        key = (finding.file, finding.line, finding.code, finding.message)
        if key not in seen:
            seen.add(key)
            unique.append(finding)
    return unique


def format_human(findings: list[Finding]) -> str:
    if not findings:
        return "No AGSL issues found."
    lines = [
        f"{item.file}:{item.line}: {item.severity}: {item.code}: {item.message}"
        for item in findings
    ]
    errors = sum(1 for item in findings if item.severity == "error")
    warnings = sum(1 for item in findings if item.severity == "warning")
    lines.append(f"{errors} error(s), {warnings} warning(s)")
    return "\n".join(lines)


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Check AGSL shaders for common mistakes.")
    parser.add_argument("paths", nargs="+", type=Path, help="Shader files or directories")
    parser.add_argument("--kotlin", type=Path, help="Kotlin/Java host file that sets uniforms")
    parser.add_argument("--json", action="store_true", help="Print machine-readable findings")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Treat warnings as failures",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    try:
        shader_paths = iter_shader_paths(args.paths)
    except FileNotFoundError as error:
        print(f"Path not found: {error}", file=sys.stderr)
        return 2

    if not shader_paths:
        print("No shader files found.", file=sys.stderr)
        return 2

    kotlin_source = None
    if args.kotlin is not None:
        kotlin_source = args.kotlin.read_text(encoding="utf-8")

    findings: list[Finding] = []
    for path in shader_paths:
        findings.extend(check_shader(path, kotlin_source))

    if args.json:
        print(json.dumps({"findings": [asdict(item) for item in findings]}, indent=2))
    else:
        print(format_human(findings))

    has_error = any(item.severity == "error" for item in findings)
    has_warning = any(item.severity == "warning" for item in findings)
    if has_error or (args.strict and has_warning):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
