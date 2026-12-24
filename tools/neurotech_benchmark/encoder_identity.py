"""Best-effort, offline identity for a supplied encoder implementation.

This is not a code signature or a sandbox. Source-file hashes cover the
declaring files of the module classes, not transitive imports, native libraries,
runtime patches, closures, global state, or arbitrary non-state attributes.
The caller must declare all behavior-relevant architecture options and pin the
environment and tensor state separately. Only use trusted encoder code.
"""
from __future__ import annotations

from hashlib import sha256
import inspect
import json
import math
from pathlib import Path


def _canonical_json(value):
    """Serialize only plain JSON values, rejecting ambiguous/nonfinite inputs."""
    def validate(item):
        if item is None or type(item) in (str, bool, int):
            return
        if type(item) is float and math.isfinite(item):
            return
        if type(item) is list:
            for child in item:
                validate(child)
            return
        if type(item) is dict and all(type(key) is str for key in item):
            for child in item.values():
                validate(child)
            return
        raise ValueError("architecture config must contain only finite plain JSON values")

    validate(value)
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("utf-8")


def encoder_identity(model, *, architecture_config: dict) -> dict:
    """Fingerprint a module tree and an explicit, nonempty architecture config.

    `model` must implement PyTorch's `named_modules(remove_duplicate=False)`
    protocol. Source files must be locally readable. The returned JSON-safe
    dictionary can be embedded in a benchmark manifest; compare the entire
    identity across factory instances. The config digest binds the caller's
    declaration, not its truth. Tensor state must be hashed separately.
    """
    if type(architecture_config) is not dict or not architecture_config:
        raise ValueError("nonempty architecture_config object required")
    config_hash = sha256(_canonical_json(architecture_config)).hexdigest()
    named_modules = getattr(model, "named_modules", None)
    if not callable(named_modules):
        raise ValueError("encoder must implement named_modules")
    files, modules, paths = {}, [], set()
    try:
        for path, module in named_modules(remove_duplicate=False):
            if type(path) is not str or path in paths or (not modules and (path != "" or module is not model)):
                raise ValueError("invalid encoder module tree")
            paths.add(path)
            cls = type(module)
            qualified = f"{cls.__module__}.{cls.__qualname__}"
            try:
                source = inspect.getsourcefile(cls)
                if not source:
                    raise ValueError(f"source file unavailable for {qualified}")
                source_path = Path(source).resolve(strict=True)
                if source_path not in files:
                    files[source_path] = sha256(source_path.read_bytes()).hexdigest()
            except (OSError, TypeError) as exc:
                raise ValueError(f"source file unavailable for {qualified}") from exc
            modules.append({"path": path, "qualified_class": qualified,
                            "source_sha256": files[source_path]})
    except (TypeError, RecursionError) as exc:
        raise ValueError("invalid encoder module tree") from exc
    if not modules:
        raise ValueError("empty encoder module tree")
    # Sort by module path rather than relying on traversal/insertion order.
    modules.sort(key=lambda entry: entry["path"])
    identity = {"schema": "NTS.EncoderIdentity.v1", "qualified_class":
                f"{type(model).__module__}.{type(model).__qualname__}", "modules": modules,
                "repr_sha256": sha256(repr(model).encode("utf-8")).hexdigest(),
                "architecture_config_sha256": config_hash}
    identity["fingerprint_sha256"] = sha256(_canonical_json(identity)).hexdigest()
    return identity
