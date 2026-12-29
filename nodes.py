from __future__ import annotations

import copy
import hashlib
import json
import re
import time
import uuid
from functools import lru_cache
from pathlib import Path, PurePosixPath, PureWindowsPath

import numpy as np
import torch
from PIL import Image, ImageOps, ImageSequence
from PIL.PngImagePlugin import PngInfo

import comfy.model_management
import folder_paths
from comfy.cli_args import args
from comfy_api.latest import io
from comfy_execution.utils import get_executing_context


CATEGORY = "Easy Image Nodes"
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
SAVE_FORMATS = {"png": ".png", "jpg": ".jpg", "webp": ".webp"}
SAVE_EXTENSIONS = set(SAVE_FORMATS.values())
STRIPPED_SAVE_EXTENSIONS = SAVE_EXTENSIONS | {".jpeg"}
SORT_ORDERS = ("ascending", "descending")
DATE_TOKEN_RE = re.compile(r"%date:([^%]+)%")
FORMAT_TOKEN_RE = re.compile(r"%([^%]+)%")

_requeued_runs: set[tuple[int, str, int]] = set()


def _resolve_source_path(value: str, label: str) -> Path:
    value = str(value or "").strip().replace("\\", "/")
    path = Path(value).expanduser()
    if path.is_absolute():
        return path.resolve()
    relative_path = _clean_relative_path(value, label)
    base = Path(folder_paths.get_input_directory()).resolve()
    full_path = (base / relative_path).resolve()
    if not full_path.is_relative_to(base):
        raise RuntimeError(f"Input path escapes the ComfyUI input directory: {relative_path}")
    return full_path


def _resolve_image_file(image: str) -> Path:
    # The native picker marks generated and temporary files with [output] or [temp].
    path = Path(folder_paths.get_annotated_filepath(_clean_relative_path(image, "image")))
    if not path.is_file():
        raise RuntimeError(f"Image does not exist: {image}")
    if path.suffix.lower() not in IMAGE_EXTENSIONS:
        raise RuntimeError(f"Unsupported image extension: {path.suffix}")
    return path


def _as_folder_file_path(root: Path, relative_path: str) -> Path:
    path = (root / relative_path).resolve()
    if not path.is_relative_to(root):
        raise RuntimeError(f"File path escapes the selected folder: {relative_path}")
    return path


def _clean_relative_path(value: str, label: str) -> str:
    value = str(value or "").strip().replace("\\", "/")
    if not value:
        raise RuntimeError(f"{label} is empty.")

    posix = PurePosixPath(value)
    windows = PureWindowsPath(value)
    if posix.is_absolute() or windows.is_absolute() or windows.drive:
        raise RuntimeError(f"{label} must be relative to the ComfyUI directory it belongs to: {value}")

    parts = [part for part in posix.parts if part not in ("", ".")]
    if any(part == ".." for part in parts):
        raise RuntimeError(f"{label} cannot contain '..': {value}")
    if not parts:
        raise RuntimeError(f"{label} is empty.")
    return "/".join(parts)


def _clean_optional_output_folder(value: str) -> str:
    value = str(value or "").strip().replace("\\", "/")
    if not value:
        return ""

    posix = PurePosixPath(value)
    windows = PureWindowsPath(value)
    if posix.is_absolute() or windows.is_absolute() or windows.drive:
        raise RuntimeError(f"Output folder must be relative to the ComfyUI output directory: {value}")

    parts = [part for part in posix.parts if part not in ("", ".")]
    if any(part == ".." for part in parts):
        raise RuntimeError(f"Output folder cannot contain '..': {value}")
    return "/".join(parts)


def _path_metadata(relative_path: str) -> tuple[str, str, str, str]:
    clean_path = _clean_relative_path(relative_path, "image path")
    name = PurePosixPath(clean_path).name
    suffix = PurePosixPath(clean_path).suffix
    stem = name[: -len(suffix)] if suffix else name
    return name, stem, suffix.lower(), clean_path


def _normalize_save_format(extension: str) -> str:
    value = str(extension or "").strip().lower().lstrip(".")
    if value == "jpeg":
        value = "jpg"
    if value not in SAVE_FORMATS:
        raise RuntimeError(f"Unsupported output extension: {extension}")
    return value


def _normalize_sort_order(sort_order: str) -> str:
    value = str(sort_order or "ascending").strip().lower()
    if value not in SORT_ORDERS:
        raise RuntimeError(f"Unsupported sort order: {sort_order}")
    return value


def _is_linked_prompt_input(prompt, unique_id, input_name: str) -> bool:
    if prompt is None or unique_id is None or not isinstance(prompt, dict):
        return False

    node = prompt.get(str(unique_id))
    if node is None:
        node = prompt.get(unique_id)
    if not isinstance(node, dict):
        return False

    inputs = node.get("inputs", {})
    if not isinstance(inputs, dict):
        return False

    value = inputs.get(input_name)
    return isinstance(value, (list, tuple)) and len(value) == 2


def _normalize_token_name(value) -> str:
    return re.sub(r"\s+", "", str(value or "")).casefold()


def _prompt_node_labels(node_id, node: dict) -> set[str]:
    labels = {_normalize_token_name(node_id)}

    class_type = node.get("class_type")
    if class_type:
        labels.add(_normalize_token_name(class_type))

    meta = node.get("_meta")
    if isinstance(meta, dict) and meta.get("title"):
        labels.add(_normalize_token_name(meta["title"]))

    return labels


def _prompt_input_value(prompt, node_name: str, input_name: str, extra_pnginfo=None):
    if not isinstance(prompt, dict):
        return None

    target_node = _normalize_token_name(node_name)
    target_input = _normalize_token_name(input_name)
    workflow = extra_pnginfo.get("workflow", {}) if isinstance(extra_pnginfo, dict) else {}
    alias_node_ids = {
        str(node["id"])
        for node in workflow.get("nodes", [])
        if _normalize_token_name(node.get("properties", {}).get("Node name for S&R")) == target_node
    }
    for node_id, node in prompt.items():
        if not isinstance(node, dict):
            continue
        if alias_node_ids:
            matches = str(node_id) in alias_node_ids
        else:
            matches = target_node in _prompt_node_labels(node_id, node)
        if not matches:
            continue

        inputs = node.get("inputs", {})
        if not isinstance(inputs, dict):
            continue
        for key, value in inputs.items():
            if _normalize_token_name(key) != target_input:
                continue
            if isinstance(value, (list, tuple)) and len(value) == 2:
                return None
            return value
    return None


def _format_prompt_value(value) -> str:
    if isinstance(value, (str, int, float, bool)):
        return str(value)
    return json.dumps(value, ensure_ascii=False)


def _comfy_date_to_strftime(date_format: str) -> str:
    replacements = (
        ("yyyy", "%Y"),
        ("yy", "%y"),
        ("MM", "%m"),
        ("dd", "%d"),
        ("HH", "%H"),
        ("hh", "%H"),
        ("mm", "%M"),
        ("ss", "%S"),
    )
    output = date_format
    for source, target in replacements:
        output = output.replace(source, target)
    return output


def _expand_filename_format(value: str, image_width: int, image_height: int, prompt=None, extra_pnginfo=None) -> str:
    def replace_date(match: re.Match) -> str:
        return time.strftime(_comfy_date_to_strftime(match.group(1)), time.localtime())

    value = DATE_TOKEN_RE.sub(replace_date, str(value or ""))
    builtin_values = {
        "width": str(image_width),
        "height": str(image_height),
        "year": str(time.localtime().tm_year),
        "month": str(time.localtime().tm_mon).zfill(2),
        "day": str(time.localtime().tm_mday).zfill(2),
        "hour": str(time.localtime().tm_hour).zfill(2),
        "minute": str(time.localtime().tm_min).zfill(2),
        "second": str(time.localtime().tm_sec).zfill(2),
    }

    def replace_token(match: re.Match) -> str:
        token = match.group(1)
        normalized = _normalize_token_name(token)
        if normalized in builtin_values:
            return builtin_values[normalized]

        if "." in token:
            node_name, input_name = token.rsplit(".", 1)
            value = _prompt_input_value(prompt, node_name, input_name, extra_pnginfo)
            if value is not None:
                return re.sub(r'[/?<>\\:*|"\x00-\x1f\x7f]', "_", _format_prompt_value(value))
        return match.group(0)

    return FORMAT_TOKEN_RE.sub(replace_token, value)


def _clean_optional_filename_prefix(value: str) -> str:
    value = str(value or "").strip().replace("\\", "/")
    if not value:
        return ""

    posix = PurePosixPath(value)
    windows = PureWindowsPath(value)
    if posix.is_absolute() or windows.is_absolute() or windows.drive:
        raise RuntimeError(f"Filename prefix must be relative to the ComfyUI output directory: {value}")

    parts = [part for part in posix.parts if part not in ("", ".")]
    if any(part == ".." for part in parts):
        raise RuntimeError(f"Filename prefix cannot contain '..': {value}")
    return "/".join(parts)


def _next_auto_counter(output_folder: Path, stem: str, suffix: str) -> int:
    if stem:
        pattern = re.compile(rf"^{re.escape(stem)}_(\d+){re.escape(suffix)}$", re.IGNORECASE)
    else:
        pattern = re.compile(rf"^(\d+){re.escape(suffix)}$", re.IGNORECASE)

    highest = 0
    if output_folder.is_dir():
        for path in output_folder.iterdir():
            if not path.is_file():
                continue
            match = pattern.match(path.name)
            if match:
                highest = max(highest, int(match.group(1)))
    return highest + 1


def _auto_increment_relative_path(
    filename_prefix: str,
    extension: str,
    output_dir: Path,
) -> str:
    suffix = SAVE_FORMATS[_normalize_save_format(extension)]
    clean_prefix = _clean_optional_filename_prefix(filename_prefix)

    subfolder = ""
    stem = ""
    if clean_prefix:
        prefix_path = PurePosixPath(clean_prefix)
        if str(prefix_path.parent) != ".":
            subfolder = prefix_path.parent.as_posix()
        stem = prefix_path.name
        if PurePosixPath(stem).suffix.lower() in STRIPPED_SAVE_EXTENSIONS:
            stem = stem[: -len(PurePosixPath(stem).suffix)]

    target_folder = (output_dir / subfolder).resolve()
    if not target_folder.is_relative_to(output_dir):
        raise RuntimeError(f"Output path escapes the ComfyUI output directory: {clean_prefix}")

    counter = _next_auto_counter(target_folder, stem, suffix)
    while True:
        filename = f"{stem}_{counter:04d}{suffix}" if stem else f"{counter:04d}{suffix}"
        candidate = target_folder / filename
        if not candidate.exists():
            break
        counter += 1

    if subfolder:
        return f"{subfolder}/{filename}"
    return filename


def _replace_path_extension(relative_path: str, extension: str) -> str:
    suffix = SAVE_FORMATS[_normalize_save_format(extension)]
    path = PurePosixPath(_clean_relative_path(relative_path, "filename"))
    if path.suffix.lower() in IMAGE_EXTENSIONS:
        path = path.with_suffix(suffix)
    else:
        path = PurePosixPath(f"{path.as_posix()}{suffix}")
    return path.as_posix()


def _list_folder_files(root: Path, sort_order: str, extensions: set[str]) -> list[str]:
    if not root.is_dir():
        raise RuntimeError(f"Folder does not exist: {root}")

    files: list[str] = []
    for path in root.rglob("*"):
        if path.suffix.lower() in extensions and path.is_file():
            files.append(path.relative_to(root).as_posix())
    files.sort(key=lambda item: (item.casefold(), item), reverse=_normalize_sort_order(sort_order) == "descending")
    if not files:
        raise RuntimeError(f"No supported files ({', '.join(sorted(extensions))}) found in folder: {root}")
    return files


def _range_progress(count: int, start_index: int, max_runs: int, index: int) -> dict[str, int]:
    if not 0 <= start_index < count:
        raise RuntimeError(f"start_index {start_index} is outside the valid range 0..{count - 1}.")
    if max_runs < 0:
        raise RuntimeError("max_runs must be 0 or greater.")
    remaining = count - start_index
    total = min(remaining, max_runs) if max_runs else remaining
    if not start_index <= index < start_index + total:
        raise RuntimeError(f"Index {index} is outside the selected range {start_index}..{start_index + total - 1}.")
    return {"current": index - start_index + 1, "total": total, "file": index + 1, "files": count}


@lru_cache(maxsize=4)
def _prompt_line_offsets(path: Path, _version: tuple[int, ...]) -> list[int]:
    # Keep only seek positions across runs. A file change invalidates the index.
    offsets = []
    with path.open(encoding="utf-8-sig") as stream:
        while True:
            offset = stream.tell()
            line = stream.readline()
            if not line:
                break
            if line.strip():
                offsets.append(offset)
    if not offsets:
        raise RuntimeError(f"No non-empty prompts found in {path}.")
    return offsets


def _load_image_tensor(path: Path) -> tuple[torch.Tensor, torch.Tensor]:
    dtype = comfy.model_management.intermediate_dtype() if hasattr(comfy.model_management, "intermediate_dtype") else torch.float32
    device = comfy.model_management.intermediate_device()

    output_images = []
    output_masks = []
    width = height = None

    with Image.open(path) as img:
        for frame in ImageSequence.Iterator(img):
            frame = ImageOps.exif_transpose(frame)
            rgba = frame.convert("RGBA")

            if width is None or height is None:
                width, height = rgba.size
            if rgba.size != (width, height):
                continue

            arr = np.asarray(rgba).astype(np.float32) / 255.0
            rgb = torch.from_numpy(arr[..., :3])[None,]
            alpha_mask = 1.0 - torch.from_numpy(arr[..., 3])[None,]
            output_images.append(rgb.to(dtype=dtype))
            output_masks.append(alpha_mask.to(dtype=dtype))

    if not output_images:
        raise RuntimeError(f"No loadable image frames found: {path}")

    image = torch.cat(output_images, dim=0).to(device=device, dtype=dtype)
    mask = torch.cat(output_masks, dim=0).to(device=device, dtype=dtype)
    return image, mask


def _hash_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def _resize_mask(mask: torch.Tensor, width: int, height: int) -> torch.Tensor:
    if mask.ndim == 3:
        mask = mask[0]
    mask = mask.detach().cpu().float().clamp(0, 1)
    if mask.shape[-2:] == (height, width):
        return mask

    mask = torch.nn.functional.interpolate(
        mask.unsqueeze(0).unsqueeze(0),
        size=(height, width),
        mode="bilinear",
        align_corners=False,
    )
    return mask.squeeze(0).squeeze(0).clamp(0, 1)


def _image_to_pil(image: torch.Tensor, mask: torch.Tensor | None) -> Image.Image:
    if image.ndim != 3:
        raise RuntimeError("Easy Save Image expects a single image, not an image batch.")

    image = image.detach().cpu().float().clamp(0, 1)
    height, width, channels = image.shape
    if channels < 3:
        raise RuntimeError("Easy Save Image expects image tensors with at least 3 channels.")

    rgb = (image[..., :3].numpy() * 255.0).clip(0, 255).astype(np.uint8)
    if mask is not None:
        alpha = (1.0 - _resize_mask(mask, width, height).numpy()).clip(0, 1)
        alpha = (alpha * 255.0).clip(0, 255).astype(np.uint8)
        rgba = np.dstack((rgb, alpha))
        return Image.fromarray(rgba)

    if channels >= 4:
        alpha = (image[..., 3].numpy() * 255.0).clip(0, 255).astype(np.uint8)
        rgba = np.dstack((rgb, alpha))
        return Image.fromarray(rgba)

    return Image.fromarray(rgb)


def _save_pil_image(
    img: Image.Image,
    path: Path,
    prompt=None,
    extra_pnginfo=None,
    parameters: str = "",
    metadata_enabled: bool = True,
) -> None:
    ext = path.suffix.lower()
    if ext not in SAVE_EXTENSIONS:
        raise RuntimeError(f"Unsupported output extension: {path.suffix or '(none)'}")

    metadata_enabled = metadata_enabled and not args.disable_metadata
    exif_bytes = b""
    if metadata_enabled and ext in {".jpg", ".webp"}:
        exif = Image.Exif()
        if prompt is not None:
            exif[0x0110] = f"prompt:{json.dumps(prompt)}"
        if extra_pnginfo is not None:
            for index, (key, value) in enumerate(extra_pnginfo.items()):
                exif[0x010F - index] = f"{key}:{json.dumps(value)}"
        if parameters:
            exif[0x8769] = {0x9286: b"UNICODE\x00" + parameters.encode("utf-16-be")}
        exif_bytes = exif.tobytes()
        if ext == ".jpg" and len(exif_bytes) > 65533:
            raise RuntimeError("JPG metadata exceeds 65,533 bytes. Use PNG or WebP to keep the full workflow.")

    path.parent.mkdir(parents=True, exist_ok=True)
    if ext == ".png":
        metadata = None
        if metadata_enabled:
            metadata = PngInfo()
            if parameters:
                metadata.add_text("parameters", parameters)
            if prompt is not None:
                metadata.add_text("prompt", json.dumps(prompt))
            if extra_pnginfo is not None:
                for key, value in extra_pnginfo.items():
                    metadata.add_text(key, json.dumps(value))
        img.save(path, pnginfo=metadata, compress_level=4)
    elif ext == ".jpg":
        img.convert("RGB").save(path, format="JPEG", quality=100, subsampling=0, exif=exif_bytes)
    elif ext == ".webp":
        img.save(path, format="WEBP", lossless=True, quality=100, method=6, exact=True, exif=exif_bytes)
    else:
        raise RuntimeError(f"Unsupported output extension: {path.suffix or '(none)'}")


def _format_a1111_parameters(positive: str | None, negative: str | None) -> str:
    positive = str(positive or "").strip()
    negative = str(negative or "").strip()
    if positive and negative:
        return f"{positive}\nNegative prompt: {negative}"
    if negative:
        return f"Negative prompt: {negative}"
    return positive


def _requeue_next(job: dict) -> None:
    if not job.get("auto_requeue"):
        return

    import server

    next_index = int(job["index"]) + 1
    total = int(job["total"])
    start_index = int(job.get("start_index", 0))
    max_runs = int(job.get("max_runs", 0))
    if next_index >= total:
        return
    if max_runs > 0 and next_index >= start_index + max_runs:
        return

    queue = server.PromptServer.instance.prompt_queue
    running = queue.currently_running
    for run_id, value in running.items():
        if len(running) == 1 or value[1] == get_executing_context().prompt_id:
            break
    else:
        return

    node_id = str(job["node_id"])
    guard_key = (run_id, node_id, next_index)
    if guard_key in _requeued_runs:
        return
    _requeued_runs.add(guard_key)

    prompt = copy.deepcopy(value[2])
    if node_id not in prompt:
        raise RuntimeError(f"Cannot requeue: loader node {node_id} is not in the prompt.")
    prompt[node_id]["inputs"]["current_index"] = next_index

    new_number = -server.PromptServer.instance.number
    server.PromptServer.instance.number += 1
    queue.put((new_number, str(uuid.uuid4()), prompt, *value[3:]))


class EasyImageNodesLoadImage:
    @classmethod
    def INPUT_TYPES(cls):
        input_dir = Path(folder_paths.get_input_directory())
        files = sorted(
            (
                path.relative_to(input_dir).as_posix()
                for path in input_dir.rglob("*")
                if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
            ),
            key=str.casefold,
        )
        return {
            "required": {
                "image": (files,),
            },
        }

    RETURN_TYPES = ("IMAGE", "MASK", "STRING", "STRING")
    RETURN_NAMES = ("IMAGE", "MASK", "filename", "extension")
    FUNCTION = "load_image"
    CATEGORY = CATEGORY

    def load_image(self, image: str):
        path = _resolve_image_file(image)
        image_tensor, mask_tensor = _load_image_tensor(path)
        return (image_tensor, mask_tensor, path.stem, path.suffix.lower())

    @classmethod
    def IS_CHANGED(cls, image: str):
        try:
            return _hash_file(_resolve_image_file(image))
        except Exception:
            return "invalid"

    @classmethod
    def VALIDATE_INPUTS(cls, image: str):
        try:
            _resolve_image_file(image)
        except Exception as exc:
            return str(exc)
        return True


class EasyImageNodesLoadImagesFromFolder:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "folder": ("STRING", {"default": "", "multiline": False, "tooltip": "Absolute folder path on the ComfyUI server, or a path relative to ComfyUI input."}),
                "sort_order": (list(SORT_ORDERS), {"default": "ascending"}),
                "auto_requeue": ("BOOLEAN", {"default": False, "tooltip": "Only for normal Run with job connected to Easy Save Image. Run Index Range works independently."}),
                "start_index": ("INT", {"default": 0, "min": 0, "max": 1_000_000, "tooltip": "First file in sorted order, starting at 0."}),
                "max_runs": ("INT", {"default": 0, "min": 0, "max": 1_000_000, "tooltip": "Maximum workflow runs. 0 means all remaining files."}),
                "current_index": ("INT", {"default": 0, "min": 0, "max": 1_000_000, "advanced": True}),
            },
            "hidden": {
                "unique_id": "UNIQUE_ID",
            },
        }

    RETURN_TYPES = ("IMAGE", "MASK", "STRING", "STRING", "STRING", "EASY_IMAGE_JOB")
    RETURN_NAMES = ("IMAGE", "MASK", "filename", "extension", "relative_path", "job")
    FUNCTION = "load_image"
    CATEGORY = CATEGORY

    def load_image(
        self,
        folder: str,
        sort_order: str = "ascending",
        auto_requeue: bool = False,
        start_index: int = 0,
        max_runs: int = 0,
        current_index: int = 0,
        unique_id=None,
    ):
        root = _resolve_source_path(folder, "folder")
        files = _list_folder_files(root, sort_order, IMAGE_EXTENSIONS)
        effective_index = max(start_index, current_index)
        progress = _range_progress(len(files), start_index, max_runs, effective_index)

        relative_path = files[effective_index]
        path = _as_folder_file_path(root, relative_path)
        _, filename, extension, clean_path = _path_metadata(relative_path)
        image_tensor, mask_tensor = _load_image_tensor(path)
        job = {
            "node_id": str(unique_id) if unique_id is not None else "",
            "folder": root.as_posix(),
            "relative_path": clean_path,
            "sort_order": _normalize_sort_order(sort_order),
            "index": effective_index,
            "total": len(files),
            "start_index": start_index,
            "max_runs": max_runs,
            "auto_requeue": bool(auto_requeue),
        }
        return {
            "result": (image_tensor, mask_tensor, filename, extension, clean_path, job),
            "ui": {"easy_folder_progress": [progress]},
        }

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        # Running the same selection again must still emit progress and save each image.
        return get_executing_context().prompt_id

    @classmethod
    def VALIDATE_INPUTS(
        cls,
        folder: str,
        sort_order: str = "ascending",
        start_index: int = 0,
        max_runs: int = 0,
        current_index: int = 0,
        **kwargs,
    ):
        if None in (folder, sort_order, start_index, max_runs, current_index):
            # Linked inputs are only available at execution time.
            return True
        try:
            files = _list_folder_files(_resolve_source_path(folder, "folder"), sort_order, IMAGE_EXTENSIONS)
            _range_progress(len(files), start_index, max_runs, max(start_index, current_index))
        except Exception as exc:
            return str(exc)
        return True


class _PromptLoader(io.ComfyNode):
    @staticmethod
    def _schema(node_id: str, display_name: str, description: str, source: io.String.Input, unit: str) -> io.Schema:
        return io.Schema(
            node_id=node_id,
            display_name=display_name,
            category=CATEGORY,
            description=f"{description} Use Run Index Range to process the selected range without a job connection.",
            inputs=[
                io.String.Input("prior_prompt", optional=True, force_input=True, tooltip="Optional text to prepend to each prompt."),
                source,
                io.Combo.Input("sort_order", options=list(SORT_ORDERS), default="ascending"),
                io.Boolean.Input("append_comma", default=False, tooltip="End the combined prompt with a comma and one space."),
                io.Boolean.Input("auto_requeue", default=True, tooltip="Only for normal Run with job connected to Easy Save Image. Run Index Range works independently."),
                io.Int.Input("start_index", default=0, min=0, max=1_000_000, optional=True, tooltip=f"First {unit} in the selected order, starting at 0."),
                io.Int.Input("max_runs", default=0, min=0, max=1_000_000, optional=True, tooltip=f"Maximum workflow runs. 0 means all remaining {unit}s."),
                io.Int.Input("current_index", default=0, min=0, optional=True, advanced=True),
            ],
            hidden=[io.Hidden.unique_id],
            outputs=[
                io.String.Output("prompt"),
                io.Custom("EASY_IMAGE_JOB").Output("job"),
            ],
        )

    @classmethod
    def fingerprint_inputs(cls, **kwargs):
        # A fresh queue must run the loader and save node even when the prompts match.
        return get_executing_context().prompt_id

    @classmethod
    def _output(cls, text: str, prior_prompt: str, append_comma: bool, auto_requeue: bool, progress: dict[str, int]) -> io.NodeOutput:
        separators = ", \t\r\n"
        prefix = prior_prompt.strip().rstrip(separators)
        suffix = text.strip().lstrip(separators)
        prompt = ", ".join(part for part in (prefix, suffix) if part)
        if append_comma and prompt:
            prompt = prompt.rstrip(separators) + ", "

        job = {
            "node_id": cls.hidden.unique_id,
            "index": progress["current"] - 1,
            "total": progress["total"],
            "auto_requeue": auto_requeue,
        }
        return io.NodeOutput(prompt, job, ui={"easy_folder_progress": [progress]})


class EasyImageNodesLoadPrompt(_PromptLoader):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return cls._schema(
            node_id="EasyImageNodes_LoadPrompt",
            display_name="Easy Load Prompt",
            description="Read one non-empty line per run from a UTF-8 .txt file. Descending reads from the bottom up.",
            source=io.String.Input("file", default="", tooltip="Absolute .txt path or file under ComfyUI input. Blank lines are skipped."),
            unit="non-empty line",
        )

    @classmethod
    def execute(
        cls,
        file: str,
        sort_order: str = "ascending",
        append_comma: bool = False,
        auto_requeue: bool = True,
        start_index: int = 0,
        max_runs: int = 0,
        current_index: int = 0,
        prior_prompt: str = "",
    ) -> io.NodeOutput:
        path = _resolve_source_path(file, "file")
        if path.suffix.lower() != ".txt":
            raise RuntimeError(f"Expected a .txt file: {path}")
        if not path.is_file():
            raise RuntimeError(f"Prompt file does not exist: {path}")

        stat = path.stat()
        index = start_index + current_index
        try:
            offsets = _prompt_line_offsets(path, (stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size))
            progress = _range_progress(len(offsets), start_index, max_runs, index)
            if _normalize_sort_order(sort_order) == "descending":
                index = len(offsets) - 1 - index
            with path.open(encoding="utf-8-sig") as stream:
                stream.seek(offsets[index])
                text = stream.readline()
        except UnicodeDecodeError as exc:
            raise RuntimeError(f"Save the prompt file as UTF-8: {path}") from exc

        return cls._output(text, prior_prompt, append_comma, auto_requeue, progress)


class EasyImageNodesLoadPromptsFromFolder(_PromptLoader):
    @classmethod
    def define_schema(cls) -> io.Schema:
        return cls._schema(
            node_id="EasyImageNodes_LoadPromptsFromFolder",
            display_name="Easy Load Prompts From Folder",
            description="Append one UTF-8 .txt file per run.",
            source=io.String.Input("folder", default="", tooltip="Absolute path or folder under ComfyUI input. Includes subfolders."),
            unit="file",
        )

    @classmethod
    def execute(
        cls,
        folder: str,
        sort_order: str = "ascending",
        append_comma: bool = False,
        auto_requeue: bool = True,
        start_index: int = 0,
        max_runs: int = 0,
        current_index: int = 0,
        prior_prompt: str = "",
    ) -> io.NodeOutput:
        root = _resolve_source_path(folder, "folder")
        files = _list_folder_files(root, sort_order, {".txt"})
        file_index = start_index + current_index
        progress = _range_progress(len(files), start_index, max_runs, file_index)
        path = _as_folder_file_path(root, files[file_index])
        if path.suffix.lower() != ".txt":
            raise RuntimeError(f"Expected a .txt file: {path}")
        try:
            text = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError as exc:
            raise RuntimeError(f"Save the prompt file as UTF-8: {path}") from exc

        return cls._output(text, prior_prompt, append_comma, auto_requeue, progress)


class EasyImageNodesSaveImage:
    def __init__(self):
        self.output_dir = Path(folder_paths.get_output_directory()).resolve()

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "images": ("IMAGE",),
                "filename": ("STRING", {"default": "", "multiline": False, "tooltip": "Connected: exact filename. Unconnected: formatted auto-number prefix. Leave blank to use the last part of path as the prefix."}),
                "extension_select": (["png", "jpg", "webp"], {"default": "png"}),
                "path": ("STRING", {"default": "", "multiline": False, "tooltip": "Supports %date:yyyy-MM-dd%, %width%, %height%, and %Node.parameter%. With no filename, the last part is the auto-number prefix; end with / to keep it as a folder."}),
            },
            "optional": {
                "exif_enabled": ("BOOLEAN", {"default": True}),
                "positive": ("STRING", {"default": "", "multiline": True}),
                "negative": ("STRING", {"default": "", "multiline": True}),
                "extension": ("STRING", {"forceInput": True}),
                "mask": ("MASK",),
                "job": ("EASY_IMAGE_JOB",),
            },
            "hidden": {
                "prompt": "PROMPT",
                "extra_pnginfo": "EXTRA_PNGINFO",
                "unique_id": "UNIQUE_ID",
            },
        }

    RETURN_TYPES = ()
    FUNCTION = "save_image"
    OUTPUT_NODE = True
    CATEGORY = CATEGORY

    def save_image(
        self,
        images: torch.Tensor,
        filename: str,
        extension_select: str,
        path: str,
        exif_enabled: bool = True,
        positive: str = "",
        negative: str = "",
        extension: str | None = None,
        mask: torch.Tensor | None = None,
        job: dict | None = None,
        prompt=None,
        extra_pnginfo=None,
        unique_id=None,
    ):
        if images.ndim != 4 or images.shape[0] != 1:
            raise RuntimeError("Easy Save Image expects exactly one image per execution.")
        if mask is not None and mask.ndim >= 3 and mask.shape[0] > 1:
            mask = mask[:1]

        image_width, image_height = int(images.shape[2]), int(images.shape[1])
        formatted_path = _expand_filename_format(path, image_width, image_height, prompt, extra_pnginfo)
        output_folder = _clean_optional_output_folder(formatted_path)
        linked_filename = _is_linked_prompt_input(prompt, unique_id, "filename")
        if not linked_filename:
            filename_prefix = _expand_filename_format(filename, image_width, image_height, prompt, extra_pnginfo)
            if not filename_prefix.strip() and output_folder and not formatted_path.strip().replace("\\", "/").endswith("/"):
                prefix_path = PurePosixPath(output_folder)
                filename_prefix = prefix_path.name
                output_folder = prefix_path.parent.as_posix() if str(prefix_path.parent) != "." else ""

        output_base = (self.output_dir / output_folder).resolve()
        if not output_base.is_relative_to(self.output_dir):
            raise RuntimeError(f"Output path escapes the ComfyUI output directory: {output_folder}")

        save_extension = extension or extension_select
        if linked_filename:
            clean_filename = _replace_path_extension(filename, save_extension)
        else:
            clean_filename = _auto_increment_relative_path(
                filename_prefix,
                save_extension,
                output_base,
            )

        relative_output = f"{output_folder}/{clean_filename}" if output_folder else clean_filename
        output_path = (self.output_dir / relative_output).resolve()
        if not output_path.is_relative_to(self.output_dir):
            raise RuntimeError(f"Output path escapes the ComfyUI output directory: {relative_output}")

        pil_image = _image_to_pil(images[0], mask)
        parameters = _format_a1111_parameters(positive, negative)
        _save_pil_image(
            pil_image,
            output_path,
            prompt=prompt,
            extra_pnginfo=extra_pnginfo,
            parameters=parameters,
            metadata_enabled=exif_enabled,
        )

        subfolder = output_path.parent.relative_to(self.output_dir).as_posix()
        if subfolder == ".":
            subfolder = ""
        result = {
            "filename": output_path.name,
            "subfolder": subfolder,
            "type": "output",
        }

        if job:
            _requeue_next(job)

        return {"ui": {"images": [result]}}
