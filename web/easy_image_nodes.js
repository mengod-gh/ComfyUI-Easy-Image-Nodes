import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const IMAGE_EXTENSIONS = new Set([".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"]);
const PROMPT_EXTENSIONS = new Set([".txt"]);
const IMAGE_FOLDER = "EasyImageNodes_LoadImagesFromFolder";
const PROMPT_FOLDER = "EasyImageNodes_LoadPromptsFromFolder";
const PROMPT_FILE = "EasyImageNodes_LoadPrompt";
const RANGE_LOADERS = new Set([IMAGE_FOLDER, PROMPT_FOLDER, PROMPT_FILE]);
const FOLDER_INPUT_RENAMES = new Map([
  [IMAGE_FOLDER, { max_images: "max_runs" }],
  [PROMPT_FOLDER, { max_texts: "max_runs", base_prompt: "prior_prompt" }],
]);

function chainCallback(object, property, callback) {
  if (!object) {
    return;
  }
  const original = object[property];
  object[property] = function (...args) {
    const result = original?.apply(this, args);
    callback.apply(this, args);
    return result;
  };
}

function getWidget(node, name) {
  return node.widgets?.find((widget) => widget.name === name);
}

function setWidgetValue(widget, value) {
  if (!widget) {
    return;
  }
  if (widget.options?.values && !widget.options.values.includes(value)) {
    widget.options.values.push(value);
  }
  widget.value = value;
  widget.callback?.(value);
}

function extensionOf(name) {
  const index = name.lastIndexOf(".");
  return index >= 0 ? name.slice(index).toLowerCase() : "";
}

function normalizeSubfolder(value) {
  return value.replaceAll("\\", "/").replace(/^\/+/, "");
}

function responsePath(data) {
  const subfolder = normalizeSubfolder(data.subfolder || "").replace(/\/+$/, "");
  return subfolder ? `${subfolder}/${data.name}` : data.name;
}

function splitRelativePath(value) {
  const relativePath = normalizeSubfolder(String(value || "").trim());
  if (!relativePath) {
    return null;
  }
  const slash = relativePath.lastIndexOf("/");
  if (slash < 0) {
    return { filename: relativePath, subfolder: "" };
  }
  return {
    filename: relativePath.slice(slash + 1),
    subfolder: relativePath.slice(0, slash),
  };
}

function buildInputViewUrl(relativePath) {
  const parts = splitRelativePath(relativePath);
  if (!parts?.filename) {
    return "";
  }
  const params = new URLSearchParams({
    filename: parts.filename,
    type: "input",
    preview: "webp;90",
    timestamp: Date.now().toString(),
  });
  if (parts.subfolder) {
    params.set("subfolder", parts.subfolder);
  }
  return api.apiURL(`/view?${params}`);
}

async function uploadInputFile(file, { subfolder = "", overwrite = true } = {}) {
  const body = new FormData();
  body.append("image", new File([file], file.name, { type: file.type, lastModified: file.lastModified }));
  body.append("type", "input");
  body.append("overwrite", String(overwrite));
  if (subfolder) {
    body.append("subfolder", normalizeSubfolder(subfolder));
  }

  const response = await api.fetchApi("/upload/image", {
    method: "POST",
    body,
  });
  if (!response.ok) {
    throw new Error(`${response.status} ${response.statusText}`);
  }
  return await response.json();
}

function addButton(node, label, callback) {
  const button = node.addWidget("button", label, null, callback);
  button.options = button.options || {};
  button.options.serialize = false;
  return button;
}

function addImagePreview(node, name, options = {}) {
  const container = document.createElement("div");
  container.style.display = "flex";
  container.style.flexDirection = "column";
  container.style.width = "100%";
  container.style.height = "100%";
  container.style.overflow = "hidden";
  container.style.borderRadius = "4px";

  const img = document.createElement("img");
  img.style.display = "none";
  img.style.width = "100%";
  img.style.height = "0";
  img.style.minHeight = "0";
  // A 0% flex basis falls back to the image's intrinsic height in ComfyUI's widget grid.
  img.style.flex = "1 1 0px";
  img.style.objectFit = "contain";
  img.draggable = false;
  container.appendChild(img);

  const resolution = document.createElement("div");
  resolution.style.textAlign = "center";
  resolution.style.fontSize = "12px";
  resolution.style.lineHeight = "20px";
  resolution.style.flex = "0 0 20px";
  resolution.style.color = "var(--descrip-text, #aaa)";
  container.appendChild(resolution);

  const previewWidget = node.addDOMWidget(name, "preview", container, {
    serialize: false,
    hideOnZoom: false,
    getMinHeight: () => 100,
    ...options,
  });
  previewWidget.serialize = false;

  function updatePreview(url) {
    resolution.textContent = "";
    if (!url) {
      img.removeAttribute("src");
      img.style.display = "none";
      node.graph?.setDirtyCanvas(true, true);
      return;
    }
    img.style.display = "block";
    img.src = url;
  }

  img.onload = () => {
    resolution.textContent = `${img.naturalWidth}x${img.naturalHeight}`;
    node.graph?.setDirtyCanvas(true, true);
  };
  img.onerror = () => {
    resolution.textContent = "";
    img.removeAttribute("src");
    img.style.display = "none";
    node.graph?.setDirtyCanvas(true, true);
  };

  return updatePreview;
}

function addInputImagePreview(node, imageWidget) {
  const updatePreview = addImagePreview(node, "easy_image_preview", {
    getValue() {
      return imageWidget.value;
    },
    setValue(value) {
      updatePreview(buildInputViewUrl(value));
    },
  });
  chainCallback(imageWidget, "callback", function (value) {
    updatePreview(buildInputViewUrl(value));
  });
  chainCallback(node, "onConfigure", function () {
    updatePreview(buildInputViewUrl(imageWidget.value));
  });
  updatePreview(buildInputViewUrl(imageWidget.value));
}

function savePromptSize(width) {
  // Match the Nodes 2.0 textarea's 24px label, two lines at 1.5em and 8px padding.
  const fontSize = app.extensionManager.setting.get("Comfy.TextareaWidget.FontSize") ?? 10;
  return [width, 32 + 3 * fontSize];
}

function addOutputImagePreview(node) {
  for (const name of ["positive", "negative"]) {
    const widget = getWidget(node, name);
    if (globalThis.LiteGraph?.vueNodesMode) {
      // Growable rows make Nodes 2.0 add the preview height again on first output.
      widget.computeSize = savePromptSize;
    } else {
      widget.options.getMaxHeight = () => 80;
    }
  }

  // Nodes 2.0 renders saved images itself. Only the classic canvas needs our preview.
  const widgetName = "$$canvas-image-preview";
  const updatePreview = addImagePreview(node, widgetName, {
    surfaces: { canvas: "shown", vueNode: "never", panel: "never" },
  });
  getWidget(node, widgetName).element.addEventListener("contextmenu", (event) => {
    event.preventDefault();
    event.stopPropagation();
    app.canvas.adjustMouseEvent(event);
    app.canvas.processContextMenu(node, event);
  });
  let currentImage;
  chainCallback(node, "onDrawBackground", function () {
    const image = this.imgs?.[this.imageIndex ?? 0];
    if (image === currentImage) {
      return;
    }
    currentImage = image;
    if (image) {
      this.imageIndex ??= 0;
    }
    updatePreview(image?.src || "");
  });
}

function addSingleFileUpload(node, type) {
  const isPrompt = type === PROMPT_FILE;
  const widget = getWidget(node, isPrompt ? "file" : "image");
  if (!widget) {
    return;
  }

  const extensions = isPrompt ? PROMPT_EXTENSIONS : IMAGE_EXTENSIONS;
  const label = isPrompt ? "TXT file" : "image";
  const fileInput = document.createElement("input");
  fileInput.type = "file";
  fileInput.accept = [...extensions].join(",");
  fileInput.style.display = "none";
  document.body.appendChild(fileInput);

  chainCallback(node, "onRemoved", () => fileInput.remove());
  addButton(node, `choose ${label} to upload`, () => {
    fileInput.value = "";
    fileInput.click();
  });

  fileInput.onchange = async () => {
    const file = fileInput.files?.[0];
    if (!file) {
      return;
    }
    if (!extensions.has(extensionOf(file.name))) {
      alert(`Unsupported ${label}: ${file.name}`);
      return;
    }
    try {
      node.progress = 0.25;
      const count = isPrompt ? (await file.text()).split(/[\r\n]+/).filter((line) => line.trim()).length : null;
      const data = await uploadInputFile(file, { overwrite: !isPrompt });
      node.progress = 1;
      const path = responsePath(data);
      if (isPrompt) node.properties.easy_prompt_upload = { path, count };
      setWidgetValue(widget, path);
      node.graph?.setDirtyCanvas(true, true);
      if (!isPrompt) {
        // The thumbnail picker caches input files separately from the combo values.
        api.dispatchCustomEvent("assets.seed.completed", { phase: "full" });
      }
    } catch (error) {
      alert(`${label} upload failed: ${error}`);
    } finally {
      node.progress = undefined;
    }
  };

  if (isPrompt) return;
  addInputImagePreview(node, widget);

  // ComfyUI's thumbnail picker only lists files at the root of input.
  chainCallback(node, "getExtraMenuOptions", function (_, options) {
    const paths = widget.options.values.filter((path) => path.includes("/"));
    if (!paths.length) return;
    options.unshift({
      content: "Input subfolders",
      submenu: {
        options: paths.map((path) => ({ title: path, callback: () => setWidgetValue(widget, path) })),
      },
    });
  });
}

function addFolderUpload(node, isPromptFolder) {
  const folderWidget = getWidget(node, "folder");
  if (!folderWidget) {
    return;
  }

  const fileInput = document.createElement("input");
  fileInput.type = "file";
  const supportsFolderUpload = "webkitdirectory" in fileInput;
  fileInput.webkitdirectory = true;
  fileInput.multiple = true;
  fileInput.style.display = "none";
  document.body.appendChild(fileInput);

  chainCallback(node, "onRemoved", () => fileInput.remove());
  addButton(node, "choose folder to upload", () => {
    if (!supportsFolderUpload) {
      alert("This browser does not support folder uploads. Enter a folder path on the ComfyUI server, or use a browser with folder upload support.");
      return;
    }
    fileInput.value = "";
    fileInput.click();
  });

  fileInput.onchange = async () => {
    const extensions = isPromptFolder ? PROMPT_EXTENSIONS : IMAGE_EXTENSIONS;
    const files = [...(fileInput.files || [])].filter((file) => extensions.has(extensionOf(file.name)));
    if (files.length === 0) {
      alert(`No supported files (${[...extensions].join(", ")}) found in the selected folder.`);
      return;
    }

    const firstPath = files[0].webkitRelativePath || files[0].name;
    const topFolder = firstPath.includes("/") ? firstPath.split("/")[0] : "";
    if (!topFolder) {
      alert("The selected folder path could not be read by the browser.");
      return;
    }

    try {
      let uploaded = 0;
      for (const file of files) {
        const relativePath = file.webkitRelativePath || file.name;
        const slash = relativePath.lastIndexOf("/");
        const subfolder = slash >= 0 ? relativePath.slice(0, slash + 1) : topFolder + "/";
        await uploadInputFile(file, { subfolder });
        uploaded += 1;
        node.progress = uploaded / files.length;
      }
      node.properties.easy_folder_upload = { path: topFolder, count: uploaded };
      setWidgetValue(folderWidget, topFolder);
      node.graph?.setDirtyCanvas(true, true);
    } catch (error) {
      alert(`Folder upload failed: ${error}`);
    } finally {
      node.progress = undefined;
    }
  };
}

function addRangeControls(node, type) {
  const byLine = type === PROMPT_FILE;
  const source = byLine ? "file" : "folder";
  const runLabel = "Run Index Range";
  const counter = document.createElement("div");
  counter.textContent = "Ready";
  counter.setAttribute("role", "status");
  Object.assign(counter.style, {
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    color: "var(--input-text, #ddd)",
    fontSize: "12px",
    fontVariantNumeric: "tabular-nums",
    borderRadius: "4px",
    whiteSpace: "nowrap",
  });
  node.addDOMWidget("folder_progress", "custom", counter, {
    serialize: false,
    hideOnZoom: false,
    getMinHeight: () => 44,
    getMaxHeight: () => 44,
  });
  let active = null;

  function display(status, progress) {
    let label = status;
    if (progress) {
      label += `  ${progress.current} / ${progress.total}`;
      if (byLine || progress.total !== progress.files) {
        label += `  ·  ${byLine ? "Line" : "File"} ${progress.file} / ${progress.files}`;
      }
    }
    counter.textContent = label;
    const percent = progress ? (100 * progress.current) / progress.total : 0;
    counter.style.background = `linear-gradient(to right, #398bd24d ${percent}%, transparent ${percent}%)`;
    node.graph?.setDirtyCanvas(true, true);
  }

  const sourceWidget = getWidget(node, source);
  const unit = byLine ? "prompt" : type === PROMPT_FOLDER ? "txt file" : "image file";
  function showUploadCount() {
    if (active) return;
    const upload = byLine ? node.properties.easy_prompt_upload : node.properties.easy_folder_upload;
    if (!upload || upload.path !== sourceWidget?.value) {
      display("Ready");
      return;
    }
    const { count } = upload;
    display(`${count.toLocaleString("en-US")} ${unit}${count === 1 ? "" : "s"}`);
  }
  chainCallback(sourceWidget, "callback", showUploadCount);
  chainCallback(node, "onConfigure", showUploadCount);

  function finish(status) {
    active.controller.abort();
    button.label = runLabel;
    display(status, active.progress ?? active.pending);
    active = null;
  }

  const button = addButton(node, runLabel, async () => {
    if (active) {
      finish("Stopped");
      return;
    }

    const run = { controller: new AbortController() };
    const { signal } = run.controller;
    active = run;
    button.label = "Stop After Current";
    display("Queued");

    function failed(error) {
      if (signal.aborted) return;
      finish("Failed");
      alert(`${runLabel}\n${error.message || error}`);
    }

    try {
      const prompt = await app.graphToPrompt();
      if (signal.aborted) return;
      const id = String(node.id);
      const loader = prompt.output[id];
      const connected = node.outputs.some((output, index) => output.type !== "EASY_IMAGE_JOB" && node.isOutputConnected(index));
      if (loader?.class_type !== (node.comfyClass || node.type) || !connected) {
        throw new Error("Connect a loader output to an active workflow.");
      }
      if (!loader.inputs[source]) throw new Error(`Choose a ${source} first.`);

      // Only the clicked loader drives this run, even if another loader has job wired.
      for (const item of Object.values(prompt.output)) {
        if (RANGE_LOADERS.has(item.class_type)) item.inputs.auto_requeue = false;
      }
      function enqueue() {
        // Images use absolute indices, prompts count from start_index.
        const previous = run.progress;
        loader.inputs.current_index = (type === IMAGE_FOLDER ? previous?.file : previous?.current) ?? 0;
        if (previous) {
          // The next item can fail to load before its progress event arrives.
          run.pending = { ...previous, current: previous.current + 1, file: previous.file + 1 };
          run.progress = null;
          display("Queued", run.pending);
        }
        run.request = api.queuePrompt(0, prompt).catch(failed);
      }

      async function onExecution({ type, detail }) {
        // A fast workflow can emit events before the queue request returns its ID.
        const request = run.request;
        const queued = await request;
        if (signal.aborted || request !== run.request || queued?.prompt_id !== detail?.prompt_id) return;
        if (type === "executed") {
          if (String(detail.node) !== id) return;
          run.progress = detail.output?.easy_folder_progress?.[0];
          display("Running", run.progress);
          return;
        }
        if (type !== "execution_success") {
          finish(type === "execution_interrupted" ? "Stopped" : "Failed");
        } else if (run.progress?.current !== (run.pending?.current ?? 1)) {
          failed(new Error("The loader did not run. Check its output connection."));
        } else if (run.progress.current < run.progress.total) {
          enqueue();
        } else {
          finish("Done");
        }
      }

      for (const type of ["executed", "execution_success", "execution_error", "execution_interrupted"]) {
        api.addEventListener(type, onExecution, { signal });
      }
      api.addEventListener("reconnecting", () => finish("Disconnected"), { signal });
      enqueue();
    } catch (error) {
      failed(error);
    }
  });

  let loaderPromptId;
  let rangeRun = false;
  function onLoaderOutput({ detail }) {
    const graph = node.graph;
    if (!graph || detail.workflow_id !== graph.id || !detail.prompt_id) return;
    if (String(detail.node) === String(node.id)) {
      const progress = detail.output?.easy_folder_progress?.[0];
      if (!progress) return;
      loaderPromptId = detail.prompt_id;
      // Direct submissions and server requeues skip app.queuePrompt's workflow tracking.
      rangeRun = Boolean(active) || progress.current > 1;
      if (!active) display("Position", progress);
      return;
    }

    if (detail.prompt_id !== loaderPromptId) return;
    // Compare Images returns each side separately. Fast previews can also precede normal Run tracking.
    const { images, a_images, b_images, text } = detail.output ?? {};
    const hasComparison = a_images?.length || b_images?.length;
    if (!hasComparison && !(rangeRun && images?.length) && !(byLine && text?.length)) return;
    const outputId = detail.display_node ?? detail.node;
    if (graph === app.rootGraph) {
      app.nodeOutputs[outputId] = detail.output;
      graph.setDirtyCanvas(true, true);
    } else {
      // ComfyUI restores a background tab's outputs from its change tracker.
      const owner = app.extensionManager.workflow.openWorkflows.find((workflow) => workflow.graph === graph);
      if (owner?.changeTracker) {
        owner.changeTracker.nodeOutputs ??= {};
        owner.changeTracker.nodeOutputs[outputId] = detail.output;
      }
    }
  }

  chainCallback(node, "onAdded", () => api.addEventListener("executed", onLoaderOutput));
  chainCallback(node, "onRemoved", () => {
    api.removeEventListener("executed", onLoaderOutput);
    if (active) finish("Stopped");
  });
}

function isEasySaveImageNode(node) {
  return (node?.comfyClass || node?.type) === "EasyImageNodes_SaveImage";
}

function migrateFolderInputs(type, valueMaps, slots) {
  const renames = FOLDER_INPUT_RENAMES.get(type);
  if (!renames) return;
  for (const [oldName, newName] of Object.entries(renames)) {
    for (const values of valueMaps) {
      if (!values || !Object.hasOwn(values, oldName)) continue;
      values[newName] ??= values[oldName];
      delete values[oldName];
    }
    const slot = slots?.find((input) => input.name === oldName);
    if (slot) {
      slot.name = newName;
      if (slot.widget) slot.widget.name = newName;
    }
  }
}

function migrateFolderOutputs(node) {
  if ((node?.comfyClass || node?.type) !== IMAGE_FOLDER) {
    return;
  }
  const stemIndex = node.outputs?.findIndex((output) => output.name === "stem") ?? -1;
  if (stemIndex >= 0) {
    const filenameIndex = node.outputs.findIndex((output) => output.name === "filename");
    const stem = node.outputs[stemIndex];
    for (const linkId of [...(stem.links || [])]) {
      const link = node.graph.links[linkId];
      if (link) {
        node.connect(filenameIndex, node.graph.getNodeById(link.target_id), link.target_slot);
      }
    }
    node.removeOutput(stemIndex);
  }
  for (let index = (node.outputs?.length || 0) - 1; index >= 0; index -= 1) {
    if (["index", "total"].includes(node.outputs[index].name)) {
      node.removeOutput(index);
    }
  }
}

function migrateSaveImageSlots(node) {
  if (!isEasySaveImageNode(node)) {
    return;
  }
  const pathEnabledIndex = node.inputs?.findIndex((input) => input.name === "path_enabled") ?? -1;
  if (pathEnabledIndex >= 0) {
    node.removeInput(pathEnabledIndex);
  }
  for (let index = (node.outputs?.length || 0) - 1; index >= 0; index -= 1) {
    if (typeof node.removeOutput === "function") {
      node.removeOutput(index);
    } else {
      node.outputs.splice(index, 1);
    }
  }
  node.graph?.setDirtyCanvas(true, true);
}

app.registerExtension({
  name: "ComfyUI.EasyImageNodes.Uploads",
  setup() {
    // Match the native Nodes 2.0 preview (220px plus its 8px top margin).
    const style = document.createElement("style");
    style.textContent = `
      [data-node-type="EasyImageNodes_SaveImage"] [data-part="node-body"]:not(:has(> [data-media-region]))::after {
        content: "";
        flex: 0 0 228px;
      }
    `;
    document.head.appendChild(style);

    // API JSON imports skip beforeConfigureGraph and discard unknown widget names.
    const loadApiJson = app.loadApiJson;
    app.loadApiJson = function (prompt, ...args) {
      for (const node of Object.values(prompt)) {
        migrateFolderInputs(node?.class_type, [node?.inputs]);
      }
      return loadApiJson.call(this, prompt, ...args);
    };
  },
  beforeConfigureGraph(workflow) {
    // Restore named values and links before LiteGraph matches inputs to slots.
    for (const graph of [workflow, ...(workflow.definitions?.subgraphs ?? [])]) {
      for (const node of graph.nodes ?? []) {
        migrateFolderInputs(node.type, [node.widgets_values_named, node.widgets_values], node.inputs);
      }
    }
  },
  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData?.name === "EasyImageNodes_LoadImage") {
      // Enable the native image picker after ComfyUI's upload hook so we keep our own button and preview.
      const image = nodeData.input.required.image;
      image[1] = { ...image[1], image_upload: true };
      chainCallback(nodeType.prototype, "onNodeCreated", function () {
        addSingleFileUpload(this, nodeData.name);
      });
    }

    if (RANGE_LOADERS.has(nodeData?.name)) {
      const type = nodeData.name;
      chainCallback(nodeType.prototype, "onNodeCreated", function () {
        if (type !== IMAGE_FOLDER) {
          // Bypass prefers the STRING at slot 0, which otherwise belongs to the path widget.
          const index = this.findInputSlot("prior_prompt");
          if (index > 0) this.inputs.unshift(...this.inputs.splice(index, 1));
        }
        const currentIndexWidget = getWidget(this, "current_index");
        if (currentIndexWidget) {
          currentIndexWidget.hidden = true;
          currentIndexWidget.type = "converted-widget";
          currentIndexWidget.computeSize = () => [0, -4];
        }
        if (type === PROMPT_FILE) {
          addSingleFileUpload(this, type);
        } else {
          addFolderUpload(this, type === PROMPT_FOLDER);
        }
        addRangeControls(this, type);
      });
    }

    if (nodeData?.name === "EasyImageNodes_SaveImage") {
      chainCallback(nodeType.prototype, "onNodeCreated", function () {
        migrateSaveImageSlots(this);
        addOutputImagePreview(this);
      });
      const configure = nodeType.prototype.configure;
      nodeType.prototype.configure = function (info, ...args) {
        if (Array.isArray(info.widgets_values) && typeof info.widgets_values[2] === "boolean") {
          const widgetsValues = [...info.widgets_values];
          widgetsValues.splice(2, 1);
          info = { ...info, widgets_values: widgetsValues };
        }
        const result = configure?.call(this, info, ...args);
        migrateSaveImageSlots(this);
        return result;
      };
    }
  },
  loadedGraphNode(node) {
    migrateFolderOutputs(node);
    migrateSaveImageSlots(node);
  },
});
