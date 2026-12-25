from server import PromptServer

from .nodes import (
    EasyImageNodesLoadImage,
    EasyImageNodesLoadImagesFromFolder,
    EasyImageNodesLoadPromptsFromFolder,
    EasyImageNodesSaveImage,
)

NODE_CLASS_MAPPINGS = {
    "EasyImageNodes_LoadImage": EasyImageNodesLoadImage,
    "EasyImageNodes_LoadImagesFromFolder": EasyImageNodesLoadImagesFromFolder,
    "EasyImageNodes_LoadPromptsFromFolder": EasyImageNodesLoadPromptsFromFolder,
    "EasyImageNodes_SaveImage": EasyImageNodesSaveImage,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "EasyImageNodes_LoadImage": "Easy Load Image",
    "EasyImageNodes_LoadImagesFromFolder": "Easy Load Images From Folder",
    "EasyImageNodes_LoadPromptsFromFolder": "Easy Load Prompts From Folder",
    "EasyImageNodes_SaveImage": "Easy Save Image",
}

WEB_DIRECTORY = "./web"

_LEGACY_FOLDER_LIMITS = {
    "EasyImageNodes_LoadImagesFromFolder": "max_images",
    "EasyImageNodes_LoadPromptsFromFolder": "max_texts",
}


def _migrate_folder_limits(request):
    # API prompts store inputs by name and bypass the canvas widget migration.
    for node in request.get("prompt", {}).values():
        old_name = _LEGACY_FOLDER_LIMITS.get(node.get("class_type"))
        inputs = node.get("inputs", {})
        if old_name and old_name in inputs:
            inputs.setdefault("max_runs", inputs.pop(old_name))
    return request


if hasattr(PromptServer, "instance"):
    PromptServer.instance.add_on_prompt_handler(_migrate_folder_limits)


__all__ = [
    "NODE_CLASS_MAPPINGS",
    "NODE_DISPLAY_NAME_MAPPINGS",
    "WEB_DIRECTORY",
]
