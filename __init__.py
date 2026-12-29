from server import PromptServer

from .nodes import (
    EasyImageNodesLoadImage,
    EasyImageNodesLoadImagesFromFolder,
    EasyImageNodesLoadPrompt,
    EasyImageNodesLoadPromptsFromFolder,
    EasyImageNodesSaveImage,
)

NODE_CLASS_MAPPINGS = {
    "EasyImageNodes_LoadImage": EasyImageNodesLoadImage,
    "EasyImageNodes_LoadImagesFromFolder": EasyImageNodesLoadImagesFromFolder,
    "EasyImageNodes_LoadPrompt": EasyImageNodesLoadPrompt,
    "EasyImageNodes_LoadPromptsFromFolder": EasyImageNodesLoadPromptsFromFolder,
    "EasyImageNodes_SaveImage": EasyImageNodesSaveImage,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "EasyImageNodes_LoadImage": "Easy Load Image",
    "EasyImageNodes_LoadImagesFromFolder": "Easy Load Images From Folder",
    "EasyImageNodes_LoadPrompt": "Easy Load Prompt",
    "EasyImageNodes_LoadPromptsFromFolder": "Easy Load Prompts From Folder",
    "EasyImageNodes_SaveImage": "Easy Save Image",
}

WEB_DIRECTORY = "./web"

_FOLDER_INPUT_RENAMES = {
    "EasyImageNodes_LoadImagesFromFolder": {"max_images": "max_runs"},
    "EasyImageNodes_LoadPromptsFromFolder": {"max_texts": "max_runs", "base_prompt": "prior_prompt"},
}


def _migrate_folder_inputs(request):
    # API prompts store inputs by name and bypass the canvas widget migration.
    for node in request.get("prompt", {}).values():
        renames = _FOLDER_INPUT_RENAMES.get(node.get("class_type"))
        if not renames:
            continue
        inputs = node.get("inputs", {})
        for old_name, new_name in renames.items():
            if old_name in inputs:
                inputs.setdefault(new_name, inputs.pop(old_name))
    return request


if hasattr(PromptServer, "instance"):
    PromptServer.instance.add_on_prompt_handler(_migrate_folder_inputs)


__all__ = [
    "NODE_CLASS_MAPPINGS",
    "NODE_DISPLAY_NAME_MAPPINGS",
    "WEB_DIRECTORY",
]
