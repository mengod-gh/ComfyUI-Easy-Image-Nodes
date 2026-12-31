# ComfyUI Easy Image Nodes

Languages: [English](#english) | [한국어](#한국어)

## English

### Features

- Upload a single image and use it in your workflow along with its transparency mask, filename, and extension.
- Upload a folder to load images in sequence from that folder and all its subfolders. Each image comes with its transparency mask, filename, and extension.
- Upload a folder containing one or more TXT files and choose how many to process. The workflow runs automatically once per file.
- Click `Run Index Range` to run the workflow once per image or TXT file and track progress on the node.
- Include metadata such as positive and negative prompts in saved images.

### Installation

Open a terminal in your ComfyUI `custom_nodes` directory:

```bash
cd /path/to/ComfyUI/custom_nodes
git clone https://github.com/mengod-gh/ComfyUI-Easy-Image-Nodes.git
```

Restart ComfyUI after installation.  
These nodes were tested with ComfyUI Portable.

### Node: Easy Load Image

- Loads a single image.
  - ComfyUI Portable automatically copies the uploaded image to its `input` folder.

#### Inputs

| Name | Description |
| --- | --- |
| `image` | Use `choose image to upload` to upload and select an image. Uploaded images are automatically copied to the `input` folder. |

#### Outputs

| Name | Description |
| --- | --- |
| `IMAGE` | The uploaded image. |
| `MASK` | Transparency information from the image. |
| `filename` | Filename without the extension, for example `sample`. |
| `extension` | File extension including the dot, for example `.png`. |

### Node: Easy Load Images From Folder

- Loads images in order from a folder and its subfolders.

#### Inputs

| Name | Description |
| --- | --- |
| `folder` | Enter the absolute path to the image folder (for example, `/home/user/Pictures/`) or a path relative to ComfyUI's `input` folder. You can also click `choose folder to upload` to select a folder. |
| `sort_order` | Sort images by their paths relative to the selected folder, including subfolder names, in `ascending` (default) or `descending` order. |
| `auto_requeue` | Off by default. To process multiple images with ComfyUI's Run button (Ctrl+Enter), enable this option and connect `job` to Easy Save Image. Each successful save queues the next image. To run without a `job` connection, use `Run Index Range`. |
| `start_index` | Sets the index of the first image to process. Defaults to `0`. |
| `max_runs` | Sets how many times to run the workflow starting at `start_index`. The default `0` processes all remaining images. |

#### Outputs

| Name | Description |
| --- | --- |
| `IMAGE` | The uploaded image. |
| `MASK` | Transparency information from the image. |
| `filename` | Filename without the extension, for example `sample`. |
| `extension` | Lowercase file extension including the dot, for example `.png`. |
| `relative_path` | Path relative to the uploaded folder. The selected top-level folder name is omitted, and subfolders are preserved when saving under `output`. |
| `job` | Internal job data used by Easy Save Image for `auto_requeue`. |

Click `Run Index Range` on the node to run the workflow once per image. You can leave `job` disconnected and `auto_requeue` off. (Keep the browser tab open while the workflow runs!) Each successful run queues the next image. Click `Stop After Current` to finish the current image without starting the next one.

Leave both `start_index` and `max_runs` at `0` to process the entire folder. If the folder contains 10 images, setting `start_index=2` and `max_runs=3` processes images 3 through 5. The counter on the node's progress bar starts at `Running 1 / 3 · File 3 / 10` and ends at `Done 3 / 3 · File 5 / 10`.

Connect `relative_path` to Easy Save Image's `filename` input to preserve the uploaded folder's structure under `output`. If you specify a `path` in Easy Save Image, the same structure is saved under `output/<specified path>/`.

### Node: Easy Load Prompt

Write one prompt per line in a single TXT file. The node skips blank lines and lines containing only spaces or tabs. If you want to start each prompt with the same text, connect it to `prior_prompt`. Connect the `prompt` output to another prompt node to append more text, or connect it directly to a text encoder.

Click `choose TXT file to upload` to copy the TXT file directly to ComfyUI's `input` folder. The node displays the number of prompts in the file. To load the file without copying it to the `input` folder, enter its absolute path in `file`.

Click `Run Index Range` on the node to run the workflow once per prompt. You can leave `job` disconnected and `auto_requeue` off. (Keep the browser tab open while the workflow runs!) Click `Stop After Current` to finish the current prompt without starting the next one.

| Input | Description |
| --- | --- |
| `prior_prompt` | Adds the same text before each prompt, separated by a comma and a space. Leave this input disconnected to use only the text from each line. |
| `file` | Enter an absolute path such as `/home/user/Downloads/prompts.txt` or a path relative to ComfyUI's `input` folder, such as `prompts.txt`. |
| `sort_order` | Read from top to bottom with `ascending` (default) or from bottom to top with `descending`. |
| `append_comma` | Off by default. When enabled, ends the combined prompt with a comma and a single space (`, `). Turning it off leaves any comma already at the end of the line in place. |
| `auto_requeue` | Applies only to ComfyUI's Run button (Ctrl+Enter). With this option enabled (the default) and the `job` output connected to Easy Save Image's `job` input, each successful save queues the next prompt. Otherwise, only the first prompt in the selected range runs. |
| `start_index` | Sets the starting position in the selected order, skipping blank lines. The default `0` selects the first prompt. |
| `max_runs` | Maximum number of workflow runs from `start_index`. The default `0` processes all remaining prompts. |

If the file contains 10 prompts, setting `start_index=2` and `max_runs=3` processes prompts 3 through 5 in the selected order. The counter starts at `Running 1 / 3 · Line 3 / 10` and ends at `Done 3 / 3 · Line 5 / 10`.

### Node: Easy Load Prompts From Folder

If you want to start each prompt with the same text, connect it to `prior_prompt`. Connect the `prompt` output to another prompt node to append more text, or connect it directly to a text encoder.

Click `Run Index Range` on the node to run the workflow once per TXT file. You can leave `job` disconnected and `auto_requeue` off. (Keep the browser tab open while the workflow runs!) Each successful run queues the contents of the next TXT file. Click `Stop After Current` to finish the current file without starting the next one.

| Input | Description |
| --- | --- |
| `prior_prompt` | Adds the supplied text before the contents of each TXT file. Leave this input disconnected to use only the file contents. |
| `folder` | Enter the absolute path to the folder containing the TXT files (for example, `/home/user/Prompts/`) or a path relative to ComfyUI's `input` folder. You can also click `choose folder to upload` to select a folder. |
| `sort_order` | Sort by relative path in `ascending` (default) or `descending` order. Use names like `01.txt`, `02.txt`, and `10.txt` for numeric order. |
| `append_comma` | Off by default. When enabled, adds a comma and a single space (`, `) after the text from each TXT file so you can append more text. |
| `auto_requeue` | Applies only when you use ComfyUI's Run button (Ctrl+Enter). With this option enabled (the default) and `job` connected to Easy Save Image, each successful save queues the next file. If you turn it off or leave `job` disconnected, only the first file in the selected range is processed. |
| `start_index` | Sets the starting position in the sorted list. The default `0` selects the first file. |
| `max_runs` | Maximum number of workflow runs from `start_index`. The default `0` processes all remaining files. |

If the folder contains 10 files, setting `start_index=2` and `max_runs=3` processes files 3 through 5. The counter starts at `Running 1 / 3 · File 3 / 10` and ends at `Done 3 / 3 · File 5 / 10`.

### Node: Easy Save Image

Saves images to the ComfyUI `output` folder.  
ComfyUI expands formatting tokens such as `%width%` in `path`. In `filename`, it expands tokens only when you enter the name directly. Tokens in filenames supplied by another node remain unchanged.

#### Inputs

| Name | Description |
| --- | --- |
| `images` | The image to save. |
| `filename` | When connected, uses the supplied filename and overwrites any file at the same path. If you enter a name directly, the node appends a sequence number starting at `_0001`. |
| `extension_select` | Output format: `png`, `jpg`, or `webp`. |
| `path` | Sets the folder under ComfyUI's `output` directory. If `filename` is unconnected and blank, the last part of `path` becomes the filename prefix unless the path ends in `/`. For example, the first PNG is `sample_0001.png` for `sample` and `sample/0001.png` for `sample/`. |
| `exif_enabled` | Defaults to `True`. Saves metadata as text in PNG files and as EXIF in JPG and WebP files. |
| `positive` | When `exif_enabled` is on, stores the specified positive prompt in the image's metadata. |
| `negative` | When `exif_enabled` is on, stores the specified negative prompt in the image's metadata. |
| `extension` | Optional extension input. Connect the image loader's `extension` output to preserve the original format. Use PNG or WebP to preserve metadata for large workflows. |
| `mask` | Applies the original image's transparency when saving. |
| `job` | Connect the `job` output from Easy Load Images From Folder, Easy Load Prompt, or Easy Load Prompts From Folder and enable `auto_requeue` on that node. |

### License

MIT License. See [LICENSE](LICENSE) for details.

## 한국어

### 주요 기능

- 단일 이미지를 업로드해서 해당 이미지와 투명 배경, 파일 이름, 확장자를 이용할 수 있습니다. 
- 이미지 폴더를 업로드해서 하위 폴더의 이미지까지 순서대로 불러올 수 있습니다. 각 이미지의 투명 배경 정보, 파일 이름, 확장자도 이용할 수 있습니다.
- 1개 이상의 TXT 파일들이 있는 폴더 경로를 업로드해서 원하는 개수만큼 각각 불러와서 한 번씩 워크플로우를 자동으로 실행할 수 있습니다.
- `Run Index Range` 버튼으로 자동으로 이미지나 TXT 파일마다 워크플로우를 한 번씩 실행하고 노드에서 진행 상황을 확인할 수 있습니다.
- 긍정 프롬프트, 부정 프롬프트 등의 메타데이터를 이미지에 저장할 수 있습니다.

### 설치 방법

ComfyUI의 `custom_nodes` 폴더에서 터미널을 엽니다:

```bash
cd /path/to/ComfyUI/custom_nodes
git clone https://github.com/mengod-gh/ComfyUI-Easy-Image-Nodes.git
```

설치 후 ComfyUI를 재시작하세요.  
ComfyUI Portable로 테스트 진행하였습니다.

### 노드: Easy Load Image

- 단일 이미지를 불러옵니다.  
  - 업로드한 이미지는 ComfyUI Portable의 `input` 폴더로 자동으로 복사됩니다.

#### 입력

| 이름 | 의미 |
| --- | --- |
| `image` | `choose image to upload` 버튼으로 이미지를 업로드하고 선택할 수 있습니다. 업로드한 이미지는 `input` 폴더에 자동으로 복사됩니다. |

#### 출력

| 이름 | 의미 |
| --- | --- |
| `IMAGE` | 업로드한 이미지. |
| `MASK` | 투명 배경의 정보가 담겨있습니다. |
| `filename` | 확장자를 제외한 파일명입니다. 예: `sample` |
| `extension` | 점을 포함한 확장자명입니다. 예: `.png` |

### 노드: Easy Load Images From Folder

- 폴더에 있는 모든 이미지를 순서대로 불러옵니다. (하위 폴더 이미지 포함)

#### 입력

| 이름 | 의미 |
| --- | --- |
| `folder` | 이미지들이 있는 폴더의 절대 경로(예: `/home/user/Pictures/`) 또는 ComfyUI input 폴더의 상대 경로를 입력하거나, `choose folder to upload` 버튼으로 경로를 선택합니다. |
| `sort_order` | 선택한 폴더를 기준으로 하위 폴더 이름을 포함한 상대 경로에 따라 이미지를 오름차순(`ascending`, 기본값) 또는 내림차순(`descending`)으로 정렬합니다. |
| `auto_requeue` | 기본값은 꺼짐입니다. ComfyUI 실행 버튼(Ctrl+Enter)으로 반복하려면 이 옵션을 켜고 `job`을 Easy Save Image에 연결하세요. 저장에 성공할 때마다 다음 이미지를 실행합니다. (`job`을 사용하지 않고 반복하려면 `Run Index Range` 버튼을 사용하세요.) |
| `start_index` | 몇 번째 이미지부터 처리하는지 정합니다. 기본값은 `0`입니다. |
| `max_runs` | 설정한 `start_index`부터 워크플로우를 몇 번 반복할지 정합니다. 기본값 `0`이면 마지막 이미지까지 처리합니다. |

#### 출력

| 이름 | 의미 |
| --- | --- |
| `IMAGE` | 업로드한 이미지. |
| `MASK` | 투명 배경의 정보가 담겨있습니다. |
| `filename` | 확장자를 제외한 파일명입니다. 예: `sample` |
| `extension` | 점을 포함한 소문자 확장자입니다. 예: `.png` |
| `relative_path` | 업로드한 폴더의 상대 경로 정보가 들어가 있습니다. 선택한 최상위 폴더명은 제외되고 하위 폴더들은 output 폴더에 그대로 유지되어 저장됩니다. |
| `job` | `auto_requeue`를 위해 Easy Save Image가 사용하는 내부 작업 데이터입니다. |

노드의 `Run Index Range` 버튼을 누르면 `job` 연결이나 `auto_requeue`를 활성화하지 않아도 이미지마다 워크플로우를 한 번씩 실행합니다. (실행하는 동안 브라우저 탭을 닫으면 안 됩니다.) 워크플로우가 성공할 때마다 다음 이미지를 큐에 넣습니다. `Stop After Current`를 누르면 현재 작업은 마치고 다음 이미지부터 실행하지 않습니다.

전체 폴더를 처리하려면 `start_index`와 `max_runs`를 모두 `0`으로 두세요. 이미지 10개 중 `start_index=2`, `max_runs=3`으로 실행하면 3~5번째 이미지를 처리합니다. 노드에 진행 막대와 함께 표시되는 카운터는 `Running 1 / 3 · File 3 / 10`에서 시작해 `Done 3 / 3 · File 5 / 10`으로 끝납니다.

`relative_path`를 Easy Save Image 노드의 `filename`에 연결하면 `output` 폴더 아래에 업로드한 폴더의 하위 폴더 구조가 그대로 유지됩니다. `path`를 지정하면 `output/<지정한 경로>/` 아래에 같은 구조로 저장됩니다.

### 노드: Easy Load Prompt

TXT 파일 하나에 프롬프트를 한 줄에 하나씩 작성하세요. 빈 줄이나 공백 또는 탭만 있는 줄은 건너뜁니다. 또한 원하는 선행(또는 고정) 프롬프트가 있으면 `prior_prompt`에 연결하고 `prompt` 출력을 후행 프롬프트나 텍스트 인코딩 노드에 연결하세요.

`choose TXT file to upload` 버튼으로 파일을 업로드하면 ComfyUI의 `input` 폴더에 파일이 복사되고 노드에 TXT 파일의 프롬프트 개수가 표시됩니다. 파일을 복사하지 않고 바로 불러오려면 `file` 항목에 절대 경로를 입력하세요.

노드의 `Run Index Range` 버튼을 누르면 `job`을 연결하지 않고 `auto_requeue`를 꺼 둬도 프롬프트마다 워크플로우를 한 번씩 실행합니다. (실행하는 동안 브라우저 탭을 닫으면 안 됩니다.) `Stop After Current`를 누르면 현재 프롬프트까지만 실행하고 멈춥니다.

| 입력 | 설명 |
| --- | --- |
| `prior_prompt` | 각 줄 앞에 동일한 선행(또는 고정) 프롬프트를 붙입니다. 두 프롬프트는 쉼표와 공백 한 칸으로 구분합니다. 연결하지 않으면 각 줄의 내용만 사용합니다. |
| `file` | `/home/user/Downloads/prompts.txt`처럼 절대 경로를 입력하거나 `prompts.txt`처럼 ComfyUI의 `input` 폴더 기준 상대 경로를 입력합니다. |
| `sort_order` | `ascending`(기본값)은 위에서 아래로, `descending`은 아래에서 위로 읽습니다. |
| `append_comma` | 기본값은 꺼짐입니다. 켜면 최종 프롬프트 끝에 쉼표와 공백 한 칸(`, `)을 붙입니다. 꺼도 원래 줄 끝에 있던 쉼표는 그대로 남습니다. |
| `auto_requeue` | ComfyUI 실행 버튼(Ctrl+Enter)을 사용할 때만 적용됩니다. 켜진 상태(기본값)에서 `job` 출력을 Easy Save Image의 `job` 입력에 연결하면 저장에 성공할 때마다 다음 프롬프트를 실행합니다. 끄거나 연결하지 않으면 선택 범위의 첫 번째 프롬프트만 처리합니다. |
| `start_index` | 빈 줄을 제외하고 선택한 순서에서 몇 번째 프롬프트부터 실행할지 정합니다. 기본값 `0`은 첫 번째 프롬프트입니다. |
| `max_runs` | `start_index`부터 워크플로우를 실행할 최대 횟수입니다. 기본값 `0`이면 마지막 프롬프트까지 처리합니다. |

프롬프트가 10개인 TXT 파일에서 `start_index=2`, `max_runs=3`으로 실행하면 선택한 순서대로 3~5번째 프롬프트를 처리합니다. 카운터는 `Running 1 / 3 · Line 3 / 10`에서 시작해 `Done 3 / 3 · Line 5 / 10`으로 끝납니다.

### 노드: Easy Load Prompts From Folder

원하는 선행(또는 고정) 프롬프트가 있으면 `prior_prompt`에 연결하고 `prompt` 출력을 후행 프롬프트나 텍스트 인코딩 노드에 연결하세요. 

노드의 `Run Index Range` 버튼을 누르면 `job` 연결이나 `auto_requeue`를 활성화하지 않아도 TXT 파일마다 워크플로우를 한 번씩 실행합니다. (실행하는 동안 브라우저 탭을 닫으면 안 됩니다.) 워크플로우가 성공할 때마다 다음 TXT 파일 내용을 큐에 넣습니다. `Stop After Current`를 누르면 현재 작업은 마치고 다음 파일부터 실행하지 않습니다.

| 입력 | 설명 |
| --- | --- |
| `prior_prompt` | 선행(또는 고정) 프롬프트 내용을 TXT 파일 내용 앞에 붙입니다. 연결하지 않으면 TXT 파일 내용만 사용합니다. |
| `folder` | TXT 파일이 있는 폴더의 절대 경로(예: `/home/user/Prompts/`) 또는 ComfyUI의 `input` 폴더 기준 상대 경로를 입력합니다. `choose folder to upload` 버튼으로 폴더를 선택할 수도 있습니다. |
| `sort_order` | 상대 경로 기준 오름차순(`ascending`, 기본값) 또는 내림차순(`descending`)입니다. 숫자 순서로 실행하려면 `01.txt`, `02.txt`, `10.txt`처럼 자릿수를 맞추세요. |
| `append_comma` | 기본값은 꺼짐입니다. 켜면 TXT 파일 내용 맨 마지막에 쉼표와 공백 한 칸(`, `)을 붙여서 후행 텍스트를 바로 이어 쓸 수 있습니다. |
| `auto_requeue` | ComfyUI 실행 버튼(Ctrl+Enter)으로 사용할 때만 적용됩니다. 켜진 상태(기본값)에서 `job`을 Easy Save Image에 연결하면 저장에 성공할 때마다 다음 파일을 실행합니다. 끄거나 연결하지 않으면 선택 범위의 첫 파일만 처리합니다. |
| `start_index` | 정렬된 목록에서 시작할 위치입니다. 기본값 `0`은 첫 번째 파일입니다. |
| `max_runs` | `start_index`부터 워크플로우를 실행할 최대 횟수입니다. 기본값 `0`이면 마지막 파일까지 처리합니다. |

파일 10개 중 `start_index=2`, `max_runs=3`으로 실행하면 3~5번째 파일을 처리합니다. 카운터는 `Running 1 / 3 · File 3 / 10`에서 시작해 `Done 3 / 3 · File 5 / 10`으로 끝납니다.

### 노드: Easy Save Image

이미지를 ComfyUI `output` 폴더에 저장합니다.  
`path`에서는 `%width%` 같은 ComfyUI 파일명 포맷 토큰을 실제 값으로 바꿉니다. `filename`에서는 직접 입력한 파일명의 토큰만 바꾸고, 다른 노드에서 전달받은 파일명의 토큰은 그대로 둡니다.

#### 입력

| 이름 | 의미 |
| --- | --- |
| `images` | 저장할 이미지입니다. |
| `filename` | 연결하면 전달받은 파일명으로 저장하고 같은 경로에 파일이 있으면 덮어씁니다. 파일명을 직접 입력하면 입력한 이름 뒤에 `_0001`부터 일련번호를 붙입니다. |
| `extension_select` | 출력 포맷입니다: `png`, `jpg`, `webp` |
| `path` | ComfyUI `output` 아래의 저장 폴더를 지정합니다. `filename`을 연결하지 않고 비워 두면 `path`의 마지막 부분을 파일명 접두사로 사용합니다. 끝에 `/`를 붙이면 폴더로 유지합니다. 예를 들어 첫 PNG 파일은 `sample`을 입력하면 `sample_0001.png`로, `sample/`을 입력하면 `sample/0001.png`로 저장됩니다. |
| `exif_enabled` | 기본값은 `True`입니다. 메타데이터를 PNG에는 텍스트로, JPG와 WebP에는 EXIF로 저장합니다. |
| `positive` | `exif_enabled`가 켜져 있으면 지정한 긍정 프롬프트를 이미지 메타데이터에 저장합니다. |
| `negative` | `exif_enabled`가 켜져 있으면 지정한 부정 프롬프트를 이미지 메타데이터에 저장합니다. |
| `extension` | 선택 확장자 입력입니다. 이미지 로더의 `extension`을 연결하면 원본 포맷을 유지할 수 있습니다. 용량이 큰 워크플로우의 메타데이터까지 보존하려면 PNG 또는 WebP를 사용하세요. |
| `mask` | 저장 시 원본 이미지의 투명 배경 부분을 적용합니다. |
| `job` | Easy Load Images From Folder, Easy Load Prompt 또는 Easy Load Prompts From Folder의 `job` 출력을 연결하고 해당 노드에서 `auto_requeue`를 켜세요. |

### 라이선스

MIT 라이선스입니다. 자세한 내용은 [LICENSE](LICENSE)를 확인하세요.
