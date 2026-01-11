# InternAgent API 接口文档

## 接口列表

### 1. 生成研究想法

提交一个想法生成任务，系统将在后台异步执行。

- **URL**: `/api/v1/ideas/generate`
- **方法**: `POST`
- **认证**: 无
- **Content-Type**: `application/json`

#### 请求体

```json
{
  "task_config": {
    "task_description": "all in one Image Restoration",
    "domain": "all in one Image Restoration",
    "background": "We present AutoDIR, an innovative all-in-one image restoration system incorporating latent diffusion. AutoDIR excels in its ability to automatically identify and restore images suffering from a range of unknown degradations. AutoDIR offers intuitive open-vocabulary image editing, empowering users to customize and enhance images according to their preferences. AutoDIR consists of two key stages: a Blind Image Quality Assessment (BIQA) stage based on a semantic-agnostic vision-language model which automatically detects unknown image degradations for input images, an All-in-One Image Restoration (AIR) stage utilizes structural-corrected latent diffusion which handles multiple types of image degradations. Extensive experimental evaluation demonstrates that AutoDIR outperforms state-of-the-art approaches for a wider range of image restoration tasks. The design of AutoDIR also enables flexible user control (via text prompt) and generalization to new tasks as a foundation model of image restoration.",
    "constraints": ["focus on network decide"]
    }
}
```

#### 请求参数说明

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `task_config` | object | **是** | 任务配置对象 |
| `task_config.task_description` | string | 否 | 任务描述（由domain拼接成的prompt） |
| `task_config.domain` | string | **是** | 研究领域（工作区的title or 文章关键词） |
| `task_config.background` | string | **是** | 背景知识（文章摘要等） |
| `task_config.constraints` | array | 否 | 约束条件（用户输入信息） |

#### 响应示例

```json
{
  "task_id": "task_1762779110",
  "message": "Idea generation task started",
  "status_url": "/api/v1/tasks/task_1762779110"
}
```

#### 状态码

- `200`: 任务创建成功
- `400`: 请求参数错误
- `500`: 服务器内部错误

---

### 2. 提交用户反馈

当任务状态为 `awaiting_feedback` 时，提交用户反馈以继续任务执行。

- **URL**: `/api/v1/tasks/{task_id}/feedback`
- **方法**: `POST`
- **认证**: 无
- **Content-Type**: `application/json`

#### URL 参数

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `task_id` | string | **是** | 任务ID |

#### 请求体

```json
{
    "task_id": "task_1763271473",
    "feedback": {
        "type": "global",
        "content": "I like the method, maybe you can do more deep research on it"
}
}
```

#### 请求参数说明

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `task_id` | string | **是** | 任务ID，由任务创建时返回的ID确定 |
| `feedback` | object | **是** | 反馈内容 |
| `content` | str | **是** | 用户输入的反馈信息 |

#### 响应示例

```json
{
    "task_id": "task_1763271473",
    "message": "Feedback submitted, processing in background",
    "status_url": "/api/v1/tasks/task_1763271473"
}
```

#### 状态码

- `200`: 反馈提交成功
- `400`: 任务状态不是 `awaiting_feedback`
- `404`: 任务不存在
- `500`: 处理失败

---

### 3. 查询任务状态

查询指定任务的当前状态和进度。

- **URL**: `/api/v1/tasks/{task_id}`
- **方法**: `GET`
- **认证**: 无

#### URL 参数

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `task_id` | string | 是 | 任务ID |

#### 响应示例

**运行中的任务：**


```json
{
    "task_id": "task_1763271473",
    "status": "running",
    "current_progress": "Assessment Agent: Starting reflection and critique for session"
}
```

**等待反馈的任务：**

```json
{
    "task_id": "task_1763271473",
    "status": "awaiting_feedback",
    "current_progress": "Assessment Agent: Completed ranking of 3 ideas, selected top 1 for session",
    "current_ideas": "Baseline Summary:\n- AutoDIR is an all-in-one image restoration system using latent diffusion. It has two stages: 1) Blind Image Quality Assessment (BIQA) using a vision-language model to detect unknown degradations, and 2) All-in-One Image Restoration (AIR) using structural-corrected latent diffusion to handle multiple degradations. It supports open-vocabulary editing and outperforms SOTA on various tasks.\n\nGenerated Ideas:\n- Integrating a novel attention mechanism, specifically a dual-domain strip attention module inspired by DSANet, into the latent diffusion model of AutoDIR, will enable the network to adaptively allocate its restoration capacity. We hypothesize that by using the BIQA stage's assessment of degradation type and severity to dynamically tune the spatial and frequency strip attention weights, the diffusion process can more precisely reconstruct images suffering from complex, multi-degradation scenarios, leading to statistically significant improvements in restoration metrics (e.g., PSNR, SSIM) compared to a baseline AutoDIR without this adaptive attention.\n\nRationale for Ideas:\n- This version further refines the hypothesis to enhance testability (Critique 2) and scientific plausibility (Critique 3). By explicitly mentioning 'adaptive allocation of restoration capacity' and suggesting specific restoration metrics (PSNR, SSIM), it provides clearer, measurable outcomes. Referencing DSANet for the 'dual-domain strip attention module' clarifies the proposed mechanism and its novelty (Critique 1). The link between BIQA output, attention tuning, and precise reconstruction of complex degradations is maintained and strengthened.\n\nReferences papers:\nTitle: Dual-domain strip attention for image restoration.  Year: 2024  Authors: Yuning Cui, Alois Knoll  Doi: 10.1016/j.neunet.2023.12.003\n\n"
}
```

**执行完成的任务：**

```json
{
    "task_id": "task_1763271473",
    "status": "completed",
    "current_progress": "Assessment Agent: Completed ranking of 3 ideas, selected top 1 for session",
    "current_ideas": "Baseline Summary:\n- The baseline method, AutoDIR, is an all-in-one image restoration system that uses a two-stage approach. The first stage, Blind Image Quality Assessment (BIQA), employs a semantic-agnostic vision-language model to detect unknown image degradations. The second stage, All-in-One Image Restoration (AIR), uses structural-corrected latent diffusion to handle these detected degradations. AutoDIR aims for automatic detection and restoration, open-vocabulary editing, and generalization to new tasks.\n\nGenerated Ideas:\n- Leveraging the generative power of latent diffusion models (Evidence 1) within an AutoDIR framework, we hypothesize that integrating a spatially-aware, semantic-agnostic BIQA to generate pixel-level degradation confidence maps allows for adaptive modulation of cross-attention weights. This adaptive modulation, unlike static approaches, will enable the diffusion model to effectively differentiate and restore regions with varying degradations (e.g., combinations of blur, noise, and compression artifacts), leading to a demonstrable improvement in restoration fidelity on datasets like SIDD and DND, as assessed by perceptual metrics (LPIPS) and task-specific metrics (e.g., PSNR for denoising, SSIM for deblurring).\n\nRationale for Ideas:\n- This hypothesis strengthens the novelty claim (Critique 4) by emphasizing 'adaptive modulation' as the key differentiator and explicitly mentioning the limitation of 'static approaches'. It also addresses Critique 3 by proposing specific datasets (SIDD, DND) for evaluation and a combination of perceptual and task-specific metrics. The inclusion of 'compression artifacts' broadens the scope of 'spatially varying degradations' in a practical manner. Evidence 1 is directly cited to support the use of diffusion models. It also subtly refines Critique 1's concern by maintaining 'semantic-agnostic' while focusing on the functional output (confidence maps for adaptive modulation).\n\nReferences papers:\nTitle: Taming diffusion models for image restoration: a review.  Year: 2025  Authors: Ziwei Luo, Fredrik Gustafsson, Zheng Zhao...  Url:   Doi: 10.1098/rsta.2024.0358\n\nTitle: Surface-Aware Blind Image Deblurring.  Year: 2021  Authors: Jun Liu, Ming Yan, Tieyong Zeng  Url:   Doi: 10.1109/TPAMI.2019.2941472\n\nTitle: Scale Guided Hypernetwork for Blind Super-Resolution Image Quality Assessment  Year: 2023  Authors: Jun Fu  Url: https://arxiv.org/abs/2306.02398v1  Doi: \n\n"
}
```

#### 状态说明

| 状态 | 说明 |
|------|------|
| `pending` | 任务已排队，等待执行 |
| `running` | 任务正在执行中 |
| `awaiting_feedback` | 任务暂停，等待用户反馈 |
| `completed` | 任务执行完成 |
| `failed` | 任务执行失败 |

#### 状态码

- `200`: 查询成功
- `404`: 任务不存在
