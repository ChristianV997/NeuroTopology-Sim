"""Best-effort, offline identity for a supplied encoder implementation.

This is not a code signature or a sandbox. Bind supported instance attributes,
nonpersistent buffers and declaring source files; reject unsupported values and
hooks. Transitive imports, class/global state and native libraries are not
authenticated. Pin the environment and tensor state separately; use trusted code.
"""
from __future__ import annotations

from dataclasses import fields, is_dataclass
from hashlib import sha256
import inspect
import json
import marshal
import math
from pathlib import Path
from types import CodeType

_MODULE_STORAGE = {"_parameters", "_buffers", "_modules", "_non_persistent_buffers_set"}
_HOOKS = {"_backward_pre_hooks", "_backward_hooks", "_forward_hooks",
          "_forward_hooks_with_kwargs", "_forward_hooks_always_called", "_forward_pre_hooks",
          "_forward_pre_hooks_with_kwargs", "_state_dict_hooks", "_state_dict_pre_hooks",
          "_load_state_dict_pre_hooks", "_load_state_dict_post_hooks"}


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
    declaration, not its truth. Persistent tensor state must be hashed separately.
    """
    if type(architecture_config) is not dict or not architecture_config:
        raise ValueError("nonempty architecture_config object required")
    config_hash = sha256(_canonical_json(architecture_config)).hexdigest()
    named_modules = getattr(model, "named_modules", None)
    if not callable(named_modules):
        raise ValueError("encoder must implement named_modules")
    files, tree, paths = {}, [], set()

    def source_digest(obj, qualified):
        try:
            source = inspect.getsourcefile(obj)
            if not source:
                raise ValueError(f"source file unavailable for {qualified}")
            source_path = Path(source).resolve(strict=True)
            if source_path not in files:
                files[source_path] = sha256(source_path.read_bytes()).hexdigest()
            return files[source_path]
        except (OSError, TypeError) as exc:
            raise ValueError(f"source file unavailable for {qualified}") from exc

    try:
        for path, module in named_modules(remove_duplicate=False):
            if type(path) is not str or path in paths or (not tree and (path != "" or module is not model)):
                raise ValueError("invalid encoder module tree")
            paths.add(path)
            tree.append((path, module))
    except (TypeError, RecursionError) as exc:
        raise ValueError("invalid encoder module tree") from exc
    if not tree:
        raise ValueError("empty encoder module tree")
    tree.sort(key=lambda pair: pair[0])
    module_paths = {}
    for path, module in tree:
        module_paths.setdefault(id(module), path)

    def encode(value):
        # Tag containers and scalars to avoid collisions (e.g. tuple vs list).
        if value is None or type(value) in (str, bool, int):
            return [type(value).__name__, value]
        if type(value) is float and math.isfinite(value):
            return ["float", value]
        if id(value) in module_paths:
            return ["module", module_paths[id(value)]]
        if type(value) in (list, tuple):
            return [type(value).__name__, [encode(v) for v in value]]
        if type(value) is dict and all(type(k) is str for k in value):
            return ["dict", [[k, encode(value[k])] for k in sorted(value)]]
        # Braindecode 2 modules hold frozensets. Order by encoded content, because
        # iteration order differs between processes; members face the same checks.
        if type(value) is frozenset:
            return ["frozenset", sorted((encode(v) for v in value), key=json.dumps)]
        # The pinned MIND implementation stores this frozen, three-integer
        # configuration on the module. Do not accept arbitrary dataclasses:
        # their methods, nested values and mutable state need separate review.
        cls = type(value)
        if cls.__module__ == "models.config" and cls.__qualname__ == "MINDConfig":
            if (not is_dataclass(value) or not cls.__dataclass_params__.frozen
                    or tuple(f.name for f in fields(value)) != ("embed_dim", "heads", "depth")):
                raise ValueError("unsupported MINDConfig schema")
            values = tuple(getattr(value, f.name) for f in fields(value))
            if (any(type(v) is not int for v in values)
                    or values not in ((384, 6, 10), (384, 6, 22), (512, 8, 22), (640, 10, 22))):
                raise ValueError("unsupported MINDConfig values")
            return ["MINDConfig", source_digest(cls, "models.config.MINDConfig"), list(values)]
        if inspect.isfunction(value) and value.__closure__ is None:
            name = f"{value.__module__}.{value.__qualname__}"
            def normalize_code(code):
                constants = tuple(normalize_code(c) if isinstance(c, CodeType) else c for c in code.co_consts)
                return code.replace(co_filename="", co_consts=constants)

            code_hash = sha256(marshal.dumps(normalize_code(value.__code__))).hexdigest()
            return ["function", name, source_digest(value, name),
                    code_hash, encode(value.__defaults__), encode(value.__kwdefaults__)]
        raise ValueError(f"unsupported encoder attribute type: {type(value).__module__}.{type(value).__qualname__}")

    def buffer_digest(value):
        if value is None:
            return None
        import torch
        if (not isinstance(value, torch.Tensor) or value.layout != torch.strided
                or value.is_quantized or value.device.type == "meta"):
            raise ValueError("nonpersistent encoder buffer must be a dense materialized tensor")
        tensor = value.detach().cpu().contiguous()
        if not torch.isfinite(tensor).all():
            raise ValueError("nonfinite nonpersistent encoder buffer")
        header = _canonical_json([str(tensor.dtype), list(tensor.shape)])
        return sha256(len(header).to_bytes(8, "big") + header +
                      tensor.reshape(-1).view(torch.uint8).numpy().tobytes()).hexdigest()

    modules = []
    for path, module in tree:
        cls = type(module)
        qualified = f"{cls.__module__}.{cls.__qualname__}"
        if not hasattr(module, "__dict__"):
            raise ValueError(f"encoder attributes unavailable for {qualified}")
        for base in cls.__mro__:
            slots = base.__dict__.get("__slots__", ())
            if isinstance(slots, str):
                slots = (slots,)
            if any(slot not in ("__dict__", "__weakref__") for slot in slots):
                raise ValueError(f"slotted encoder attributes are unsupported: {qualified}")
        attrs = {}
        for key, value in vars(module).items():
            if key in _HOOKS:
                if value:
                    raise ValueError(f"encoder hooks are not supported: {path}.{key}")
            elif key == "_is_full_backward_hook":
                if value is not None:
                    raise ValueError(f"encoder hooks are not supported: {path}.{key}")
            elif key not in _MODULE_STORAGE:
                if key in ("forward", "extract_features", "__call__"):
                    raise ValueError(f"instance-patched encoder method: {path}.{key}")
                attrs[key] = encode(value)
        buffers = getattr(module, "_buffers", {})
        nonpersistent = getattr(module, "_non_persistent_buffers_set", set())
        if not set(nonpersistent).issubset(buffers):
            raise ValueError("invalid nonpersistent buffer registry")
        modules.append({"path": path, "qualified_class": qualified,
                        "source_sha256": source_digest(cls, qualified),
                        "attributes": attrs,
                        "nonpersistent_buffers": {k: buffer_digest(buffers[k]) for k in sorted(nonpersistent)}})
    identity = {"schema": "NTS.EncoderIdentity.v2", "qualified_class":
                f"{type(model).__module__}.{type(model).__qualname__}", "modules": modules,
                "repr_sha256": sha256(repr(model).encode("utf-8")).hexdigest(),
                "architecture_config_sha256": config_hash}
    identity["fingerprint_sha256"] = sha256(_canonical_json(identity)).hexdigest()
    return identity
